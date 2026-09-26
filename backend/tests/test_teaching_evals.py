import json
import os
import subprocess
from collections import Counter
from pathlib import Path

import pydantic_ai.models
import pytest
from anyio import Path as AsyncPath
from pydantic_evals import Dataset
from pydantic_evals.reporting import EvaluationReportAdapter
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from evals.fake_smoke import run_fake_study
from evals.teaching import (
    RUBRIC,
    PersistedRunContract,
    SmokeOutput,
    TeachingCriteria,
    TeachingInput,
    load_smoke_suite,
    load_teaching_suite,
)


def test_teaching_suite_has_six_families_and_isolated_held_out_cases() -> None:
    suite = load_teaching_suite()
    names = [case.name for case in suite.cases]
    assert len(names) == len(set(names)) == 18
    assert Counter(
        (case.metadata.family, case.metadata.split) for case in suite.cases if case.metadata is not None
    ) == {
        (family, split): count
        for family in (
            "computing",
            "mathematics",
            "natural_science",
            "economics",
            "humanities",
            "practical_skills",
        )
        for split, count in (("development", 2), ("held_out", 1))
    }
    assert names[:2] == ["contains-001", "contains-001-counterexamples"]
    assert all(case.metadata and case.metadata.origin for case in suite.cases)
    assert any(case.inputs.source_text and case.inputs.plan_goal for case in suite.cases)
    assert [case.name for case in load_smoke_suite().cases] == ["contains-001", "base-rate-test"]


def test_pydantic_eval_reports_failed_contract_without_quality_claim() -> None:
    case = load_smoke_suite().cases[0]
    suite = Dataset[TeachingInput, SmokeOutput, TeachingCriteria](
        name="offline-contract-negative-control", cases=[case], evaluators=[PersistedRunContract()]
    )
    report = suite.evaluate_sync(
        lambda _inputs: SmokeOutput(model="FunctionModel", turns=(), canvas=()), progress=False
    )

    assert report.failures == []
    assert report.cases[0].assertions["all_turns_completed"].value is False
    assert report.cases[0].assertions["chat_persisted"].value is False
    assert report.cases[0].assertions["canvas_committed"].value is False


@pytest.fixture(scope="module")
def smoke_artifact_path() -> Path:
    raw_path = os.getenv("NEBULA_SMOKE_ARTIFACT")
    if not raw_path:
        pytest.skip("set NEBULA_SMOKE_ARTIFACT for the explicit offline smoke run")
    url = make_url(settings.test_database_url)
    assert url.database == "nebula_eval_smoke" and url.port == 55443
    assert os.getenv("FAKE_MODEL") == "1"
    assert not os.getenv("LOGFIRE_TOKEN")
    assert not settings.logfire_token
    assert not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    assert pydantic_ai.models.ALLOW_MODEL_REQUESTS is False
    return Path(raw_path)


@pytest.fixture(scope="module")
def smoke_head() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


async def test_two_fake_cases_use_the_study_lifecycle_and_save_report(
    smoke_artifact_path: Path, smoke_head: str, db_session: AsyncSession
) -> None:
    assert db_session.bind is not None
    factory = async_sessionmaker(db_session.bind, expire_on_commit=False)
    report = await load_smoke_suite().evaluate(
        lambda inputs: run_fake_study(inputs, factory), max_concurrency=1, progress=False
    )
    artifact = {
        "commit": smoke_head,
        "model": "FunctionModel from FakeRunExecutor; no real provider requests",
        "telemetry_export": "disabled; Logfire configured with no token",
        "rubric": RUBRIC,
        "report": json.loads(EvaluationReportAdapter.dump_json(report)),
        "review": "pending independent Codex rubric review; not a Luna quality score",
    }
    await AsyncPath(smoke_artifact_path.parent).mkdir(parents=True, exist_ok=True)
    await AsyncPath(smoke_artifact_path).write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")

    assert len(report.cases) == 2
    assert report.failures == []
    assert all(all(result.value for result in case.assertions.values()) for case in report.cases)
