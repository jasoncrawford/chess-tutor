"""Provider-facing domain service for one hosted coaching turn."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import socket
import time
import uuid
from collections.abc import Mapping

from CoachingServer.chess_native_compiler import (
    PROMPT_GENERATORS,
    parse_neutral_request,
)
from CoachingServer.model_configuration import HostedModelConfiguration
from CoachingServer.provider_envelope import (
    validate_continuation_id,
    validate_provider_envelope,
)
from CoachingServer.structured_logging import emit_event
from Tools.CoachingEval.openai_responses import OpenAIResponsesError
from Tools.CoachingEval.chess_native_response import (
    ChessNativeResponseContract,
    ChessNativeResponseValidationError,
)
from Tools.CoachingEval.visual_response import VisualResponseContract


_MAXIMUM_TOKEN_COUNT = 1_000_000_000
_MAXIMUM_LATENCY_MILLISECONDS = 120_000.0
_ENVELOPE_FIELDS = {
    "schemaVersion",
    "gameID",
    "episodeID",
    "request",
    "previousResponseID",
}


class HostedCoachingServiceError(RuntimeError):
    """A stable public failure without provider or request content."""

    _MESSAGES = {
        "invalidRequest": "The coaching request is invalid.",
        "providerTimeout": "Coaching took too long to respond.",
        "providerUnavailable": "Coaching is temporarily unavailable.",
        "invalidProviderResponse": "The coaching response was invalid.",
    }

    def __init__(self, code: str, diagnostics: dict[str, object] | None = None):
        if code not in self._MESSAGES:
            code = "providerUnavailable"
        super().__init__(self._MESSAGES[code])
        self.code = code
        self.diagnostics = diagnostics


@dataclass(frozen=True)
class HostedCoachingCompletion:
    response: dict[str, object]
    diagnostics: dict[str, object]


class HostedCoachingService:
    def __init__(
        self,
        *,
        provider,
        configuration: HostedModelConfiguration,
        clock=time.monotonic,
        enrich_compilation=None,
    ):
        if not callable(getattr(provider, "complete", None)):
            raise ValueError("provider must implement complete")
        if not isinstance(configuration, HostedModelConfiguration):
            raise ValueError("configuration must be a HostedModelConfiguration")
        if not callable(clock):
            raise ValueError("clock must be callable")
        self._provider = provider
        self._configuration = configuration
        self._clock = clock
        self._enrich_compilation = enrich_compilation

    def complete(
        self,
        request: Mapping[str, object],
        *,
        trace_id: str = "direct",
    ) -> HostedCoachingCompletion:
        try:
            (
                neutral_request,
                previous_response_id,
                game_id,
                episode_id,
            ) = _parse_envelope(request, visual=self._configuration.response_contract == "chess-native-v14")
            normalized_request = parse_neutral_request(neutral_request)
            is_follow_up = previous_response_id is not None
            compiler = PROMPT_GENERATORS[self._configuration.user_prompt_generator][int(is_follow_up)]
            compilation = compiler(
                neutral_request,
                self._configuration.prompt_version,
            )
            if self._enrich_compilation is not None:
                compilation = self._enrich_compilation(normalized_request, compilation)
        except (TypeError, ValueError):
            raise HostedCoachingServiceError("invalidRequest") from None
        request_kind = "follow_up" if is_follow_up else "initial"
        correlation = {
            "trace_id": trace_id,
            "game_id": game_id,
            "episode_id": episode_id,
        }
        request_summary = _request_summary(
            normalized_request,
            compilation=compilation,
            request_kind=request_kind,
        )
        reasoning_effort = self._configuration.reasoning_effort(
            normalized_request,
            is_follow_up,
        )
        emit_event(
            "request_compiled",
            **correlation,
            request_kind=request_kind,
        )

        if self._configuration.response_contract == "chess-native-v14":
            contract = VisualResponseContract.from_request(
                normalized_request, delivery_policy=self._configuration.delivery_policy
            )
        else:
            contract = ChessNativeResponseContract(
                actions=compilation.actions,
                allowable_moves=compilation.allowable_moves,
                expected_responses=compilation.expected_responses,
            )
        started = self._clock()
        emit_event(
            "provider_request_started",
            **correlation,
            request_kind=request_kind,
            model=self._configuration.model,
            reasoning_effort=reasoning_effort,
            timeout_seconds=self._configuration.timeout_seconds,
        )
        provider_response = None
        provider_error = None
        provider_returned = False
        for _attempt in range(self._configuration.maximum_attempts):
            try:
                provider_response = self._provider.complete(
                    system_prompt=self._configuration.system_prompt,
                    user_prompt=compilation.markdown,
                    schema=contract.json_schema(),
                    model=self._configuration.model,
                    reasoning_effort=reasoning_effort,
                    maximum_output_tokens=self._configuration.maximum_output_tokens,
                    timeout=self._configuration.timeout_seconds,
                    previous_response_id=(
                        previous_response_id
                        if self._configuration.conversation_reuse
                        else None
                    ),
                    store=self._configuration.store,
                )
                provider_returned = True
                break
            except Exception as error:
                provider_error = error
        if not provider_returned:
            elapsed_milliseconds = _elapsed_milliseconds(self._clock(), started)
            transport = {}
            if isinstance(provider_error, OpenAIResponsesError):
                transport["transport"] = {
                    "category": provider_error.category,
                    "phase": provider_error.phase,
                    "http_status": provider_error.http_status,
                    "headers_ms": provider_error.headers_ms,
                }
            is_timeout = (
                isinstance(provider_error, (TimeoutError, socket.timeout))
                or getattr(provider_error, "category", None) == "timeout"
                or getattr(provider_error, "http_status", None) == 504
            )
            emit_event(
                "provider_request_failed",
                level=logging.WARNING,
                **correlation,
                elapsed_ms=elapsed_milliseconds,
                outcome="timeout" if is_timeout else "unavailable",
                **transport,
            )
            raise HostedCoachingServiceError(
                "providerTimeout" if is_timeout else "providerUnavailable",
                _diagnostics(
                    request=request_summary,
                    provider={**_provider_summary(
                        model=self._configuration.model,
                        reasoning_effort=reasoning_effort,
                        metrics=_metrics(None, elapsed_milliseconds),
                    ), **transport},
                ),
            ) from None
        elapsed_milliseconds = _elapsed_milliseconds(self._clock(), started)
        provider_outcome = (
            "completed"
            if isinstance(provider_response, Mapping)
            and provider_response.get("status") == "completed"
            else "noncompleted"
        )
        metrics = _metrics(
            (
                provider_response.get("usage")
                if isinstance(provider_response, Mapping)
                else None
            ),
            elapsed_milliseconds,
        )
        provider_summary = _provider_summary(
            model=self._configuration.model,
            reasoning_effort=reasoning_effort,
            metrics=metrics,
        )
        emit_event(
            "provider_request_completed",
            **correlation,
            elapsed_ms=elapsed_milliseconds,
            outcome=provider_outcome,
            input_tokens=metrics["inputTokens"],
            cached_input_tokens=metrics["cachedInputTokens"],
            output_tokens=metrics["outputTokens"],
            reasoning_tokens=metrics["reasoningTokens"],
        )

        try:
            continuation_id, output_text = validate_provider_envelope(
                provider_response
            )
            turn = contract.parse_and_validate(output_text)
        except ChessNativeResponseValidationError as error:
            emit_event(
                "provider_response_failed",
                level=logging.WARNING,
                **correlation,
                outcome="invalid_response",
                reasons=list(error.categories),
            )
            invalid_provider = {
                **provider_summary,
                "validation_reasons": list(error.categories),
            }
            raise HostedCoachingServiceError(
                "invalidProviderResponse",
                _diagnostics(request=request_summary, provider=invalid_provider),
            ) from None
        except (KeyError, TypeError, ValueError):
            emit_event(
                "provider_response_failed",
                level=logging.WARNING,
                **correlation,
                outcome="invalid_response",
                reasons=["providerEnvelope"],
            )
            invalid_provider = {
                **provider_summary,
                "validation_reasons": ["providerEnvelope"],
            }
            raise HostedCoachingServiceError(
                "invalidProviderResponse",
                _diagnostics(request=request_summary, provider=invalid_provider),
            ) from None
        emit_event("provider_response_validated", **correlation)
        response = {
            "schemaVersion": "hosted-coaching-turn.v4" if self._configuration.response_contract == "chess-native-v14" else "hosted-coaching-turn.v3",
            "requestID": compilation.request_id,
            "positionRevision": compilation.position_revision,
            "promptVersion": compilation.prompt_version,
            "continuationID": continuation_id,
            "turn": turn,
            "metrics": metrics,
        }
        return HostedCoachingCompletion(
            response=response,
            diagnostics=_diagnostics(
                request=request_summary,
                response=({**turn, "message": VisualResponseContract.plain_text(turn),
                           "message_runs": turn["message"]} if self._configuration.response_contract == "chess-native-v14" else turn),
                provider=provider_summary,
            ),
        )


def _request_summary(
    request: Mapping[str, object],
    *,
    compilation,
    request_kind: str,
) -> dict[str, object]:
    position = request["position"]
    interaction = request["interaction"]
    latest = interaction["latestEvent"]
    tentative = interaction["tentativeMove"]
    staged_move = None
    if tentative is not None:
        staged_move = {
            "move": tentative["canonicalMove"],
            "notation": tentative["san"],
            "legal": tentative["isLegal"],
        }
    latest_interaction = None
    if latest is not None:
        latest_interaction = {
            "sequence": latest["sequence"],
            "kind": latest["kind"],
            "references": list(latest["referencedIDs"]),
        }
    return {
        "kind": request_kind,
        "request_id": compilation.request_id,
        "prompt_version": compilation.prompt_version,
        "position_revision": compilation.position_revision,
        "fen": position["fen"],
        "moves": [move["displayNotation"] for move in request["gameHistory"]],
        "side_to_move": position["sideToMove"],
        "status": position["status"],
        "latest_interaction": latest_interaction,
        "selected_piece": interaction["selectedPieceReference"],
        "selected_square": interaction["selectedSquare"],
        "staged_move": staged_move,
    }


def _provider_summary(
    *,
    model: str,
    reasoning_effort: str,
    metrics: Mapping[str, object],
) -> dict[str, object]:
    return {
        "model": model,
        "reasoning_effort": reasoning_effort,
        "input_tokens": metrics["inputTokens"],
        "cached_input_tokens": metrics["cachedInputTokens"],
        "output_tokens": metrics["outputTokens"],
        "reasoning_tokens": metrics["reasoningTokens"],
        "total_tokens": metrics["totalTokens"],
        "latency_ms": metrics["latencyMilliseconds"],
    }


def _diagnostics(
    *,
    request: dict[str, object] | None,
    response: dict[str, object] | None = None,
    provider: dict[str, object] | None = None,
) -> dict[str, object]:
    return {
        "request": request,
        "response": response,
        "provider": provider,
    }


def _metrics(usage: object, elapsed_milliseconds: float) -> dict[str, object]:
    usage = usage if isinstance(usage, dict) else {}
    return {
        "inputTokens": _bounded_int(usage.get("input_tokens")),
        "cachedInputTokens": _bounded_int(usage.get("cached_input_tokens")),
        "outputTokens": _bounded_int(usage.get("output_tokens")),
        "reasoningTokens": _bounded_int(usage.get("reasoning_tokens")),
        "totalTokens": _bounded_int(usage.get("total_tokens")),
        "latencyMilliseconds": round(
            min(elapsed_milliseconds, _MAXIMUM_LATENCY_MILLISECONDS),
            3,
        ),
    }


def _elapsed_milliseconds(finished: float, started: float) -> float:
    return round(max(0.0, (finished - started) * 1000.0), 3)


def _bounded_int(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return 0
    return min(value, _MAXIMUM_TOKEN_COUNT)


def _parse_envelope(
    value: Mapping[str, object],
    *, visual: bool = False,
) -> tuple[Mapping[str, object], str | None, str, str]:
    if not isinstance(value, Mapping) or set(value.keys()) != _ENVELOPE_FIELDS:
        raise ValueError("Invalid hosted coaching request envelope")
    if value["schemaVersion"] != ("hosted-coaching-request.v4" if visual else "hosted-coaching-request.v3"):
        raise ValueError("Unsupported hosted coaching request schema")
    game_id = _canonical_uuid(value["gameID"])
    episode_id = _canonical_uuid(value["episodeID"])
    neutral_request = value["request"]
    if not isinstance(neutral_request, Mapping):
        raise ValueError("Hosted coaching request must be an object")
    previous_response_id = value["previousResponseID"]
    if previous_response_id is not None:
        previous_response_id = validate_continuation_id(previous_response_id)
    return neutral_request, previous_response_id, game_id, episode_id


def _canonical_uuid(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Invalid correlation ID")
    try:
        canonical = str(uuid.UUID(value))
    except (AttributeError, ValueError):
        raise ValueError("Invalid correlation ID") from None
    if value != canonical:
        raise ValueError("Correlation ID must use canonical lowercase UUID form")
    return canonical
