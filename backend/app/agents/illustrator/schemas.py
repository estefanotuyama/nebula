from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


# 2026-08-26 -- language gained the description AudienceFrame.language has carried all along. This
# model is filled by the Composer, which receives its own brief as brief.model_dump_json(), where
# Field(description=...) does not survive: the convention that an unrecorded language arrives as the
# literal "undetermined" reached the Tutor and never the role that copies it here. The Illustrator's
# <conversation> rule for that literal only fires if it is passed through. Hypothesis: nothing
# measures the language of an SVG label.
#
# 2026-08-28 -- level gained the same copy-through. The application always writes mixed, and without
# a description the Composer can pick beginner, intermediate, or advanced for the drawing on its own.
class IllustrationAudience(Schema):
    level: Literal["beginner", "intermediate", "advanced", "mixed"] = Field(
        description=(
            "Carry the brief's own audience.level across verbatim. The application always writes "
            "mixed because nothing records a learner level."
        )
    )
    language: NonEmptyText = Field(
        description=(
            "The language to write the drawing's visible labels in, named plainly and with its "
            "variety when that matters, such as Brazilian Portuguese rather than Portuguese. Carry "
            'the brief\'s own audience language across verbatim, including the literal "undetermined" '
            "when that is what it says."
        )
    )


class IllustrationRequest(Schema):
    """Self-contained brief for one intuition drawing; the Illustrator sees only this."""

    schema_version: Literal[1] = 1
    title: NonEmptyText
    alt_text: NonEmptyText
    description: NonEmptyText
    intuition: NonEmptyText
    audience: IllustrationAudience
    constraints: tuple[NonEmptyText, ...] = ()


class SvgArtifact(Schema):
    schema_version: Literal[1] = 1
    svg: NonEmptyText
