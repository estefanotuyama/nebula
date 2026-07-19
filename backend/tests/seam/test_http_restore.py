from uuid import uuid4

from httpx import AsyncClient


async def test_create_restore_message_and_cancel_contracts(client: AsyncClient) -> None:
    created = await client.post(
        "/studies",
        files={"message": (None, "Teach me commit ordering")},
    )

    assert created.status_code == 201
    bootstrap = created.json()
    assert bootstrap["messages"][0]["content"] == "Teach me commit ordering"
    assert bootstrap["active_run"]["status"] == "running"
    assert bootstrap["queued_runs"] == []
    assert bootstrap["interactions"] == []
    assert bootstrap["pending_jobs"] == []
    assert bootstrap["action_chips"] == []
    assert bootstrap["sources"] == []
    assert bootstrap["stream_cursor"] == 2
    study_id = bootstrap["id"]
    run_id = bootstrap["active_run"]["id"]

    restored = await client.get(f"/studies/{study_id}")
    assert restored.status_code == 200
    assert restored.json()["id"] == study_id

    sent = await client.post(
        f"/studies/{study_id}/messages",
        json={
            "content": "Show me the failure case",
            "client_message_id": str(uuid4()),
        },
    )
    assert sent.status_code == 202
    assert sent.json()["study_id"] == study_id

    cancelled = await client.post(f"/runs/{run_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["run_id"] == run_id


async def test_create_requires_input_and_rejects_unsupported_uploads(
    client: AsyncClient,
) -> None:
    empty = await client.post("/studies", files={})
    upload = await client.post(
        "/studies",
        files={"file": ("deck.pdf", b"not-a-real-pdf", "application/pdf")},
    )

    assert empty.status_code == 400
    assert empty.json() == {
        "code": "bad_request",
        "message": "at least one of message or file is required",
    }
    # The upload is sniffed by content, never by its client-supplied name (§4.7).
    assert upload.status_code == 400
    assert upload.json()["code"] == "bad_request"
    assert upload.json()["detail"] == {"reason": "unsupported_mime"}
