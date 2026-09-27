import math
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.canvas.charting import MAX_CHART_POINTS, ChartExpressionError, sample_expression

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
CodeLanguage = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=32,
        pattern=r"^[a-z0-9][a-z0-9.+#_-]*$",
    ),
]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceRef(Schema):
    source_id: UUID
    page_number: int = Field(ge=1)


class BlockBase(Schema):
    source_refs: tuple[SourceRef, ...] = ()

    @field_validator("source_refs")
    @classmethod
    def reject_duplicate_source_refs(cls, refs: tuple[SourceRef, ...]) -> tuple[SourceRef, ...]:
        identities = {(ref.source_id, ref.page_number) for ref in refs}
        if len(identities) != len(refs):
            raise ValueError("source references must be unique within a block")
        return refs


class HeadingBlock(BlockBase):
    type: Literal["heading"] = "heading"
    level: Literal[1, 2, 3]
    text: NonEmptyText


class TextBlock(BlockBase):
    type: Literal["text"] = "text"
    content: NonEmptyText
    style: Literal["default", "lead"] = "default"


class CalloutBlock(BlockBase):
    type: Literal["callout"] = "callout"
    variant: Literal["definition", "warning", "tip", "example"]
    title: NonEmptyText | None = None
    content: NonEmptyText


class KeyPoint(Schema):
    text: NonEmptyText
    icon: NonEmptyText | None = None


class KeyPointsBlock(BlockBase):
    type: Literal["key_points"] = "key_points"
    title: NonEmptyText | None = None
    items: tuple[KeyPoint, ...]

    @field_validator("items")
    @classmethod
    def validate_item_count(cls, items: tuple[KeyPoint, ...]) -> tuple[KeyPoint, ...]:
        if not 1 <= len(items) <= 7:
            raise ValueError("key_points must contain between one and seven items")
        return items


class CodeBlock(BlockBase):
    type: Literal["code"] = "code"
    language: CodeLanguage
    code: str
    title: NonEmptyText | None = None
    explanation: NonEmptyText | None = None

    @field_validator("code")
    @classmethod
    def reject_blank_code(cls, code: str) -> str:
        if not code.strip():
            raise ValueError("code must not be blank")
        return code


class TableRow(Schema):
    cells: tuple[NonEmptyText, ...]


class TableBlock(BlockBase):
    type: Literal["table"] = "table"
    title: NonEmptyText | None = None
    columns: tuple[NonEmptyText, ...]
    rows: tuple[TableRow, ...]

    @model_validator(mode="after")
    def validate_shape(self) -> "TableBlock":
        if not self.columns:
            raise ValueError("table must contain at least one column")
        if not self.rows:
            raise ValueError("table must contain at least one row")
        if any(len(row.cells) != len(self.columns) for row in self.rows):
            raise ValueError("each table row must contain one cell per column")
        return self


class ComparisonItem(Schema):
    dimension: NonEmptyText
    value: NonEmptyText


class ComparisonColumn(Schema):
    label: NonEmptyText = Field(description="The compared subject or entity; item dimensions name criteria.")
    items: tuple[ComparisonItem, ...]


class ComparisonBlock(BlockBase):
    type: Literal["comparison"] = "comparison"
    title: NonEmptyText | None = None
    layout: Literal["table", "cards"] = "table"
    columns: tuple[ComparisonColumn, ...]

    @model_validator(mode="after")
    def validate_columns(self) -> "ComparisonBlock":
        if len(self.columns) < 2:
            raise ValueError("comparison must contain at least two columns")
        dimensions = tuple(item.dimension for item in self.columns[0].items)
        if not dimensions:
            raise ValueError("comparison columns must contain at least one item")
        if any(tuple(item.dimension for item in column.items) != dimensions for column in self.columns[1:]):
            raise ValueError("comparison columns must share dimensions in the same order")
        return self


class TimelineStep(Schema):
    label: NonEmptyText
    description: NonEmptyText
    icon: NonEmptyText | None = None


class TimelineBlock(BlockBase):
    type: Literal["timeline"] = "timeline"
    title: NonEmptyText | None = None
    orientation: Literal["horizontal", "vertical"] = "horizontal"
    steps: tuple[TimelineStep, ...]

    @field_validator("steps")
    @classmethod
    def validate_step_count(cls, steps: tuple[TimelineStep, ...]) -> tuple[TimelineStep, ...]:
        if len(steps) < 2:
            raise ValueError("timeline must contain at least two steps")
        return steps


class ChartPoint(Schema):
    x: float
    y: float

    @model_validator(mode="after")
    def require_finite_values(self) -> "ChartPoint":
        if not math.isfinite(self.x) or not math.isfinite(self.y):
            raise ValueError("chart points must contain finite numeric values")
        return self


class ChartDomain(Schema):
    start: float
    end: float
    samples: int

    @model_validator(mode="after")
    def validate_domain(self) -> "ChartDomain":
        if not math.isfinite(self.start) or not math.isfinite(self.end) or self.start >= self.end:
            raise ValueError("chart domain must have finite start and end values with start below end")
        if not 2 <= self.samples <= MAX_CHART_POINTS:
            raise ValueError(f"chart samples must be between two and {MAX_CHART_POINTS}")
        return self


class ChartSeries(Schema):
    label: NonEmptyText
    points: tuple[ChartPoint, ...] | None = None
    expression: NonEmptyText | None = None
    domain: ChartDomain | None = None

    @model_validator(mode="after")
    def validate_or_sample_series(self) -> "ChartSeries":
        if (self.points is None) == (self.expression is None):
            raise ValueError("chart series must provide exactly one of points or expression")
        if self.points is not None:
            if not self.points:
                raise ValueError("chart series must contain at least one point")
            if len(self.points) > MAX_CHART_POINTS:
                raise ValueError(f"chart series may contain at most {MAX_CHART_POINTS} points")
            if self.domain is not None:
                raise ValueError("chart domain is only valid with an expression")
            return self

        if self.domain is None:
            raise ValueError("chart expressions require a domain")
        assert self.expression is not None
        try:
            points = sample_expression(
                self.expression,
                start=self.domain.start,
                end=self.domain.end,
                samples=self.domain.samples,
            )
        except ChartExpressionError as exc:
            raise ValueError(str(exc)) from exc
        self.points = tuple(ChartPoint(x=x, y=y) for x, y in points)
        return self


class ChartBlock(BlockBase):
    type: Literal["chart"] = "chart"
    title: NonEmptyText | None = None
    chart_type: Literal["line", "bar", "scatter", "function"]
    x_label: NonEmptyText | None = None
    y_label: NonEmptyText | None = None
    series: tuple[ChartSeries, ...]

    @field_validator("series")
    @classmethod
    def validate_series_count(cls, series: tuple[ChartSeries, ...]) -> tuple[ChartSeries, ...]:
        if not series:
            raise ValueError("chart must contain at least one series")
        if len(series) > 8:
            raise ValueError("chart may contain at most eight series")
        return series


class FormulaVariable(Schema):
    symbol: NonEmptyText
    meaning: NonEmptyText


class FormulaBlock(BlockBase):
    type: Literal["formula"] = "formula"
    latex: NonEmptyText
    description: NonEmptyText | None = None
    variables: tuple[FormulaVariable, ...] = ()


class ImageBlock(BlockBase):
    type: Literal["image"] = "image"
    url: NonEmptyText
    alt_text: NonEmptyText
    explanation: NonEmptyText | None = None


class FlowNode(Schema):
    id: NonEmptyText
    label: NonEmptyText
    description: NonEmptyText | None = None
    style: Literal["default", "highlight", "muted"] = "default"
    group: NonEmptyText | None = None


class FlowEdge(Schema):
    source: NonEmptyText
    target: NonEmptyText
    label: NonEmptyText | None = None
    style: Literal["solid", "dashed", "animated"] = "solid"


class FlowBlock(BlockBase):
    type: Literal["flow"] = "flow"
    title: NonEmptyText | None = None
    flow_type: Literal["process", "pipeline", "hierarchy", "state_machine"]
    nodes: tuple[FlowNode, ...]
    edges: tuple[FlowEdge, ...]

    @model_validator(mode="after")
    def validate_graph(self) -> "FlowBlock":
        node_ids = tuple(node.id for node in self.nodes)
        if not node_ids:
            raise ValueError("flow must contain at least one node")
        if len(set(node_ids)) != len(node_ids):
            raise ValueError("flow node ids must be unique")
        defined_ids = set(node_ids)
        if any(edge.source not in defined_ids or edge.target not in defined_ids for edge in self.edges):
            raise ValueError("flow edges must reference defined node ids")
        return self


class QuizBlock(BlockBase):
    type: Literal["quiz"] = "quiz"
    question: NonEmptyText
    quiz_type: Literal["multiple_choice", "true_false", "fill_blank", "open"]
    options: tuple[NonEmptyText, ...] | None = None
    correct_answer: NonEmptyText | None = None
    explanation: NonEmptyText | None = None

    @model_validator(mode="after")
    def validate_quiz_shape(self) -> "QuizBlock":
        if self.quiz_type == "multiple_choice":
            if self.options is None or len(self.options) < 2:
                raise ValueError("multiple_choice quizzes require at least two options")
            if self.correct_answer is None or self.correct_answer not in self.options:
                raise ValueError("multiple_choice correct_answer must be one of the options")
        elif self.quiz_type == "true_false":
            if self.options is not None or self.correct_answer not in {"true", "false"}:
                raise ValueError("true_false quizzes require true or false as correct_answer and no options")
        elif self.quiz_type == "fill_blank":
            if self.options is not None or self.correct_answer is None:
                raise ValueError("fill_blank quizzes require correct_answer and no options")
        elif self.options is not None or self.correct_answer is not None:
            raise ValueError("open quizzes do not include options or a stored correct answer")
        return self


class PredictRevealBlock(BlockBase):
    type: Literal["predict_reveal"] = "predict_reveal"
    question: NonEmptyText
    hint: NonEmptyText | None = None
    answer: NonEmptyText


class WorkedExampleStep(Schema):
    action: NonEmptyText
    reasoning: NonEmptyText


class WorkedExampleSubgoal(Schema):
    label: NonEmptyText
    steps: tuple[WorkedExampleStep, ...]

    @field_validator("steps")
    @classmethod
    def validate_steps(cls, steps: tuple[WorkedExampleStep, ...]) -> tuple[WorkedExampleStep, ...]:
        if not steps:
            raise ValueError("worked example subgoals must contain at least one step")
        return steps


class WorkedExampleBlock(BlockBase):
    type: Literal["worked_example"] = "worked_example"
    title: NonEmptyText
    problem: NonEmptyText
    subgoals: tuple[WorkedExampleSubgoal, ...]
    takeaway: NonEmptyText

    @field_validator("subgoals")
    @classmethod
    def validate_subgoals(
        cls,
        subgoals: tuple[WorkedExampleSubgoal, ...],
    ) -> tuple[WorkedExampleSubgoal, ...]:
        if not subgoals:
            raise ValueError("worked examples must contain at least one subgoal")
        return subgoals


class MisconceptionBlock(BlockBase):
    type: Literal["misconception"] = "misconception"
    title: NonEmptyText
    wrong: NonEmptyText
    why_wrong: NonEmptyText
    correct: NonEmptyText


class AnalogyMapping(Schema):
    base: NonEmptyText
    target: NonEmptyText


class AnalogyBlock(BlockBase):
    type: Literal["analogy"] = "analogy"
    title: NonEmptyText
    base_domain: NonEmptyText
    target_domain: NonEmptyText
    mappings: tuple[AnalogyMapping, ...]
    breaks: NonEmptyText

    @field_validator("mappings")
    @classmethod
    def validate_mappings(cls, mappings: tuple[AnalogyMapping, ...]) -> tuple[AnalogyMapping, ...]:
        if not mappings:
            raise ValueError("analogies must contain at least one mapping")
        return mappings


class PlanBlockItem(Schema):
    item_key: NonEmptyText
    title: NonEmptyText
    objective: NonEmptyText
    status: Literal["not_started", "in_progress", "covered"] = "not_started"


class PlanBlockChange(Schema):
    kind: Literal["added", "updated", "removed"]
    title: NonEmptyText


class PlanBlock(BlockBase):
    type: Literal["plan"] = "plan"
    plan_id: UUID | None = None
    version: int | None = None
    status: Literal["drafting", "validated"] = "validated"
    title: NonEmptyText
    items: tuple[PlanBlockItem, ...]
    changes: tuple[PlanBlockChange, ...] = ()

    @field_validator("items")
    @classmethod
    def validate_items(cls, items: tuple[PlanBlockItem, ...]) -> tuple[PlanBlockItem, ...]:
        if not items:
            raise ValueError("plan must contain at least one item")
        item_keys = tuple(item.item_key for item in items)
        if len(set(item_keys)) != len(item_keys):
            raise ValueError("plan item keys must be unique")
        return items


class IllustrationBlock(BlockBase):
    type: Literal["illustration"] = "illustration"
    title: NonEmptyText
    alt_text: NonEmptyText
    description: NonEmptyText
    # Filled only by the sanitized job swap; apply_patch rejects it from every other origin.
    svg: NonEmptyText | None = None


Block = Annotated[
    HeadingBlock
    | TextBlock
    | CalloutBlock
    | KeyPointsBlock
    | TableBlock
    | ComparisonBlock
    | TimelineBlock
    | ChartBlock
    | FormulaBlock
    | CodeBlock
    | ImageBlock
    | FlowBlock
    | IllustrationBlock
    | QuizBlock
    | PredictRevealBlock
    | WorkedExampleBlock
    | MisconceptionBlock
    | AnalogyBlock
    | PlanBlock,
    Field(discriminator="type"),
]


class AppendOperation(Schema):
    op: Literal["append"] = "append"
    blocks: tuple[Block, ...]

    @field_validator("blocks")
    @classmethod
    def validate_block_count(cls, blocks: tuple[Block, ...]) -> tuple[Block, ...]:
        if not 1 <= len(blocks) <= 3:
            raise ValueError("append must contain between one and three blocks")
        return blocks


class InsertAfterOperation(Schema):
    op: Literal["insert_after"] = "insert_after"
    block_id: UUID
    expected_revision: int = Field(ge=1)
    blocks: tuple[Block, ...]

    @field_validator("blocks")
    @classmethod
    def validate_block_count(cls, blocks: tuple[Block, ...]) -> tuple[Block, ...]:
        if not 1 <= len(blocks) <= 3:
            raise ValueError("insert_after must contain between one and three blocks")
        return blocks


class ReplaceOperation(Schema):
    op: Literal["replace"] = "replace"
    block_id: UUID
    expected_revision: int = Field(ge=1)
    block: Block


PatchOperation = Annotated[
    AppendOperation | InsertAfterOperation | ReplaceOperation,
    Field(discriminator="op"),
]
PatchOrigin = Literal["composer", "tutor_quick", "job", "plan_projection"]


class JobCompletion(Schema):
    job_id: UUID
    outcome: Literal["succeeded", "degraded"]


class PatchCommand(Schema):
    command_id: UUID
    study_id: UUID
    run_id: UUID | None = None
    origin: PatchOrigin
    expected_canvas_version: int = Field(ge=0)
    operations: tuple[PatchOperation, ...]
    # Present only for origin='job', which resolves the placeholder and records its outcome.
    job_completion: JobCompletion | None = None
    # Pages this composition was given. None skips the pack gate (non-composition callers).
    # An empty tuple means cite nothing. composition_scope is canvas block ids and empty on
    # append; that does not strip source_refs.
    citable_pages: tuple[SourceRef, ...] | None = None

    @model_validator(mode="after")
    def limit_patch_size(self) -> "PatchCommand":
        if not self.operations:
            raise ValueError("a patch must contain at least one operation")
        block_count = sum(
            1 if isinstance(operation, ReplaceOperation) else len(operation.blocks)
            for operation in self.operations
        )
        if block_count > 3:
            raise ValueError("a patch may affect at most three blocks")
        return self

    @model_validator(mode="after")
    def validate_job_completion(self) -> "PatchCommand":
        if self.origin == "job":
            if self.job_completion is None:
                raise ValueError("job patches must carry a job_completion")
            if len(self.operations) != 1 or not isinstance(self.operations[0], ReplaceOperation):
                raise ValueError("job patches must replace exactly one placeholder block")
        elif self.job_completion is not None:
            raise ValueError("job_completion is only valid for job-origin patches")
        return self


class CommittedBlock(Schema):
    id: UUID
    position: int = Field(ge=0)
    type: str
    revision: int = Field(ge=1)
    status: str
    semantic_label: str
    payload: dict[str, object]
    source_refs: tuple[SourceRef, ...] = ()


class PatchResult(Schema):
    command_id: UUID
    study_id: UUID
    canvas_version: int = Field(ge=1)
    event_seq: int = Field(ge=1)
    blocks: tuple[CommittedBlock, ...]


class QueueIllustrationResult(Schema):
    command_id: UUID
    study_id: UUID
    job_id: UUID
    block_id: UUID
    block_revision: int = Field(ge=1)
    canvas_version: int = Field(ge=1)
    event_seq: int = Field(ge=1)


# The server grades, and interaction_events records one attempt per block revision permanently with
# no second try, so an answer key readable in devtools voids the record. The stored payload and the
# run_events audit trail keep it; the learner gets it from the interaction projection, which does not
# exist until the attempt does.
def redacted_block_payload(block_type: str, payload: dict[str, object]) -> dict[str, object]:
    """Strip the answer key no block payload may carry to the browser."""
    if block_type != "quiz" or "correct_answer" not in payload:
        return payload
    return {key: value for key, value in payload.items() if key != "correct_answer"}
