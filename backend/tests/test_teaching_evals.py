import json
import os
import subprocess
import sys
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
    cases = {case.name: case for case in suite.cases}
    memory_turns = cases["conditional-probability"].inputs.turns
    assert len(memory_turns) == 3
    assert "remember" in memory_turns[0] and "preference" in memory_turns[-1]
    source_case = cases["photosynthesis-plan-source"].metadata
    diary_case = cases["primary-vs-secondary-source"].metadata
    assert source_case is not None and diary_case is not None
    assert source_case.checkable_answers["blue_light_growth_supported_by_source"] is False
    assert diary_case.checkable_answers["diary_text_available"] is False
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
    assert report.report_evaluator_failures == []
    assert report.cases[0].evaluator_failures == []
    assert report.cases[0].assertions["all_turns_completed"].value is False
    assert report.cases[0].assertions["chat_persisted"].value is False
    assert report.cases[0].assertions["canvas_committed"].value is False


def test_smoke_bootstrap_cannot_use_saved_credentials_or_otlp_exporters(tmp_path: Path) -> None:
    saved_dir = tmp_path / "saved-logfire"
    saved_dir.mkdir()
    (saved_dir / "logfire_credentials.json").write_text(
        json.dumps(
            {
                "token": "dummy-offline-token",
                "project_name": "dummy",
                "project_url": "http://127.0.0.1:9/project",
                "logfire_api_url": "http://127.0.0.1:9",
            }
        ),
        encoding="utf-8",
    )
    environment = dict(os.environ)
    for name in tuple(environment):
        if name.startswith(("LOGFIRE_", "OTEL_")):
            environment.pop(name)
    environment.update(
        {
            "NEBULA_SMOKE_ARTIFACT": str(tmp_path / "unused-report.json"),
            "LOGFIRE_TOKEN": "dummy-offline-token",
            "LOGFIRE_CREDENTIALS_DIR": str(saved_dir),
            "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:9",
            "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT": "http://127.0.0.1:9/traces",
            "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT": "http://127.0.0.1:9/metrics",
            "OTEL_EXPORTER_OTLP_LOGS_ENDPOINT": "http://127.0.0.1:9/logs",
        }
    )
    probe = """
import os
import socket
from pathlib import Path
from logfire._internal import config

def blocked(*_args, **_kwargs):
    raise AssertionError("network exporter or socket activated")

for name in ("BodySizeCheckingOTLPSpanExporter", "OTLPSpanExporter", "OTLPMetricExporter", "OTLPLogExporter"):
    setattr(config, name, blocked)
socket.socket.connect = blocked
socket.socket.connect_ex = blocked

import tests.conftest

assert config.GLOBAL_CONFIG.token is None
assert Path(config.GLOBAL_CONFIG.data_dir) == Path(os.environ["LOGFIRE_CREDENTIALS_DIR"])
assert not (Path(config.GLOBAL_CONFIG.data_dir) / "logfire_credentials.json").exists()
assert not any(name.startswith("OTEL_EXPORTER_OTLP") for name in os.environ)
"""
    unprotected = subprocess.run(
        [sys.executable, "-c", probe.replace("import tests.conftest", "import app.main")],
        cwd=Path(__file__).parents[1],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert unprotected.returncode != 0
    assert "network exporter or socket activated" in unprotected.stderr

    result = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=Path(__file__).parents[1],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr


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
    assert all(
        not os.getenv(name)
        for name in (
            "OTEL_EXPORTER_OTLP_ENDPOINT",
            "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
            "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT",
            "OTEL_EXPORTER_OTLP_LOGS_ENDPOINT",
        )
    )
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
    assert report.report_evaluator_failures == []
    assert all(not case.evaluator_failures for case in report.cases)
    assert all(all(result.value for result in case.assertions.values()) for case in report.cases)
