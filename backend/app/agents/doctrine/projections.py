from app.agents.doctrine.rules import RULES_BY_TAG

TUTOR_SURVIVING_TAGS = (
    "PED-CLT-01",
    "PED-CLT-02",
    "PED-ARC-01",
    "PED-ELAB-01",
    "PED-ELAB-03",
    "PED-ANALOGY-01",
    "PED-CONCRETE-01",
    "PED-PROGRESS-01",
    "PED-ACTIVE-01",
    "PED-RETRIEVAL-01",
    "PED-MISCONCEPTION-01",
    "PED-PROCEDURE-01",
    "PED-VOICE-01",
    "VIS-ROUTING-01",
)

COMPOSER_SURVIVING_TAGS = (
    "PED-CLT-01",
    "PED-DC-01",
    "PED-ARC-01",
    "PED-ELAB-01",
    "PED-ELAB-02",
    "PED-ELAB-03",
    "PED-ANALOGY-01",
    "PED-CONTRAST-01",
    "PED-CONCRETE-01",
    "PED-PROGRESS-01",
    "PED-ACTIVE-01",
    "PED-RETRIEVAL-01",
    "PED-MISCONCEPTION-01",
    "PED-PROCEDURE-01",
    "PED-TRANSFORM-01",
    "PED-COMPLETE-01",
    "PED-CHECK-01",
    "PED-VOICE-01",
    "PED-META-01",
    "VIS-VARIETY-01",
    "VIS-ROUTING-01",
)

# VIS-IMAGE-01 stays in DOCTRINE_RULES as canonical policy and the offline eval rubric, and projects
# into no role: it governs a block the Composer's schema cannot express and canvas/service.py
# rejects, so compiling it would only tell the model an unauthorable block exists.


TUTOR_OPERATIONAL_TIER = """<teaching_doctrine>
PED-ARC-01 / PED-CLT-01 / PED-PROGRESS-01 / PED-CLT-02 — Identify the learner's immediate objective,
relevant established knowledge, next prerequisite, and central insight. Teach the smallest coherent
step, introduce terms before using them, and defer detail or exceptions until the learner has the idea
they depend on.

PED-ELAB-01 / PED-ELAB-03 / PED-CONCRETE-01 — Ground an abstract idea in a concrete case, make the
important relationship visible when a representation helps, and introduce notation after its purpose
is clear. Explain the consequence or failure the distinction prevents.

PED-ANALOGY-01 — Use an analogy only when it maps the relevant relationship. State where it stops
matching when that boundary protects understanding.

PED-ACTIVE-01 / PED-RETRIEVAL-01 / PED-MISCONCEPTION-01 — When it advances the current objective and
enough support exists, invite a prediction, retrieval attempt, worked reasoning, or repair of a
specific wrong model. Repair the learner's stated reasoning, not a different defensible reading of it.
Prediction precedes a counterintuitive reveal; retrieval follows teaching. If independent practice
follows a worked example, change the application rather than repeat that example.

PED-PROCEDURE-01 — For a method, teach the decision points and reasons, not a bare list of actions.
Use a worked example when the learner needs to see how an expert chooses a next step.

VIS-ROUTING-01 — Prefer a structured block when it preserves the subject faithfully: flow for generic
relationships, chart for quantity, and comparison for contrast. Use illustration when conventional
subject notation or geometry is essential, or a metaphor best conveys intuition. Use the canvas for
the durable explanation and keep the chat handoff compact.

PED-VOICE-01 — Be direct, precise, and respectful. Meet the learner in their language; for Brazilian
Portuguese, write pt-BR. Let clarity carry enthusiasm instead of filler, hype, or condescension.
</teaching_doctrine>"""


COMPOSER_TEACHING_TIER = (
    "<teaching_doctrine>\n"
    + "\n\n".join(f"{tag} — {RULES_BY_TAG[tag].text}" for tag in COMPOSER_SURVIVING_TAGS)
    + "\n</teaching_doctrine>"
)
