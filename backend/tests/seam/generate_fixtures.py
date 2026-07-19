import json
from pathlib import Path
from typing import Any

RUN_ONE = "11111111-1111-4111-8111-111111111111"
RUN_TWO = "22222222-2222-4222-8222-222222222222"
MESSAGE_ONE = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"


def event(event_seq: int, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "protocol_version": 2,
        "event_seq": event_seq,
        "kind": kind,
        "payload": payload,
    }


def fixtures() -> dict[str, dict[str, Any]]:
    replay = [
        event(1, "run.started", {"run_id": RUN_ONE, "trigger": "message", "status": "running"}),
        event(
            2,
            "chat.message",
            {
                "id": MESSAGE_ONE,
                "seq": 1,
                "run_id": RUN_ONE,
                "role": "assistant",
                "content": "First answer",
                "pinned_block_id": None,
                "created_at": "2026-07-19T12:00:00+00:00",
            },
        ),
        event(3, "run.completed", {"run_id": RUN_ONE, "trigger": "message", "status": "completed"}),
        event(4, "run.started", {"run_id": RUN_TWO, "trigger": "message", "status": "running"}),
        event(5, "run.completed", {"run_id": RUN_TWO, "trigger": "message", "status": "completed"}),
    ]
    sync = [
        event(4, "run.started", {"run_id": RUN_TWO, "trigger": "message", "status": "running"}),
        {
            "protocol_version": 2,
            "kind": "chat.sync",
            "payload": {"run_id": RUN_TWO, "text": "Buffered", "through_offset": 2},
        },
        {
            "protocol_version": 2,
            "kind": "chat.delta",
            "payload": {"run_id": RUN_TWO, "offset": 3, "text": " delta"},
        },
    ]
    return {
        "replay.json": {"initial_cursor": 0, "events": replay},
        "duplicate.json": {"initial_cursor": 3, "events": [replay[2], replay[3]]},
        "gap.json": {"initial_cursor": 1, "events": [replay[2]]},
        "sync_barrier.json": {"initial_cursor": 3, "events": sync},
        "stream_reset.json": {
            "initial_cursor": 0,
            "events": [
                {
                    "protocol_version": 2,
                    "kind": "stream.reset",
                    "payload": {"reason": "cursor_below_retention", "minimum_cursor": 4},
                }
            ],
        },
        "interaction.json": {
            "initial_cursor": 5,
            "events": [
                event(
                    6,
                    "interaction.recorded",
                    {
                        "event_id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
                        "block_id": "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
                        "block_revision": 1,
                        "kind": "quiz_answer",
                        "state": {
                            "answered": True,
                            "answer": "Mutex",
                            "correct": True,
                            "revealed": True,
                        },
                    },
                )
            ],
        },
    }


def write_fixtures(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for filename, payload in fixtures().items():
        path = directory / filename
        path.write_text(f"{json.dumps(payload, indent=2, sort_keys=True)}\n", encoding="utf-8")


if __name__ == "__main__":
    write_fixtures(Path(__file__).parent / "fixtures")
