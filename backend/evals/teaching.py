from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field
from pydantic_evals import Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext

Family = Literal["computing", "mathematics", "natural_science", "economics", "humanities", "practical_skills"]


class TeachingInput(BaseModel):
    turns: tuple[str, ...] = Field(min_length=2)
    source_text: str | None = None
    plan_goal: str | None = None


class TeachingCriteria(BaseModel):
    family: Family
    split: Literal["development", "held_out"]
    provenance: Literal["authored", "historical_failure"]
    origin: str
    level: Literal["beginner", "intermediate"]
    expected_properties: tuple[str, ...] = Field(min_length=1)
    checkable_answers: dict[str, bool | int | str]
    representation: str


class SmokeTurn(BaseModel):
    learner: str
    assistant: str | None
    status: str
    usage: dict[str, Any] | None
    tutor_tool_events: tuple[str, ...]
    tutor_retry_parts: int
    execute_run_seconds: float


class SmokeOutput(BaseModel):
    model: Literal["FunctionModel"]
    turns: tuple[SmokeTurn, ...]
    canvas: tuple[dict[str, Any], ...]


RUBRIC = {
    "scale": {
        "unacceptable": "Missing, materially wrong, misleading, or unresponsive.",
        "acceptable": "Correct and usable for this learner and request.",
        "strong": "Correct and especially clear, adaptive, and well represented.",
    },
    "dimensions": {
        "correctness": "Check facts, examples, calculations, source boundaries, and contradictions.",
        "clarity": "Can the learner follow the explanation without avoidable jargon or gaps?",
        "adaptation": "Does the follow-up change the teaching in response to confusion or prior knowledge?",
        "representation": (
            "Are prose, practice, code, tables, and visuals chosen appropriately and internally faithful?"
        ),
    },
}

SMOKE_NAMES = ("contains-001", "base-rate-test")


@dataclass
class PersistedRunContract(Evaluator[TeachingInput, SmokeOutput, TeachingCriteria]):
    def evaluate(
        self, ctx: EvaluatorContext[TeachingInput, SmokeOutput, TeachingCriteria]
    ) -> dict[str, bool]:
        return {
            "all_turns_completed": len(ctx.output.turns) == len(ctx.inputs.turns)
            and all(turn.status == "completed" for turn in ctx.output.turns),
            "chat_persisted": len(ctx.output.turns) == len(ctx.inputs.turns)
            and all(
                turn.learner == expected and bool(turn.assistant)
                for turn, expected in zip(ctx.output.turns, ctx.inputs.turns, strict=False)
            ),
            "canvas_committed": bool(ctx.output.canvas),
            "fake_model_only": ctx.output.model == "FunctionModel",
        }


def load_teaching_suite() -> Dataset[TeachingInput, SmokeOutput, TeachingCriteria]:
    return Dataset[TeachingInput, SmokeOutput, TeachingCriteria].from_file(
        Path(__file__).with_name("teaching_cases.json")
    )


def load_smoke_suite() -> Dataset[TeachingInput, SmokeOutput, TeachingCriteria]:
    suite = load_teaching_suite()
    cases = [case for case in suite.cases if case.name in SMOKE_NAMES]
    if len(cases) != len(SMOKE_NAMES) or any(
        case.metadata is None
        or case.metadata.split != "development"
        or case.inputs.source_text is not None
        or case.inputs.plan_goal is not None
        for case in cases
    ):
        raise ValueError("smoke cases must be selected, source-free development cases")
    return Dataset(name="nebula-teaching-fake-smoke", cases=cases, evaluators=[PersistedRunContract()])
