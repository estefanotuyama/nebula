import asyncio
from collections.abc import Callable
from typing import Any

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
