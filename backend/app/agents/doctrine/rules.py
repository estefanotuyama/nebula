from dataclasses import dataclass


@dataclass(frozen=True)
class DoctrineRule:
    tag: str
    text: str


DOCTRINE_RULES = (
    DoctrineRule("PED-CLT-01", "Manage working memory by removing extraneous detail and staging complexity."),
    DoctrineRule("PED-CLT-02", "Teach prerequisites and vocabulary before requiring them in an explanation."),
    DoctrineRule(
        "PED-DC-01",
        "When another representation makes a relationship clearer, connect it explicitly to the "
        "verbal explanation.",
    ),
    DoctrineRule(
        "PED-ICAP-01",
        "Move learners from reading toward predicting, retrieving, constructing, and explaining.",
    ),
    DoctrineRule(
        "PED-DD-01",
        "Use retrieval, generation, and productive difficulty after enough support exists.",
    ),
    DoctrineRule(
        "PED-ARC-01",
        "Find the core insight, prerequisites, confusable pairs, and consequences before authoring.",
    ),
    DoctrineRule(
        "PED-ARC-02",
        "Open with relevance, a short map, and the central term when vocabulary unlocks the topic.",
    ),
    DoctrineRule("PED-ELAB-01", "Ground abstract claims in a concrete, specific instance."),
    DoctrineRule("PED-ELAB-02", "Connect new ideas to prior knowledge and state why the connection matters."),
    DoctrineRule("PED-ELAB-03", "Explain consequences and failure cases, not only the nominal definition."),
    DoctrineRule("PED-ANALOGY-01", "Map relational structure in an analogy and state its breaking point."),
    DoctrineRule("PED-CONTRAST-01", "Use discriminative contrast for concepts the learner may confuse."),
    DoctrineRule("PED-CONCRETE-01", "Fade from concrete instance to representation to formal notation."),
    DoctrineRule(
        "PED-PROGRESS-01",
        "Build each idea on prerequisites established in this segment, earlier canvas content, or "
        "explicit context; place simple cases before edge cases and why before how.",
    ),
    DoctrineRule(
        "PED-ACTIVE-01",
        "Use prediction, retrieval, construction, or explanation when the move advances understanding "
        "and enough support exists.",
    ),
    DoctrineRule(
        "PED-RETRIEVAL-01",
        "Use retrieval after teaching; for independent practice after a worked example, use a "
        "different application unless the brief explicitly asks to practice that example. "
        "Use prediction before a counterintuitive explanation.",
    ),
    DoctrineRule(
        "PED-MISCONCEPTION-01",
        "Repair a specific wrong model by naming it, refuting it, and replacing it.",
    ),
    DoctrineRule("PED-PROCEDURE-01", "For procedures, show subgoals and the reasoning behind each step."),
    DoctrineRule("PED-SIGNAL-01", "Use headings to signal conceptual structure rather than source order."),
    DoctrineRule("PED-RETENTION-01", "Close a major section with concise retrieval-friendly takeaways."),
    DoctrineRule(
        "PED-TRANSFORM-01",
        "Transform source fragments into explanations that expose meaning, motivation, and connections.",
    ),
    DoctrineRule(
        "PED-COMPLETE-01",
        "Cover the requested scope while grouping related ideas into a coherent through-line.",
    ),
    DoctrineRule(
        "PED-CHECK-01",
        "For a mechanically checkable example, verify before committing that its intermediate steps, "
        "final conclusion, and representation agree with the stated rules; use a boundary or "
        "counterexample when it tests the distinction.",
    ),
    DoctrineRule(
        "PED-VOICE-01",
        "Use direct, precise, respectful language without textbook distance, hype, or condescension.",
    ),
    DoctrineRule(
        "PED-META-01",
        "Exclude course logistics and presentation meta-content from subject teaching.",
    ),
    DoctrineRule(
        "VIS-VARIETY-01",
        "Choose prose, a representation, or an active move for what it clarifies, not for format variety.",
    ),
    DoctrineRule(
        "VIS-ROUTING-01",
        "Use structured blocks when they preserve the subject faithfully: flow for generic "
        "relationships, chart for quantity, and comparison for contrast. Use illustration when "
        "conventional subject notation or geometry is essential, or a metaphor best conveys intuition.",
    ),
    DoctrineRule("VIS-TABLE-01", "Use tables for structured facts, not discriminative contrast."),
    DoctrineRule("VIS-TIMELINE-01", "Use timelines only for strictly linear sequences."),
    DoctrineRule(
        "VIS-FLOW-01",
        "Use flows only when relationships, hierarchy, process, or state genuinely matter.",
    ),
    DoctrineRule(
        "VIS-FORMULA-01",
        "Introduce formulas with meaning, a concrete case, and a variable legend.",
    ),
    DoctrineRule("VIS-CODE-01", "Use short code to demonstrate one idea and explain what it does and why."),
    DoctrineRule("VIS-IMAGE-01", "Use source imagery only when supplied material actually provides it."),
)


RULES_BY_TAG = {rule.tag: rule for rule in DOCTRINE_RULES}
