import asyncio
from collections.abc import Callable
from typing import Any
from uuid import uuid4

from httpx import AsyncClient

from tests.fixtures.decks import synthetic_pptx

PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


async def _wait_for(
    client: AsyncClient,
    study_id: str,
    predicate: Callable[[dict[str, Any]], bool],
    *,
    tries: int = 400,
) -> dict[str, Any]:
    for _ in range(tries):
        restore = (await client.get(f"/studies/{study_id}")).json()
        if predicate(restore):
            return restore
        await asyncio.sleep(0.02)
    raise AssertionError("study did not reach the expected state in time")


async def test_source_first_study_reaches_ready_and_grounds_the_lesson(client: AsyncClient) -> None:
    created = await client.post(
        "/studies",
        files={"file": ("deck.pptx", synthetic_pptx(), PPTX_MIME)},
        data={"message": "teach me this deck"},
    )
    assert created.status_code == 201
    bootstrap = created.json()
    study_id = bootstrap["id"]
    assert bootstrap["active_run"] is None
    assert len(bootstrap["queued_runs"]) == 1
    assert len(bootstrap["sources"]) == 1
    assert bootstrap["messages"][0]["attachments"] == [
        {"id": bootstrap["sources"][0]["id"], "filename": "deck.pptx", "removed": False}
    ]
    assert bootstrap["sources"][0]["status"] in {"uploaded", "parsing", "ready"}

    restore = await _wait_for(
        client,
        study_id,
        lambda state: (
            state["sources"][0]["status"] == "ready"
            and state["active_run"] is None
            and not state["queued_runs"]
            and bool(state["blocks"])
        ),
    )

    assert restore["sources"][0]["page_count"] == 3
    grounded = [block for block in restore["blocks"] if block["source_refs"]]
    supplemental = [
        block for block in restore["blocks"] if block["type"] == "callout" and not block["source_refs"]
    ]
    assert grounded, "a source-grounded block must carry source_refs"
    assert grounded[0]["source_refs"][0]["source_id"] == restore["sources"][0]["id"]
    assert supplemental, "supplemental knowledge is marked by carrying no source_refs"
    assert restore["messages"][0]["attachments"] == bootstrap["messages"][0]["attachments"]


async def test_file_only_start_does_not_invent_a_message(client: AsyncClient) -> None:
    created = await client.post("/studies", files={"file": ("deck.pptx", synthetic_pptx(), PPTX_MIME)})
    assert created.status_code == 201
    assert created.json()["messages"] == []


async def test_message_attachments_survive_restore_retry_and_removal(client: AsyncClient) -> None:
    created = await client.post("/studies", files={"message": (None, "Teach me")})
    study_id = created.json()["id"]
    source_ids = []
    for filename in ("first.pptx", "second.pptx"):
        uploaded = await client.post(
            f"/studies/{study_id}/sources",
            files={"file": (filename, synthetic_pptx(), PPTX_MIME)},
        )
        assert uploaded.status_code == 202
        source_ids.append(uploaded.json()["source_id"])
    command = {
        "content": "Compare them",
        "source_ids": source_ids,
        "client_message_id": str(uuid4()),
    }
    accepted = await client.post(f"/studies/{study_id}/messages", json=command)
    repeated = await client.post(f"/studies/{study_id}/messages", json=command)
    changed_retry = await client.post(f"/studies/{study_id}/messages", json={**command, "source_ids": []})
    assert accepted.status_code == repeated.status_code == 202
    assert accepted.json() == repeated.json() == changed_retry.json()

    restored = (await client.get(f"/studies/{study_id}")).json()
    message = next(row for row in restored["messages"] if row["id"] == accepted.json()["message_id"])
    assert [(item["id"], item["filename"], item["removed"]) for item in message["attachments"]] == [
        (source_ids[0], "first.pptx", False),
        (source_ids[1], "second.pptx", False),
    ]
    assert restored["messages"][0]["attachments"] == []

    removed = await client.delete(f"/studies/{study_id}/sources/{source_ids[0]}")
    assert removed.status_code == 200
    restored = (await client.get(f"/studies/{study_id}")).json()
    message = next(row for row in restored["messages"] if row["id"] == accepted.json()["message_id"])
    assert [item["removed"] for item in message["attachments"]] == [True, False]

    plain = await client.post(
        f"/studies/{study_id}/messages",
        json={"content": "And now?", "client_message_id": str(uuid4())},
    )
    assert plain.status_code == 202
    restored = (await client.get(f"/studies/{study_id}")).json()
    assert (
        next(row for row in restored["messages"] if row["id"] == plain.json()["message_id"])["attachments"]
        == []
    )


async def test_message_attachments_reject_unowned_missing_deleted_and_duplicate_sources(
    client: AsyncClient,
) -> None:
    first = (await client.post("/studies", files={"message": (None, "First")})).json()["id"]
    second = (await client.post("/studies", files={"message": (None, "Second")})).json()["id"]
    uploaded = await client.post(
        f"/studies/{second}/sources",
        files={"file": ("other.pptx", synthetic_pptx(), PPTX_MIME)},
    )
    source_id = uploaded.json()["source_id"]
    for source_ids in ([source_id], [str(uuid4())], [source_id, source_id]):
        rejected = await client.post(
            f"/studies/{first}/messages",
            json={"content": "Use this", "source_ids": source_ids, "client_message_id": str(uuid4())},
        )
        assert rejected.status_code == 400
    own = await client.post(
        f"/studies/{first}/sources",
        files={"file": ("own.pptx", synthetic_pptx(), PPTX_MIME)},
    )
    own_id = own.json()["source_id"]
    assert (await client.delete(f"/studies/{first}/sources/{own_id}")).status_code == 200
    rejected = await client.post(
        f"/studies/{first}/messages",
        json={"content": "Use removed", "source_ids": [own_id], "client_message_id": str(uuid4())},
    )
    assert rejected.status_code == 400
    restored = (await client.get(f"/studies/{first}")).json()
    assert all(row["content"] not in {"Use this", "Use removed"} for row in restored["messages"])


async def test_a_study_accepts_multiple_sources(client: AsyncClient) -> None:
    created = await client.post("/studies", files={"message": (None, "explain gradients")})
    study_id = created.json()["id"]

    first = await client.post(
        f"/studies/{study_id}/sources",
        files={"file": ("deck.pptx", synthetic_pptx(), PPTX_MIME)},
    )
    second = await client.post(
        f"/studies/{study_id}/sources",
        files={"file": ("deck.pptx", synthetic_pptx(), PPTX_MIME)},
    )

    assert first.status_code == 202
    assert first.json()["status"] == "uploaded"
    assert first.json()["scope"] == "study"
    assert second.status_code == 202
    assert second.json()["scope"] == "study"
    restore = await _wait_for(client, study_id, lambda state: len(state["sources"]) == 2)
    assert [source["filename"] for source in restore["sources"]] == ["deck.pptx", "deck.pptx"]
    assert {source["scope"] for source in restore["sources"]} == {"study"}


async def test_empty_and_unsupported_uploads_are_rejected(client: AsyncClient) -> None:
    empty = await client.post(
        "/studies",
        files={"file": ("deck.pptx", b"", PPTX_MIME)},
    )
    unsupported = await client.post(
        "/studies",
        files={"file": ("notes.txt", b"just some plain text, not a deck", "text/plain")},
    )

    assert empty.status_code == 400
    assert unsupported.status_code == 400
    assert unsupported.json()["detail"] == {"reason": "unsupported_mime"}
