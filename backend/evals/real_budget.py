import fcntl
import json
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from time import perf_counter
from typing import Any, cast
from uuid import uuid4

from genai_prices import calc_price
from pydantic_ai import RunContext
from pydantic_ai.messages import (
    BaseToolReturnPart,
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models import Model, ModelRequestParameters, StreamedResponse
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings

MAX_SPEND = Decimal("4.50")
MAX_INPUT_TOKENS = 1_050_000
MAX_OUTPUT_TOKENS = 16_384
# Published Luna long-context/cache-write rates are the most expensive standard rates.
INPUT_USD_PER_MILLION = Decimal("0.25")
OUTPUT_USD_PER_MILLION = Decimal("0.75")
RESERVATION = (
    MAX_INPUT_TOKENS * INPUT_USD_PER_MILLION + MAX_OUTPUT_TOKENS * OUTPUT_USD_PER_MILLION
) / 1_000_000


class BudgetExceeded(RuntimeError):
    pass


class BudgetLedger:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.case_name = ""
        self.attempt_id = ""
        self.turn_index: int | None = None
        self._lock_fd: int | None = None
        self._journal: Any = None
        self._charges: dict[str, Decimal] = {}

    def __enter__(self) -> "BudgetLedger":
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._lock_fd = os.open(f"{self.path}.lock", os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(self._lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._journal = os.fdopen(
                os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_APPEND, 0o600), "a+", encoding="utf-8"
            )
            self._journal.seek(0)
            for line in self._journal:
                event = json.loads(line)
                if event["kind"] == "reserve":
                    request_id = event["request_id"]
                    if request_id in self._charges:
                        raise ValueError("duplicate budget reservation")
                    self._charges[request_id] = Decimal(event["reserved_usd"])
                elif event["kind"] == "settle":
                    request_id = event["request_id"]
                    if request_id not in self._charges:
                        raise ValueError("budget settlement without reservation")
                    self._charges[request_id] = Decimal(event["accounted_upper_bound_usd"])
            if self.spent > MAX_SPEND:
                raise BudgetExceeded("existing ledger exceeds the approved ceiling")
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *_exc: object) -> None:
        if self._journal is not None:
            self._journal.close()
            self._journal = None
        if self._lock_fd is not None:
            fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
            os.close(self._lock_fd)
            self._lock_fd = None

    @property
    def spent(self) -> Decimal:
        return sum(self._charges.values(), Decimal())

    def reserve(self, *, role: str, model: str, thinking: object) -> str:
        if self.spent + RESERVATION > MAX_SPEND:
            self._append({"kind": "denied", "case": self.case_name, "turn_index": self.turn_index})
            raise BudgetExceeded("next Luna request cannot be reserved within US$4.50")
        request_id = str(uuid4())
        self._append(
            {
                "kind": "reserve",
                "request_id": request_id,
                "case": self.case_name,
                "attempt_id": self.attempt_id,
                "turn_index": self.turn_index,
                "role": role,
                "model": model,
                "thinking": thinking,
                "max_output_tokens": MAX_OUTPUT_TOKENS,
                "service_tier": "default",
                "reserved_usd": str(RESERVATION),
                "at": datetime.now(UTC).isoformat(),
            }
        )
        self._charges[request_id] = RESERVATION
        return request_id

    def settle(self, request_id: str, response: ModelResponse, elapsed_seconds: float) -> None:
        usage = response.usage
        if response.state != "complete" or usage.input_tokens <= 0 or usage.output_tokens <= 0:
            self.note(request_id, "usage_unknown", response=response)
            return
        charge = (
            usage.input_tokens * INPUT_USD_PER_MILLION + usage.output_tokens * OUTPUT_USD_PER_MILLION
        ) / 1_000_000
        if charge > RESERVATION:
            self.note(request_id, "usage_exceeded_reservation")
            raise BudgetExceeded("provider usage exceeded the conservative reservation")
        estimate = calc_price(usage, "gpt-6-luna", provider_id="openai").total_price
        self._append(
            {
                "kind": "settle",
                "request_id": request_id,
                "accounted_upper_bound_usd": str(charge),
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "cache_read_tokens": usage.cache_read_tokens,
                "cache_write_tokens": usage.cache_write_tokens,
                "usage_details": usage.details,
                "genai_prices_estimate_usd": str(estimate),
                "provider_response_id": response.provider_response_id,
                "elapsed_seconds": elapsed_seconds,
                "output_parts": _output_parts(response),
                "at": datetime.now(UTC).isoformat(),
            }
        )
        self._charges[request_id] = charge

    def note(self, request_id: str, outcome: str, *, response: ModelResponse | None = None) -> None:
        self._append(
            {
                "kind": "outcome",
                "request_id": request_id,
                "outcome": outcome,
                "output_parts": _output_parts(response) if response is not None else None,
                "at": datetime.now(UTC).isoformat(),
            }
        )

    def request_ids(self, case_name: str, turn_index: int) -> list[str]:
        self._journal.flush()
        with self.path.open(encoding="utf-8") as journal:
            return [
                event["request_id"]
                for line in journal
                if (event := json.loads(line))["kind"] == "reserve"
                and event["case"] == case_name
                and event.get("attempt_id", "") == self.attempt_id
                and event["turn_index"] == turn_index
            ]

    def _append(self, event: dict[str, object]) -> None:
        self._journal.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")
        self._journal.flush()
        os.fsync(self._journal.fileno())


def _output_parts(response: ModelResponse) -> list[dict[str, object]]:
    parts: list[dict[str, object]] = []
    for part in response.parts:
        if isinstance(part, TextPart):
            parts.append({"kind": "text", "content": part.content})
        elif isinstance(part, ToolCallPart):
            parts.append({"kind": "tool_call", "tool_name": part.tool_name, "args": part.args_as_json_str()})
        else:
            parts.append({"kind": part.part_kind})
    return parts


class BudgetedModel(WrapperModel):
    def __init__(self, wrapped: Model, ledger: BudgetLedger, role: str) -> None:
        super().__init__(wrapped)
        self.ledger = ledger
        self.role = role

    def _capped_settings(self, settings: ModelSettings | None) -> ModelSettings:
        return cast(
            ModelSettings,
            {**(settings or {}), "max_tokens": MAX_OUTPUT_TOKENS, "openai_service_tier": "default"},
        )

    @staticmethod
    def _require_text_only(messages: list[ModelMessage], parameters: ModelRequestParameters) -> None:
        if parameters.native_tools or parameters.allow_image_output:
            raise ValueError("real teaching eval rejects billed native tools and image output")
        for message in messages:
            for part in message.parts:
                if isinstance(part, UserPromptPart) and not isinstance(part.content, str):
                    raise ValueError("real teaching eval accepts text-only learner input")
                if isinstance(part, BaseToolReturnPart) and part.files:
                    raise ValueError("real teaching eval rejects multimodal tool returns")

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        self._require_text_only(messages, model_request_parameters)
        request_id = self.ledger.reserve(
            role=self.role, model=self.model_id, thinking=(model_settings or {}).get("thinking")
        )
        started = perf_counter()
        try:
            response = await self.wrapped.request(
                messages, self._capped_settings(model_settings), model_request_parameters
            )
        except BaseException as exc:
            self.ledger.note(request_id, type(exc).__name__)
            raise
        self.ledger.settle(request_id, response, perf_counter() - started)
        return response

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        self._require_text_only(messages, model_request_parameters)
        request_id = self.ledger.reserve(
            role=self.role, model=self.model_id, thinking=(model_settings or {}).get("thinking")
        )
        started = perf_counter()
        stream: StreamedResponse | None = None
        try:
            async with self.wrapped.request_stream(
                messages, self._capped_settings(model_settings), model_request_parameters, run_context
            ) as stream:
                yield stream
        except BaseException as exc:
            self.ledger.note(
                request_id, type(exc).__name__, response=stream.get() if stream is not None else None
            )
            raise
        assert stream is not None
        self.ledger.settle(request_id, stream.get(), perf_counter() - started)
