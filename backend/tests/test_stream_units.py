import asyncio
from uuid import UUID, uuid4

import pytest

from app.core.config import Settings
from app.core.wake_channel import InMemoryStudyEventBus
from app.runs.events import ChatDeltaEvent, ChatDeltaPayload, DurableEvent, encode_sse
from app.runs.live_chat import LiveChatHub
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

    registry = TaskRegistry(execute, persist, shutdown_grace_seconds=0.0)
    run_id = uuid4()
    registry.start(run_id)
    await entered.wait()

    assert registry.run_ids == frozenset({run_id})
    await registry.shutdown()
    assert interrupted == [{run_id}]


def test_single_worker_enforcement() -> None:
    assert_single_worker(Settings(web_concurrency=1))

    with pytest.raises(RuntimeError, match="WEB_CONCURRENCY=1"):
        assert_single_worker(Settings(web_concurrency=2))
