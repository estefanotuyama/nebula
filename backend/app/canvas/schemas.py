from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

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


Block = Annotated[
    HeadingBlock | TextBlock | CalloutBlock | KeyPointsBlock | CodeBlock,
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


class PatchCommand(Schema):
    command_id: UUID
    study_id: UUID
    run_id: UUID | None = None
    origin: PatchOrigin
    expected_canvas_version: int = Field(ge=0)
    operations: tuple[PatchOperation, ...]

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
