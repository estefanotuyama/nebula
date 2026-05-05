from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

BlockType = Literal[
    "heading",
    "text",
    "callout",
    "key_points",
    "comparison",
    "timeline",
    "diagram",
    "formula",
    "code",
    "image_ref",
    "interactive",
    "quiz",
    "analogy",
    "worked_example",
    "misconception",
    "predict_reveal",
]


class BlockBase(BaseModel):
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int


class HeadingBlock(BaseModel):
    type: Literal["heading"] = "heading"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    level: Literal["1", "2", "3"]
    text: str
    color: str | None = None

    @field_validator("level", mode="before")
    @classmethod
    def normalize_level(cls, value: object) -> object:
        if value in (1, 2, 3, "1", "2", "3"):
            return str(value)
        return value


class TextBlock(BaseModel):
    type: Literal["text"] = "text"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    content: str
    style: Literal["default", "lead"] = "default"


class CalloutBlock(BaseModel):
    type: Literal["callout"] = "callout"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    variant: Literal["info", "warning", "tip", "example", "definition"]
    title: str | None = None
    content: str


class KeyPointsItem(BaseModel):
    text: str
    icon: str | None = None


class KeyPointsBlock(BaseModel):
    type: Literal["key_points"] = "key_points"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    title: str | None = None
    items: list[KeyPointsItem] = Field(min_length=1, max_length=7)


class ComparisonColumnItem(BaseModel):
    dimension: str
    value: str


class ComparisonColumn(BaseModel):
    label: str
    color: str | None = None
    items: list[ComparisonColumnItem]


class ComparisonBlock(BaseModel):
    type: Literal["comparison"] = "comparison"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    title: str | None = None
    layout: Literal["table", "cards"]
    columns: list[ComparisonColumn] = Field(min_length=2)


class TimelineStep(BaseModel):
    label: str
    description: str
    icon: str | None = None


class TimelineBlock(BaseModel):
    type: Literal["timeline"] = "timeline"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    title: str | None = None
    orientation: Literal["horizontal", "vertical"]
    steps: list[TimelineStep] = Field(min_length=2)


class DiagramNode(BaseModel):
    id: str
    label: str
    description: str | None = None
    style: Literal["default", "highlight", "muted"] = "default"


class DiagramEdge(BaseModel):
    from_: str = Field(alias="from")
    to: str
    label: str | None = None
    style: Literal["solid", "dashed"] = "solid"

    model_config = {"populate_by_name": True}


class DiagramBlock(BaseModel):
    type: Literal["diagram"] = "diagram"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    title: str | None = None
    diagram_type: Literal["flowchart", "tree", "graph", "er", "cycle"]
    nodes: list[DiagramNode]
    edges: list[DiagramEdge]


class FormulaVariable(BaseModel):
    symbol: str
    meaning: str


class FormulaBlock(BaseModel):
    type: Literal["formula"] = "formula"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    latex: str
    description: str | None = None
    variables: list[FormulaVariable] | None = None


class CodeBlock(BaseModel):
    type: Literal["code"] = "code"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    language: str
    code: str
    title: str | None = None
    explanation: str | None = None


class ImageRefBlock(BaseModel):
    type: Literal["image_ref"] = "image_ref"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    slide_number: int
    image_index: int
    alt_text: str
    explanation: str


class InteractiveParameter(BaseModel):
    name: str
    variable: str
    min: float
    max: float
    step: float
    default: float


class InteractiveOutput(BaseModel):
    label: str
    expression: str
    chart_type: Literal["line", "bar"] | None = None


class SliderChartConfig(BaseModel):
    widget_type: Literal["slider_chart"] = "slider_chart"
    parameters: list[InteractiveParameter]
    outputs: list[InteractiveOutput]


class ToggleContent(BaseModel):
    label: str
    content: str


class ToggleComparisonConfig(BaseModel):
    widget_type: Literal["toggle_comparison"] = "toggle_comparison"
    option_a: ToggleContent
    option_b: ToggleContent


class InputOutputCase(BaseModel):
    input_match: str
    output: str
    explanation: str


class InputOutputConfig(BaseModel):
    widget_type: Literal["input_output"] = "input_output"
    input_label: str
    input_type: Literal["text", "number", "select"]
    options: list[str] | None = None
    cases: list[InputOutputCase]


class StepState(BaseModel):
    state: str
    description: str
    highlight: list[str] = []


class StepSimulatorConfig(BaseModel):
    widget_type: Literal["step_simulator"] = "step_simulator"
    steps: list[StepState]


class InteractiveBlock(BaseModel):
    type: Literal["interactive"] = "interactive"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    title: str
    description: str
    widget_type: Literal[
        "slider_chart", "toggle_comparison", "input_output", "step_simulator"
    ]
    config: Annotated[
        SliderChartConfig
        | ToggleComparisonConfig
        | InputOutputConfig
        | StepSimulatorConfig,
        Field(discriminator="widget_type"),
    ]

    @model_validator(mode="after")
    def _check_widget_type_consistency(self) -> "InteractiveBlock":
        if self.config.widget_type != self.widget_type:
            raise ValueError(
                f"widget_type mismatch: block has '{self.widget_type}' "
                f"but config has '{self.config.widget_type}'"
            )
        return self


class QuizBlock(BaseModel):
    type: Literal["quiz"] = "quiz"
    id: str
    source_slides: list[int] = Field(min_length=1)
    order: int
    question: str
    quiz_type: Literal["multiple_choice", "true_false", "fill_blank"]
    options: list[str] | None = None
    correct_answer: str
    explanation: str


class AnalogyMapping(BaseModel):
    base: str
    target: str


class AnalogyBlock(BlockBase):
    type: Literal["analogy"] = "analogy"
    title: str
    base_domain: str
    target_domain: str
    mappings: list[AnalogyMapping] = Field(min_length=1)
    breaks: str


class WorkedExampleStep(BaseModel):
    action: str
    reasoning: str


class WorkedExampleSubgoal(BaseModel):
    label: str
    steps: list[WorkedExampleStep] = Field(min_length=1)


class WorkedExampleBlock(BlockBase):
    type: Literal["worked_example"] = "worked_example"
    title: str
    problem: str
    subgoals: list[WorkedExampleSubgoal] = Field(min_length=1)
    takeaway: str


class MisconceptionBlock(BlockBase):
    type: Literal["misconception"] = "misconception"
    title: str
    wrong: str
    why_wrong: str
    correct: str


class PredictRevealBlock(BlockBase):
    type: Literal["predict_reveal"] = "predict_reveal"
    question: str
    hint: str | None = None
    answer: str


Block = (
    HeadingBlock
    | TextBlock
    | CalloutBlock
    | KeyPointsBlock
    | ComparisonBlock
    | TimelineBlock
    | DiagramBlock
    | FormulaBlock
    | CodeBlock
    | ImageRefBlock
    | InteractiveBlock
    | QuizBlock
    | AnalogyBlock
    | WorkedExampleBlock
    | MisconceptionBlock
    | PredictRevealBlock
)


class StudyContent(BaseModel):
    title: str
    summary: str
    blocks: list[Block]


class SectionBlocks(BaseModel):
    """Response shape for a single-section render call."""

    blocks: list[Block]
