from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from pydantic_evals import Case
from sqlalchemy.engine import make_url

from evals.real_budget import MAX_OUTPUT_TOKENS, BudgetedModel, BudgetLedger
from evals.teaching import SmokeOutput, TeachingCriteria, TeachingInput, load_teaching_suite

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from app.runs.lifecycle import RunLifecycle

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = Path(__file__).with_name("teaching_cases.json")


def _prepare_process(database_url: str, output_dir: Path, ledger_path: Path) -> tuple[str, str]:
    url = make_url(database_url)
    if (
        url.drivername != "postgresql+asyncpg"
        or url.host != "127.0.0.1"
        or url.port != 55448
        or url.database != "nebula_teaching_eval"
    ):
        raise ValueError("real evaluation requires the dedicated 127.0.0.1:55448/nebula_teaching_eval DB")
    if output_dir.is_relative_to(BACKEND_ROOT.parent):
        raise ValueError("evaluation artifacts must be outside the repository")
    if ledger_path.is_relative_to(output_dir) or ledger_path.is_relative_to(BACKEND_ROOT.parent):
        raise ValueError("the shared budget ledger must be outside the attempt directory and repository")
    key = os.environ.get("OPENAI_API_KEY", "")
    if not key:
        raise ValueError("OPENAI_API_KEY must be passed explicitly in the environment")
    if os.environ.get("OPENAI_BASE_URL"):
        raise ValueError("OPENAI_BASE_URL must be unset for the Luna-only evaluation")
    git_executable = shutil.which("git")
    if git_executable is None:
        raise ValueError("git is required to freeze the evaluation commit")
    status = subprocess.check_output(  # noqa: S603 - fixed arguments against this checkout
        [git_executable, "-C", str(BACKEND_ROOT), "status", "--porcelain", "--untracked-files=no"],
        text=True,
    )
    if status.strip():
        raise ValueError("commit the dataset and harness before real evaluation")
    commit = subprocess.check_output(  # noqa: S603 - fixed arguments against this checkout
        [git_executable, "-C", str(BACKEND_ROOT), "rev-parse", "HEAD"], text=True
    ).strip()
    dataset_hash = hashlib.sha256(DATASET_PATH.read_bytes()).hexdigest()
    output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if (output_dir / ".env").exists():
        raise ValueError("artifact directory must not contain a .env file")
    os.chdir(output_dir)
    os.environ["DATABASE_URL"] = database_url
    os.environ["TEST_DATABASE_URL"] = database_url
    os.environ["LOGFIRE_TOKEN"] = ""
    credentials_dir = output_dir / "empty-logfire-credentials"
    credentials_dir.mkdir(mode=0o700, exist_ok=True)
    os.environ["LOGFIRE_CREDENTIALS_DIR"] = str(credentials_dir)
    for name in tuple(os.environ):
        if name.startswith("OTEL_EXPORTER_"):
            os.environ.pop(name)
    for signal in ("TRACES", "METRICS", "LOGS"):
        os.environ[f"OTEL_{signal}_EXPORTER"] = "none"
    return commit, dataset_hash


def _selected_cases(split: str, names: list[str]) -> list[Case[TeachingInput, SmokeOutput, TeachingCriteria]]:
    cases = [
        case
        for case in load_teaching_suite().cases
        if case.metadata is not None and case.metadata.split == split
    ]
    if names:
        missing = set(names) - {case.name for case in cases}
        if missing:
            raise ValueError(f"unknown {split} cases: {', '.join(sorted(missing))}")
        cases = [case for case in cases if case.name in names]
    if not cases or any(case.name is None or not re.fullmatch(r"[a-z0-9-]+", case.name) for case in cases):
        raise ValueError("selected cases need safe, nonempty names")
    return cases


def _save(path: Path, data: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        Path(temporary).replace(path)
    finally:
        if Path(temporary).exists():
            Path(temporary).unlink()


def _existing_case(path: Path) -> dict[str, object] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _text_pdf(text: str) -> bytes:
    import fitz

    document = fitz.open()
    page = document.new_page()
    if (
        page.insert_textbox(fitz.Rect(72, 72, page.rect.width - 72, page.rect.height - 72), text, fontsize=11)
        < 0
    ):
        raise ValueError("authored source text does not fit on one PDF page")
    try:
        return document.tobytes()
    finally:
        document.close()


async def _snapshot_study(factory: async_sessionmaker[AsyncSession], study_id: UUID) -> dict[str, Any]:
    from sqlalchemy import select

    from app.canvas.models import CanvasBlock, IllustrationJob
    from app.plans.models import Plan, PlanVersion
    from app.runs.models import Run, RunEvent
    from app.sources.models import Source, SourcePage
    from app.studies.models import Study, StudyMessage

    async with factory() as session:
        study = await session.get(Study, study_id)
        assert study is not None
        messages = (
            await session.scalars(
                select(StudyMessage).where(StudyMessage.study_id == study_id).order_by(StudyMessage.seq)
            )
        ).all()
        blocks = (
            await session.scalars(
                select(CanvasBlock).where(CanvasBlock.study_id == study_id).order_by(CanvasBlock.position)
            )
        ).all()
        runs = (
            await session.scalars(select(Run).where(Run.study_id == study_id).order_by(Run.run_seq))
        ).all()
        events = (
            await session.scalars(
                select(RunEvent).where(RunEvent.study_id == study_id).order_by(RunEvent.event_seq)
            )
        ).all()
        jobs = (
            await session.scalars(select(IllustrationJob).where(IllustrationJob.study_id == study_id))
        ).all()
        plans = (await session.scalars(select(Plan).where(Plan.origin_study_id == study_id))).all()
        sources = (await session.scalars(select(Source).where(Source.study_id == study_id))).all()
        plan_versions = (
            (
                await session.scalars(
                    select(PlanVersion).where(PlanVersion.plan_id.in_([plan.id for plan in plans]))
                )
            ).all()
            if plans
            else []
        )
        source_pages = (
            (
                await session.scalars(
                    select(SourcePage).where(SourcePage.source_id.in_([source.id for source in sources]))
                )
            ).all()
            if sources
            else []
        )
    return {
        "study_id": str(study_id),
        "title": study.title,
        "canvas_version": study.canvas_version,
        "chat": [
            {"seq": msg.seq, "role": msg.role, "content": msg.content, "run_id": str(msg.run_id)}
            for msg in messages
        ],
        "canvas": [
            {
                "id": str(block.id),
                "position": block.position,
                "type": block.type,
                "revision": block.revision,
                "status": block.status,
                "semantic_label": block.semantic_label,
                "payload": block.payload,
                "source_refs": block.source_refs,
                "degraded_from": block.degraded_from,
            }
            for block in blocks
        ],
        "runs": [
            {
                "id": str(run.id),
                "run_seq": run.run_seq,
                "trigger": run.trigger,
                "status": run.status,
                "usage": run.usage,
                "error_code": run.error_code,
                "error_detail": run.error_detail,
                "model_messages": run.model_messages,
                "created_at": run.created_at.isoformat(),
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            }
            for run in runs
        ],
        "events": [
            {
                "seq": event.event_seq,
                "kind": event.kind,
                "run_id": str(event.run_id) if event.run_id else None,
                "payload": event.payload,
                "created_at": event.created_at.isoformat(),
            }
            for event in events
        ],
        "illustration_jobs": [
            {
                "id": str(job.id),
                "status": job.status,
                "attempts": job.attempts,
                "error_code": job.error_code,
                "request": job.request,
                "started_at": job.started_at.isoformat() if job.started_at else None,
                "completed_at": job.completed_at.isoformat() if job.completed_at else None,
            }
            for job in jobs
        ],
        "plans": [
            {
                "id": str(plan.id),
                "status": plan.status,
                "latest_version": plan.latest_version,
                "versions": [
                    {"version": version.version, "snapshot": version.snapshot}
                    for version in plan_versions
                    if version.plan_id == plan.id
                ],
            }
            for plan in plans
        ],
        "sources": [
            {
                "id": str(source.id),
                "filename": source.filename,
                "status": source.status,
                "error_code": source.error_code,
                "pages": [
                    {"number": page.number, "text": page.text}
                    for page in source_pages
                    if page.source_id == source.id
                ],
            }
            for source in sources
        ],
    }


def _first_canvas_commit_seconds(snapshot: dict[str, Any], run_id: UUID) -> float | None:
    runs = snapshot["runs"]
    events = snapshot["events"]
    assert isinstance(runs, list) and isinstance(events, list)
    run = next(item for item in runs if item["id"] == str(run_id))
    committed = next(
        (item for item in events if item["run_id"] == str(run_id) and item["kind"] == "canvas.patch"),
        None,
    )
    if committed is None:
        return None
    return (
        datetime.fromisoformat(committed["created_at"]) - datetime.fromisoformat(run["created_at"])
    ).total_seconds()


async def _drain_run(
    run_id: UUID,
    lifecycle: RunLifecycle,
    executor: Any,
    illustrations: Any,
    compaction: Any,
) -> tuple[dict[str, float], list[UUID]]:
    from app.runs.tasks import RunControl

    pending = deque([run_id])
    seen: set[UUID] = set()
    timings: dict[str, float] = {}
    followup_runs: list[UUID] = []
    while pending:
        current = pending.popleft()
        if current in seen:
            raise RuntimeError("follow-up run was scheduled twice")
        seen.add(current)
        started = perf_counter()
        followups = await lifecycle.execute_run(current, RunControl(), executor)
        timings[f"tutor:{current}"] = perf_counter() - started
        for job_id in followups.job_ids:
            started = perf_counter()
            await illustrations.run_job(job_id, RunControl())
            timings[f"illustrator:{job_id}"] = perf_counter() - started
        if followups.compact_study_id is not None and followups.compact_run_id is not None:
            started = perf_counter()
            await compaction.maybe_compact(
                followups.compact_study_id, triggering_run_id=followups.compact_run_id
            )
            timings[f"compactor:{current}"] = perf_counter() - started
        additional = [*followups.run_ids]
        if followups.promoted_run_id is not None:
            additional.append(followups.promoted_run_id)
        pending.extend(additional)
        followup_runs.extend(additional)
    return timings, followup_runs


async def _run_case(
    case: Case[TeachingInput, SmokeOutput, TeachingCriteria],
    *,
    factory: async_sessionmaker[AsyncSession],
    lifecycle: RunLifecycle,
    executor: Any,
    illustrations: Any,
    compaction: Any,
    ingestion: Any,
    ledger: BudgetLedger,
    path: Path,
    commit: str,
    dataset_hash: str,
    key: str,
) -> None:
    from app.core.models import User
    from app.runs.models import Run
    from app.runs.schemas import SendMessageCommand
    from app.runs.tasks import RunControl

    assert case.name is not None and case.metadata is not None
    if (previous := _existing_case(path)) is not None:
        if previous.get("status") == "completed" and previous.get("commit") == commit:
            return
        raise RuntimeError(f"partial or mismatched case artifact requires manual review: {path}")
    ledger.case_name = case.name
    ledger.attempt_id = str(uuid4())
    result: dict[str, Any] = {
        "case": case.name,
        "attempt_id": ledger.attempt_id,
        "split": case.metadata.split,
        "inputs": case.inputs.model_dump(mode="json"),
        "criteria": case.metadata.model_dump(mode="json"),
        "commit": commit,
        "dataset_sha256": dataset_hash,
        "model": "openai:gpt-6-luna",
        "max_output_tokens_per_request": MAX_OUTPUT_TOKENS,
        "service_tier": "default",
        "ledger_path": str(ledger.path),
        "status": "started",
        "turns": [],
    }
    _save(path, result)
    try:
        async with factory() as session:
            user = User()
            session.add(user)
            await session.commit()
            user_id = user.id
        if case.inputs.source_text is None:
            created = await lifecycle.create_study(user_id=user_id, message=case.inputs.turns[0])
            study_id, first_run_id = created.study_id, created.run_id
        else:
            created_with_source = await lifecycle.create_study_with_source(
                user_id=user_id,
                message=case.inputs.turns[0],
                filename="authored-source.pdf",
                content=_text_pdf(case.inputs.source_text),
            )
            study_id = created_with_source.study_id
            first_run_id = await ingestion.run_ingestion(created_with_source.source_id, RunControl())
            if first_run_id is None:
                raise RuntimeError("authored text source did not promote its queued run")
        result["study_id"] = str(study_id)
        for index, learner in enumerate(case.inputs.turns):
            ledger.turn_index = index
            if index == 0:
                run_id = first_run_id
            else:
                submitted = await lifecycle.send_message(
                    user_id=user_id,
                    study_id=study_id,
                    command=SendMessageCommand(content=learner, client_message_id=uuid4()),
                )
                run_id = submitted.receipt.run_id
            turn: dict[str, Any] = {"learner": learner, "run_id": str(run_id), "status": "running"}
            result["turns"].append(turn)
            result["status"] = "running"
            _save(path, result)
            started = perf_counter()
            timings, followup_run_ids = await _drain_run(
                run_id, lifecycle, executor, illustrations, compaction
            )
            snapshot = await _snapshot_study(factory, study_id)
            run = next(item for item in snapshot["runs"] if item["id"] == str(run_id))
            assistant = next(
                (
                    item["content"]
                    for item in snapshot["chat"]
                    if item["run_id"] == str(run_id) and item["role"] == "assistant"
                ),
                None,
            )
            child_studies: list[dict[str, object]] = []
            for next_run_id in followup_run_ids:
                async with factory() as session:
                    child_run = await session.get(Run, next_run_id)
                if child_run is not None and child_run.study_id != study_id:
                    child_studies.append(await _snapshot_study(factory, child_run.study_id))
            turn.update(
                {
                    "assistant": assistant,
                    "status": run["status"],
                    "error_code": run["error_code"],
                    "error_detail": run["error_detail"],
                    "chat": snapshot["chat"],
                    "canvas": snapshot["canvas"],
                    "study": snapshot,
                    "child_studies": child_studies,
                    "request_ids": ledger.request_ids(case.name, index),
                    "accounted_upper_bound_usd_total": str(ledger.spent),
                    "tutor_seconds": timings[f"tutor:{run_id}"],
                    "followup_seconds_by_job": {
                        name: duration for name, duration in timings.items() if name != f"tutor:{run_id}"
                    },
                    "sequential_settled_seconds": perf_counter() - started,
                    "first_canvas_commit_seconds_from_run_creation": _first_canvas_commit_seconds(
                        snapshot, run_id
                    ),
                }
            )
            _save(path, result)
            if run["status"] != "completed":
                raise RuntimeError(f"case {case.name} turn {index + 1} ended {run['status']}")
        result["status"] = "completed"
        result["completed_at"] = datetime.now(UTC).isoformat()
        _save(path, result)
    except BaseException as exc:
        if "study_id" in result and result["turns"]:
            try:
                snapshot = await _snapshot_study(factory, UUID(result["study_id"]))
                turn = result["turns"][-1]
                turn.update(
                    {
                        "status": "failed",
                        "chat": snapshot["chat"],
                        "canvas": snapshot["canvas"],
                        "study": snapshot,
                        "request_ids": ledger.request_ids(case.name, len(result["turns"]) - 1),
                    }
                )
            except Exception as snapshot_exc:
                result["snapshot_error"] = type(snapshot_exc).__name__
        result["status"] = "failed"
        result["failure"] = {
            "type": type(exc).__name__,
            "detail": str(exc).replace(key, "[redacted]")[:1000],
        }
        result["accounted_upper_bound_usd_total"] = str(ledger.spent)
        _save(path, result)
        raise


async def _execute(
    cases: list[Case[TeachingInput, SmokeOutput, TeachingCriteria]],
    *,
    database_url: str,
    output_dir: Path,
    commit: str,
    dataset_hash: str,
    key: str,
    ledger: BudgetLedger,
) -> None:
    import logfire
    import pydantic_ai.models
    from openai import AsyncOpenAI
    from pydantic_ai.models.fallback import FallbackModel
    from pydantic_ai.models.openai import OpenAIResponsesModel
    from pydantic_ai.providers.openai import OpenAIProvider
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.agents.models import (
        AgentModelBindings,
        ModelBinding,
        build_agent_model_bindings,
        build_compactor_binding,
    )
    from app.core.config import Settings
    from app.core.wake_channel import InMemoryStudyEventBus
    from app.illustration.executor import PydanticIllustrationExecutor
    from app.illustration.service import IllustrationJobService
    from app.runs.executor import PydanticRunExecutor
    from app.runs.lifecycle import RunLifecycle
    from app.runs.live_chat import LiveChatHub
    from app.sources.ingestion import SourceIngestionService
    from app.sources.storage import AssetStorage
    from app.studies.compaction import CompactionService, PydanticCompactorExecutor

    logfire.configure(send_to_logfire=False, console=False)
    pydantic_ai.models.ALLOW_MODEL_REQUESTS = True
    role_names = ("tutor", "composer", "planner", "illustrator", "compactor")
    role_configs = {
        role: Settings.model_fields[role].default.model_copy(update={"fallback": ()}) for role in role_names
    }
    role_configs["source_digest"] = Settings.model_fields["source_digest"].default.model_copy(
        update={"model": "openai:gpt-6-luna", "fallback": ()}
    )
    if any(config.model != "openai:gpt-6-luna" for config in role_configs.values()):
        raise ValueError("real evaluation requires Luna for every model role")
    settings = Settings.model_validate(
        {
            "database_url": database_url,
            "test_database_url": database_url,
            "openai_api_key": key,
            "google_api_key": "",
            "deepseek_api_key": "",
            "logfire_token": "",
            "fake_model": False,
            "assets_dir": str(output_dir / "assets"),
            **role_configs,
        }
    )
    defaults = build_agent_model_bindings(settings)
    compactor_default = build_compactor_binding(settings)
    async with AsyncOpenAI(api_key=key, max_retries=0) as client:

        def guarded(binding: ModelBinding, role: str) -> ModelBinding:
            if not isinstance(binding.model, FallbackModel) or len(binding.model.models) != 1:
                raise ValueError("real evaluation forbids provider fallback")
            base = binding.model.models[0]
            if not isinstance(base, OpenAIResponsesModel) or base.model_name != "gpt-6-luna":
                raise ValueError("real evaluation requires OpenAI Responses Luna")
            model = OpenAIResponsesModel(
                "gpt-6-luna",
                provider=OpenAIProvider(openai_client=client),
                profile=base.profile,
            )
            return ModelBinding(model=BudgetedModel(model, ledger, role), settings=binding.settings)

        bindings = AgentModelBindings(
            tutor=guarded(defaults.tutor, "tutor"),
            composer=guarded(defaults.composer, "composer"),
            planner=guarded(defaults.planner, "planner"),
            illustrator=guarded(defaults.illustrator, "illustrator"),
        )
        compactor_binding = guarded(compactor_default, "compactor")
        engine = create_async_engine(database_url, pool_pre_ping=True)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        bus = InMemoryStudyEventBus()
        storage = AssetStorage(settings.assets_dir)
        lifecycle = RunLifecycle(
            session_factory=factory,
            wake_channel=bus,
            live_chat=LiveChatHub(),
            storage=storage,
            grounding_token_budget=settings.source_grounding_token_budget,
        )
        illustrations = IllustrationJobService(
            session_factory=factory,
            wake_channel=bus,
            executor=PydanticIllustrationExecutor(binding=bindings.illustrator),
        )
        compaction = CompactionService(
            session_factory=factory,
            wake_channel=bus,
            executor=PydanticCompactorExecutor(binding=compactor_binding),
            threshold=settings.tutor_context_input_token_threshold,
        )
        ingestion = SourceIngestionService(
            session_factory=factory,
            storage=storage,
            wake_channel=bus,
            max_bytes=settings.source_max_bytes,
            max_pages=settings.source_max_pages,
            timeout_seconds=settings.source_parse_timeout_seconds,
        )
        executor = PydanticRunExecutor(bindings=bindings)
        try:
            for case in cases:
                assert case.name is not None and case.metadata is not None
                await _run_case(
                    case,
                    factory=factory,
                    lifecycle=lifecycle,
                    executor=executor,
                    illustrations=illustrations,
                    compaction=compaction,
                    ingestion=ingestion,
                    ledger=ledger,
                    path=output_dir / case.metadata.split / f"{case.name}.json",
                    commit=commit,
                    dataset_hash=dataset_hash,
                    key=key,
                )
        finally:
            await engine.dispose()
            for binding in (
                defaults.tutor,
                defaults.composer,
                defaults.planner,
                defaults.illustrator,
                compactor_default,
            ):
                assert isinstance(binding.model, FallbackModel)
                base = binding.model.models[0]
                assert isinstance(base, OpenAIResponsesModel)
                await base.client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Opt-in, budgeted real Luna teaching evaluation")
    parser.add_argument("--split", choices=("development", "held_out"), required=True)
    parser.add_argument("--case", action="append", default=[], help="Optional case name; repeat to select")
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--ledger", type=Path, required=True, help="Shared ledger across all attempts and splits"
    )
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()
    ledger_path = args.ledger.resolve()
    commit, dataset_hash = _prepare_process(args.database_url, output_dir, ledger_path)
    cases = _selected_cases(args.split, args.case)
    key = os.environ["OPENAI_API_KEY"]
    with BudgetLedger(ledger_path) as ledger:
        asyncio.run(
            _execute(
                cases,
                database_url=args.database_url,
                output_dir=output_dir,
                commit=commit,
                dataset_hash=dataset_hash,
                key=key,
                ledger=ledger,
            )
        )


if __name__ == "__main__":
    main()
