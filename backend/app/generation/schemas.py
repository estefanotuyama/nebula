from typing import Literal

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

# Shared field descriptions — used by every block. Defined once for consistency.
_ID_DESC = (
    "Unique block id within this study, e.g. 'blk_01'. Must be unique across all blocks in the response."
)
_ORDER_DESC = (
    "Sequential 1-based order of this block within its slice. The outer pipeline "
    "renumbers across slices, so just count up locally."
)
_SOURCE_SLIDES_DESC = (
    "For studies built from slides, the slide number(s) this block is grounded in. "
    "Required and validated for slides studies. Omit entirely for topic studies "
    "(do NOT emit this field at all in topic studies)."
)


class BlockBase(BaseModel):
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)


class HeadingBlock(BaseModel):
    type: Literal["heading"] = "heading"
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)
    level: Literal["1", "2", "3"] = Field(
        description=(
            "Heading level as a string: '1' for study/section heading, "
            "'2' for subsections, '3' for inline labels. Always a string."
        )
    )
    text: str = Field(description="The heading text in the output language.")
    color: str | None = Field(
        default=None,
        description=(
            "Semantic color for level-1 and level-2 headings: 'emerald' | 'amber' | "
            "'rose' | 'cyan' | 'violet' | 'slate'. Use null for level-3 headings."
        ),
    )

    @field_validator("level", mode="before")
    @classmethod
    def normalize_level(cls, value: object) -> object:
        if value in (1, 2, 3, "1", "2", "3"):
            return str(value)
        return value


class TextBlock(BaseModel):
    type: Literal["text"] = "text"
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)
    content: str = Field(
        description=(
            "Prose paragraph(s) in the output language. Inline markdown only "
            "(`**bold**`, `*italic*`, `` `code` ``). Do NOT include headers or bullet "
            "lists — use the heading or key_points blocks for those."
        )
    )
    style: Literal["default", "lead"] = Field(
        default="default",
        description=(
            "'lead' for the opening paragraph of the study (larger, more prominent). "
            "'default' for body paragraphs. Use 'lead' at most once per study."
        ),
    )


class CalloutBlock(BaseModel):
    type: Literal["callout"] = "callout"
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)
    variant: Literal["info", "warning", "tip", "example", "definition"] = Field(
        description=(
            "Callout variant. 'definition' for vocabulary that will be used later, "
            "'warning' for pitfalls, 'tip' for best practice, 'example' for a quick "
            "concrete instance, 'info' for neutral context."
        )
    )
    title: str | None = Field(default=None, description="Optional short title for the callout.")
    content: str = Field(description="Callout body in the output language.")


class KeyPointsItem(BaseModel):
    text: str = Field(description="One key point, a short sentence.")
    icon: str | None = Field(default=None, description="Optional lucide-react icon name.")


class KeyPointsBlock(BaseModel):
    type: Literal["key_points"] = "key_points"
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)
    title: str | None = Field(
        default=None,
        description="Optional title above the list, e.g. 'What you'll learn'.",
    )
    items: list[KeyPointsItem] = Field(
        description=(
            "1-7 key points. If you need more than 7, the section is doing too much — "
            "split it. If you have only one item, use a callout instead. "
            "Bounds enforced via the prompt, not the schema — DeepSeek strict "
            "mode (one of the supported worker providers) doesn't accept "
            "minItems/maxItems."
        ),
    )


class ComparisonColumnItem(BaseModel):
    dimension: str = Field(description="Row label, e.g. 'Time complexity'. Same dimension across columns.")
    value: str = Field(description="Cell value for this column on this dimension.")


class ComparisonColumn(BaseModel):
    label: str = Field(description="Column header, e.g. 'Quicksort'.")
    color: str | None = Field(
        default=None,
        description=("Optional accent color: 'emerald' | 'amber' | 'rose' | 'cyan' | 'violet' | 'slate'."),
    )
    items: list[ComparisonColumnItem] = Field(
        description=(
            "Cells in this column. All columns must share the same `dimension` "
            "values in the same order, or the table renders inconsistently."
        )
    )


class ComparisonBlock(BaseModel):
    type: Literal["comparison"] = "comparison"
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)
    title: str | None = Field(default=None, description="Optional title for the comparison.")
    layout: Literal["table", "cards"] = Field(
        description=(
            "'table' for dense side-by-side rows (3+ columns or 4+ dimensions). "
            "'cards' for 2-3 columns with prose-y values."
        )
    )
    columns: list[ComparisonColumn] = Field(
        description=(
            "At least 2 columns. A 1-column 'comparison' should be a "
            "key_points block instead. All columns must share the same "
            "`dimension` values in the same order. Bounds enforced via "
            "the prompt — DeepSeek strict mode doesn't accept minItems."
        ),
    )


class TimelineStep(BaseModel):
    label: str = Field(description="Step name, e.g. 'Handshake'.")
    description: str = Field(description="What happens at this step.")
    icon: str | None = Field(default=None, description="Optional lucide-react icon name.")


class TimelineBlock(BaseModel):
    type: Literal["timeline"] = "timeline"
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)
    title: str | None = Field(default=None, description="Optional title for the timeline.")
    orientation: Literal["horizontal", "vertical"] = Field(
        description=("'horizontal' for short labels (3-5 steps), 'vertical' for prose-heavy steps.")
    )
    steps: list[TimelineStep] = Field(
        description=("At least 2 ordered steps. A 1-step timeline should be a callout instead."),
    )


class DiagramNode(BaseModel):
    id: str = Field(
        description=(
            "Node id, referenced by edges. Must be unique within this diagram. "
            "Keep short and slug-like, e.g. 'client', 'auth_server'."
        )
    )
    label: str = Field(description="Display text for the node.")
    description: str | None = Field(default=None, description="Optional one-line tooltip-style description.")
    style: Literal["default", "highlight", "muted"] = Field(
        default="default",
        description=("'highlight' for the node the diagram is centered on, 'muted' for context-only nodes."),
    )


class DiagramEdge(BaseModel):
    from_: str = Field(
        alias="from",
        description=(
            "Source node id. Use the JSON key 'from' (not 'from_'). Must match a node id defined in `nodes`."
        ),
    )
    to: str = Field(description="Target node id. Must match a node id defined in `nodes`.")
    label: str | None = Field(default=None, description="Optional label rendered on the edge.")
    style: Literal["solid", "dashed"] = Field(
        default="solid",
        description=("'dashed' for conditional or async edges, 'solid' for primary flow."),
    )

    model_config = {"populate_by_name": True}


class DiagramBlock(BaseModel):
    type: Literal["diagram"] = "diagram"
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)
    title: str | None = Field(default=None, description="Optional title for the diagram.")
    diagram_type: Literal["flowchart", "tree", "graph", "er", "cycle"] = Field(
        description=(
            "'flowchart' for ordered processes, 'tree' for hierarchies, "
            "'graph' for general node-edge relationships, 'er' for "
            "entity-relationship, 'cycle' for loops. Do NOT use a diagram "
            "for flat enumerations — use key_points instead."
        )
    )
    nodes: list[DiagramNode] = Field(description="All nodes referenced by any edge must be defined here.")
    edges: list[DiagramEdge] = Field(
        description="Every edge's `from` and `to` must reference an id from `nodes`."
    )

    @model_validator(mode="after")
    def _check_edges_reference_nodes(self) -> "DiagramBlock":
        ids = [n.id for n in self.nodes]
        node_ids = set(ids)
        if len(ids) != len(node_ids):
            raise ValueError("diagram node ids must be unique")
        for edge in self.edges:
            if edge.from_ not in node_ids:
                raise ValueError(f"edge 'from' references undefined node id '{edge.from_}'")
            if edge.to not in node_ids:
                raise ValueError(f"edge 'to' references undefined node id '{edge.to}'")
        return self


class FormulaVariable(BaseModel):
    symbol: str = Field(description="Variable symbol, e.g. 'n' or 'sigma'.")
    meaning: str = Field(description="What the symbol represents in plain language.")


class FormulaBlock(BaseModel):
    type: Literal["formula"] = "formula"
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)
    latex: str = Field(description="The formula in LaTeX (without surrounding $ delimiters).")
    description: str | None = Field(default=None, description="Optional one-sentence prose explanation.")
    variables: list[FormulaVariable] | None = Field(
        default=None, description="Variable glossary, ordered by appearance."
    )


class CodeBlock(BaseModel):
    type: Literal["code"] = "code"
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)
    language: str = Field(description=("Language id for syntax highlighting, e.g. 'python', 'sql'."))
    code: str = Field(description="The code body. No surrounding triple-backticks.")
    title: str | None = Field(default=None, description="Optional title, e.g. 'binary_search.py'.")
    explanation: str | None = Field(
        default=None,
        description=(
            "Optional one-paragraph prose explanation. For multi-step procedures, prefer worked_example."
        ),
    )


class ImageRefBlock(BaseModel):
    type: Literal["image_ref"] = "image_ref"
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] = Field(
        description=("Required for image_ref. The slide number(s) the image came from."),
    )
    order: int = Field(description=_ORDER_DESC)
    slide_number: int = Field(
        description=(
            "Copy verbatim from the [Image slide_number=N image_index=M] label "
            "that precedes the image — do not infer or renumber."
        ),
    )
    image_index: int = Field(
        description=(
            "Copy verbatim the image_index from the [Image slide_number=N "
            "image_index=M] label that precedes the image."
        ),
    )
    alt_text: str = Field(description="Accessible text description of the image.")
    explanation: str = Field(description="What the image shows and why it matters in this section.")


class InteractiveParameter(BaseModel):
    name: str = Field(description="Display name for the slider, e.g. 'Sample size'.")
    variable: str = Field(description="Variable name used in output expressions, e.g. 'n'.")
    min: float = Field(description="Minimum slider value.")
    max: float = Field(description="Maximum slider value.")
    step: float = Field(description="Slider step size.")
    default: float = Field(description="Initial slider value, between min and max.")


class InteractiveOutput(BaseModel):
    label: str = Field(description="Display label for this output.")
    expression: str = Field(
        description=(
            "Math expression in terms of the parameter `variable` names, e.g. 'n * log(n)'. "
            "Allowed: + - * / ^, parens, and the bare functions "
            "log, sqrt, min, max, abs, floor, ceil, round. Do NOT prefix with Math."
        )
    )
    chart_type: Literal["line", "bar"] | None = Field(
        default=None, description="Optional chart type if this output should plot."
    )


class SliderChartConfig(BaseModel):
    widget_type: Literal["slider_chart"] = Field(
        default="slider_chart",
        description="Must equal the parent InteractiveBlock's widget_type exactly.",
    )
    parameters: list[InteractiveParameter]
    outputs: list[InteractiveOutput]


class ToggleContent(BaseModel):
    label: str = Field(description="Tab label, e.g. 'Before' / 'After'.")
    content: str = Field(description="Body content for this tab.")


class ToggleComparisonConfig(BaseModel):
    widget_type: Literal["toggle_comparison"] = Field(
        default="toggle_comparison",
        description="Must equal the parent InteractiveBlock's widget_type exactly.",
    )
    option_a: ToggleContent
    option_b: ToggleContent


class InputOutputCase(BaseModel):
    input_match: str = Field(description="Input value or pattern this case matches.")
    output: str = Field(description="What to display when input matches.")
    explanation: str = Field(description="Why this output is correct for this input.")


class InputOutputConfig(BaseModel):
    widget_type: Literal["input_output"] = Field(
        default="input_output",
        description="Must equal the parent InteractiveBlock's widget_type exactly.",
    )
    input_label: str
    input_type: Literal["text", "number", "select"]
    options: list[str] | None = None
    cases: list[InputOutputCase]


class StepState(BaseModel):
    state: str = Field(description="Short state name, e.g. 'idle' or 'connected'.")
    description: str = Field(description="What's happening in this state.")
    highlight: list[str] = Field(
        default_factory=list,
        description="Optional list of node ids (or row labels) to highlight in this state.",
    )


class StepSimulatorConfig(BaseModel):
    widget_type: Literal["step_simulator"] = Field(
        default="step_simulator",
        description="Must equal the parent InteractiveBlock's widget_type exactly.",
    )
    steps: list[StepState]


class InteractiveBlock(BaseModel):
    type: Literal["interactive"] = "interactive"
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)
    title: str = Field(description="Title shown above the widget.")
    description: str = Field(
        description="One-sentence prompt telling the student what to do with the widget."
    )
    widget_type: Literal["slider_chart", "toggle_comparison", "input_output", "step_simulator"] = Field(
        description=(
            "Choose ONE widget type. CRITICAL: the `config` object's `widget_type` "
            "field MUST equal this value exactly. Common failure: setting "
            "widget_type='slider_chart' here but config.widget_type='toggle_comparison' — "
            "this fails validation and the whole study fails. Match them."
        )
    )
    config: SliderChartConfig | ToggleComparisonConfig | InputOutputConfig | StepSimulatorConfig = Field(
        description=(
            "The widget configuration. Its shape is determined by `widget_type`. "
            "Use SliderChartConfig for 'slider_chart', ToggleComparisonConfig for "
            "'toggle_comparison', InputOutputConfig for 'input_output', "
            "StepSimulatorConfig for 'step_simulator'. "
            "CRITICAL: config.widget_type must equal the parent widget_type exactly."
        )
    )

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
    id: str = Field(description=_ID_DESC)
    source_slides: list[int] | None = Field(default=None, description=_SOURCE_SLIDES_DESC)
    order: int = Field(description=_ORDER_DESC)
    question: str = Field(description="The quiz question.")
    quiz_type: Literal["multiple_choice", "true_false", "fill_blank"] = Field(
        description=(
            "'multiple_choice' requires `options`. 'true_false' has no options. "
            "'fill_blank' uses `correct_answer` as the expected answer."
        )
    )
    options: list[str] | None = Field(
        default=None,
        description="3-5 options, required for multiple_choice. Omit for other types.",
    )
    correct_answer: str = Field(
        description=(
            "For multiple_choice, the exact text of the correct option. For "
            "true_false, 'true' or 'false'. For fill_blank, the expected text."
        )
    )
    explanation: str = Field(description="Why this is the correct answer. Shown after the student answers.")


class AnalogyMapping(BaseModel):
    base: str = Field(description="The familiar concept the analogy borrows from.")
    target: str = Field(description="The thing being explained that maps to `base`.")


class AnalogyBlock(BlockBase):
    type: Literal["analogy"] = "analogy"
    title: str = Field(description="Short analogy title, e.g. 'TCP as certified mail'.")
    base_domain: str = Field(description="The familiar domain, e.g. 'postal service'.")
    target_domain: str = Field(description="The unfamiliar domain being explained.")
    mappings: list[AnalogyMapping] = Field(
        description="Concept-by-concept mappings between base and target.",
    )
    breaks: str = Field(
        description=(
            "Where the analogy breaks down. Stating the break is essential — analogies "
            "without acknowledged limits mislead."
        )
    )


class WorkedExampleStep(BaseModel):
    action: str = Field(description="What to do at this step.")
    reasoning: str = Field(description="Why this step is correct.")


class WorkedExampleSubgoal(BaseModel):
    label: str = Field(description="Subgoal name, e.g. 'Set up the recurrence'.")
    steps: list[WorkedExampleStep] = Field(description="Ordered steps to achieve this subgoal.")


class WorkedExampleBlock(BlockBase):
    type: Literal["worked_example"] = "worked_example"
    title: str = Field(description="Title of the worked example.")
    problem: str = Field(description="Problem statement in the output language.")
    subgoals: list[WorkedExampleSubgoal] = Field(
        description=(
            "Decompose the solution into subgoals, each with its own ordered steps. "
            "This structure makes the reasoning observable, not just the answer."
        ),
    )
    takeaway: str = Field(description="One-sentence generalization the student should remember.")


class MisconceptionBlock(BlockBase):
    type: Literal["misconception"] = "misconception"
    title: str = Field(description="Short title naming the misconception.")
    wrong: str = Field(description="The common wrong belief, stated plainly.")
    why_wrong: str = Field(description="Why the wrong belief is appealing but incorrect.")
    correct: str = Field(description="The correct understanding, stated plainly.")


class PredictRevealBlock(BlockBase):
    type: Literal["predict_reveal"] = "predict_reveal"
    question: str = Field(
        description=(
            "A counterintuitive question the student should attempt before reading on. "
            "Use BEFORE the explanation, not after."
        )
    )
    hint: str | None = Field(default=None, description="Optional nudge.")
    answer: str = Field(description="The revealed answer with brief reasoning.")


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
