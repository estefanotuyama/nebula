import asyncio
import json
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from logfire.testing import CaptureLogfire
from pydantic_ai.usage import RunUsage

from app.core.config import Settings
from app.core.wake_channel import InMemoryStudyEventBus
from app.runs.events import (
    ChatDeltaEvent,
    ChatDeltaPayload,
    DurableEvent,
    durable_event,
    encode_sse,
)
from app.runs.executor import _usage_payload
from app.runs.live_chat import LiveChatHub
from app.runs.models import RunEvent
from app.runs.runtime import assert_single_worker
from app.runs.tasks import RunControl, TaskRegistry


async def test_event_bus_coalesces_payload_free_wakes() -> None:
    study_id = uuid4()
    bus = InMemoryStudyEventBus()

    async with bus.subscribe(study_id) as subscription:
        await bus.poke(study_id)
        await bus.poke(study_id)
        await asyncio.wait_for(subscription.wait(), timeout=0.1)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(subscription.wait(), timeout=0.01)


async def test_live_chat_offsets_are_monotonic_and_snapshots_are_run_scoped() -> None:
    study_id = uuid4()
    run_id = uuid4()
    hub = LiveChatHub()

    await hub.start(study_id, run_id)
    first = await hub.append(run_id, "Alpha")
    second = await hub.append(run_id, " beta")
    snapshot = hub.snapshot(run_id)

    assert (first.offset, second.offset) == (1, 2)
    assert snapshot.text == "Alpha beta"
    assert snapshot.through_offset == 2
    assert snapshot.phase == "awaiting"
    assert tuple(fragment.text for fragment in snapshot.fragments) == ("Alpha", " beta")

    await hub.finish(run_id)
    assert hub.snapshot(run_id).through_offset == 0


def test_sse_envelope_uses_event_seq_only_for_durable_events() -> None:
    durable = encode_sse(DurableEvent(event_seq=7, kind="run.started", payload={"run_id": str(uuid4())}))
    delta = encode_sse(ChatDeltaEvent(payload=ChatDeltaPayload(run_id=uuid4(), offset=1, text="Hi")))

    assert durable.startswith("id: 7\nevent: run.started\n")
    assert '"protocol_version":2' in durable
    assert "\nid:" not in delta
    assert delta.startswith("event: chat.delta\n")


async def test_task_registry_keeps_strong_refs_and_interrupts_after_grace() -> None:
    entered = asyncio.Event()
    interrupted: list[set[UUID]] = []

    async def execute(_: UUID, control: RunControl) -> None:
        entered.set()
        await control.shutdown_requested.wait()
        await asyncio.Event().wait()

    async def persist(run_ids: set[UUID]) -> None:
        interrupted.append(run_ids)

    registry = TaskRegistry(execute, persist, task_kind="run", shutdown_grace_seconds=0.0)
    run_id = uuid4()
    registry.start(run_id)
    await entered.wait()

    assert registry.run_ids == frozenset({run_id})
    await registry.shutdown()
    assert interrupted == [{run_id}]


async def test_task_registry_failure_uses_task_kind_and_excludes_exception_detail(
    capfire: CaptureLogfire,
) -> None:
    secret = "private-exception-sentinel-582d"
    entered = asyncio.Event()
    task_names: list[str] = []

    async def execute(_task_id: UUID, _control: RunControl) -> None:
        task = asyncio.current_task()
        assert task is not None
        task_names.append(task.get_name())
        entered.set()
        raise RuntimeError(secret)

    async def interrupt(_task_ids: set[UUID]) -> None:
        return None

    registry = TaskRegistry(
        execute,
        interrupt,
        task_kind="source",
        shutdown_grace_seconds=0.0,
    )
    task_id = uuid4()
    registry.start(task_id)
    await entered.wait()
    await asyncio.sleep(0)

    assert task_names == [f"source:{task_id}"]
    spans = capfire.exporter.exported_spans_as_dict(parse_json_attributes=True)
    failure = next(span for span in spans if span["name"] == "Detached task failed")
    assert failure["attributes"]["task_kind"] == "source"
    assert failure["attributes"]["task_id"] == str(task_id)
    assert failure["attributes"]["error_type"] == "RuntimeError"
    frames = failure["attributes"]["error_frames"]
    assert len(frames) <= 8
    assert any(frame.startswith(f"{__name__}:execute:") for frame in frames)
    exported = json.dumps(
        {
            "spans": spans,
            "logs": [record.to_json() for record in capfire.log_exporter.get_finished_logs()],
        }
    )
    assert secret not in exported


def test_single_worker_enforcement() -> None:
    assert_single_worker(Settings(web_concurrency=1))

    with pytest.raises(RuntimeError, match="WEB_CONCURRENCY=1"):
        assert_single_worker(Settings(web_concurrency=2))


def test_usage_payload_is_json_native_when_the_provider_reports_a_cost() -> None:
    # Real providers may supply Decimal values that the JSONB serializer cannot encode directly.
    usage = RunUsage(
        input_tokens=3632,
        cache_write_tokens=3629,
        output_tokens=12,
        cost=Decimal("0.00042"),
    )

    payload = _usage_payload(usage)

    # json.dumps matches the JSONB persistence boundary.
    json.dumps(payload)
    assert payload["cost"] == "0.00042"
    assert payload["input_tokens"] == 3632


def test_a_replayed_canvas_patch_carries_no_quiz_answer_key() -> None:
    # The durable payload stays verbatim, so redact the answer key only as the event leaves the server.
    quiz = {
        "id": str(uuid4()),
        "position": 0,
        "type": "quiz",
        "revision": 1,
        "status": "active",
        "semantic_label": "Which lock has one owner?",
        "payload": {
            "question": "Which lock has one owner?",
            "quiz_type": "multiple_choice",
            "options": ["Mutex", "Semaphore"],
            "correct_answer": "Mutex",
        },
        "source_refs": [],
    }
    row = RunEvent(
        study_id=uuid4(),
        event_seq=3,
        run_id=uuid4(),
        kind="canvas.patch",
        payload={
            "command_id": str(uuid4()),
            "canvas_version": 1,
            "origin": "composer",
            "operations": [{"op": "append", "blocks": [quiz]}],
        },
    )

    event = durable_event(row)
    operations = event.payload["operations"]

    assert "correct_answer" not in json.dumps(event.payload)
    assert isinstance(operations, list)
    assert operations[0]["blocks"][0]["payload"]["question"] == "Which lock has one owner?"
    assert row.payload["operations"][0]["blocks"][0]["payload"]["correct_answer"] == "Mutex"
