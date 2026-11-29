"""Execute immutable coaching benchmark candidate matrices."""

import hashlib
import json
import math
import os
import re
import time
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Any, Mapping, Sequence

from CoachingServer.chess_native_compiler import PROMPT_GENERATORS, parse_neutral_request
from CoachingServer.provider_envelope import validate_provider_envelope
from Tools.CoachingEval.benchmark.configuration import (
    PROVIDERS,
    RESPONSE_CONTRACTS,
    load_candidate,
    validate_candidate_usage,
)
from Tools.CoachingEval.benchmark.corpus import PRIORITY_SCHEMA, load_corpus
from Tools.CoachingEval.benchmark.budget import BudgetExceeded
from Tools.CoachingEval.benchmark.engine_context import EngineContext
from Tools.CoachingEval.chess_native_response import (
    ChessNativeResponseContract,
    ChessNativeResponseValidationError,
)
from Tools.CoachingEval.openai_responses import OpenAIResponsesError
from Tools.CoachingEval.visual_response import VisualResponseContract


_TRACE_MARKER = re.compile(r"<\s*/?\s*think\b|reasoning_content", re.IGNORECASE)
_MAXIMUM_METRIC = 1_000_000_000


def run_candidates(
    *,
    corpus,
    configurations: Sequence,
    mode: str,
    destination: Path,
    provider_factory,
    include_holdout: bool = False,
    price_table=None,
    diagnostic_subset: bool = False,
    stop_on_provider_failure: bool = False,
    resume: bool = False,
    engine_context=None,
):
    """Run one fully preflighted quick or comparison matrix and publish atomically."""
    destination = Path(destination)
    if os.path.lexists(destination):
        raise ValueError(f"Refusing to overwrite benchmark run: {destination}")
    progress_path = destination.with_name(destination.name + ".progress.jsonl") if mode == "regression" else None
    if progress_path is not None and os.path.lexists(progress_path) and not resume:
        raise ValueError("Existing regression progress must not be silently replayed")
    if resume and (progress_path is None or not progress_path.is_file()):
        raise ValueError("Resume requires saved regression progress")
    configurations = tuple(configurations)
    if not configurations:
        raise ValueError("At least one candidate configuration is required")
    identifiers = [configuration.identifier for configuration in configurations]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("Candidate configuration IDs must be unique")
    if mode not in ("quick", "comparison", "regression"):
        raise ValueError("Benchmark mode must be quick, comparison, or regression")
    if stop_on_provider_failure and mode != "regression":
        raise ValueError("Stopping on provider failure requires durable regression progress")
    if corpus.is_regression and (mode != "regression" or (include_holdout and corpus.manifest_schema != PRIORITY_SCHEMA)):
        raise ValueError("Regression corpus requires its supported regression mode and split")
    if mode == "comparison" and sum(
        configuration.baseline for configuration in configurations
    ) != 1:
        raise ValueError("Comparison mode requires exactly one baseline configuration")
    _verify_corpus_binding(corpus, diagnostic_subset=diagnostic_subset)
    repetitions = 1 if mode == "quick" else 3
    turns = corpus.select(include_holdout=include_holdout)
    _validate_selected_groups(turns)
    _validate_matrix(turns, include_holdout, diagnostic_subset or corpus.is_regression)

    if engine_context is not None and engine_context.corpus_sha256 != corpus.sha256:
        raise ValueError("Engine evidence corpus binding changed")
    preflight = _preflight(configurations, turns, repetitions, price_table, engine_context=engine_context)
    saved = []
    pending_path = destination.with_name(destination.name + ".inflight.json")
    binding_path = destination.with_name(destination.name + ".binding.json")
    binding = _progress_binding(corpus, configurations, preflight, price_table)
    if resume:
        if not binding_path.is_file() or json.loads(binding_path.read_text()) != binding:
            raise ValueError("Resume binding differs from the saved matrix")
        saved = [json.loads(line) for line in progress_path.read_text().splitlines()]
        if len(saved) > len(preflight):
            raise ValueError("Resume binding has extra records")
        for row, cell in zip(saved, preflight):
            base = _base_record(cell)
            for key in ("cellID", "requestSHA256", "systemPromptSHA256", "userPromptSHA256", "userPrompt"):
                if row.get(key) != base[key]:
                    raise ValueError("Resume record binding differs from current inputs")
        if pending_path.exists():
            pending = json.loads(pending_path.read_text())
            if not any(row["cellID"] == pending["cellID"] for row in saved):
                raise ValueError("An interrupted call has unknown outcome; do not automatically replay it")
            pending_path.unlink()
    if progress_path is not None:
        progress_path.parent.mkdir(parents=True, exist_ok=True)
        if not resume:
            binding_path.write_bytes(_pretty_json_bytes(binding))
            with progress_path.open("x", encoding="utf-8"):
                pass
    clients = {
        configuration.identifier: provider_factory(configuration)
        for configuration in configurations
    }
    records = []
    transcripts = {}
    prior_by_sequence = {}
    for index, cell in enumerate(preflight):
        configuration = cell["configuration"]
        model_configuration = configuration.model_configuration
        turn = cell["turn"]
        sequence_key = (
            configuration.identifier,
            cell["repetition"],
            turn.group_id,
        )
        prior = prior_by_sequence.get(sequence_key)
        if index < len(saved):
            record = saved[index]
            records.append(record)
            prior_by_sequence[sequence_key] = {
                "valid": record["mechanicalValidation"]["valid"],
                "responseID": record.get("continuationResponseID"),
            }
            if record["mechanicalValidation"]["valid"]:
                transcripts[_transcript_name(record)] = _transcript(record)
            continue
        if turn.step_index > 1 and prior is not None and not prior["valid"]:
            record = _base_record(cell)
            record["generationStatus"] = "blockedByPriorTurn"
            record["mechanicalValidation"] = {
                "valid": False,
                "categories": ["blockedByPriorTurn"],
            }
            records.append(record)
            _append_progress(progress_path, record)
            prior_by_sequence[sequence_key] = {"valid": False, "responseID": None}
            continue

        previous_response_id = None
        if (
            turn.step_index > 1
            and model_configuration.conversation_reuse
            and prior is not None
        ):
            previous_response_id = prior["responseID"]
            if previous_response_id is None:
                raise ValueError("Saved sequence lacks a continuation; do not replay earlier calls")
        if progress_path is not None:
            _append_progress(pending_path, {"cellID": _base_record(cell)["cellID"]})
        try:
            record, response_id = _execute_cell(
                cell, clients[configuration.identifier], previous_response_id=previous_response_id,
                price_table=price_table,
            )
        except BudgetExceeded:
            if progress_path is not None:
                pending_path.unlink()
            raise
        record["continuationResponseID"] = response_id
        records.append(record)
        _append_progress(progress_path, record)
        if progress_path is not None:
            pending_path.unlink()
        if stop_on_provider_failure and record["generationStatus"] not in ("completed", "invalid"):
            raise RuntimeError("Provider failed; failed case and timing retained in progress journal")
        if _is_sequence(turns, turn.group_id):
            prior_by_sequence[sequence_key] = {
                "valid": record["mechanicalValidation"]["valid"],
                "responseID": response_id,
            }
        if record["mechanicalValidation"]["valid"]:
            transcripts[_transcript_name(record)] = _transcript(record)

    manifest = _manifest(
        corpus,
        configurations,
        mode,
        include_holdout,
        records,
        diagnostic_subset,
    )
    if engine_context is not None:
        manifest["engineEvidenceSHA256"] = engine_context.sha256
        manifest["engineMetadata"] = engine_context.metadata
    _publish(destination, manifest, records, transcripts)
    return manifest


def _progress_binding(corpus, configurations, cells, prices):
    return dict(schemaVersion="coaching-candidate-progress.v1", corpusSHA256=corpus.sha256,
                configurations=[c.sha256 for c in configurations], pricingSHA256=prices.sha256,
                cells=[dict(cellID=_base_record(c)["cellID"], requestSHA256=_base_record(c)["requestSHA256"],
                            userPromptSHA256=_base_record(c)["userPromptSHA256"],
                            schemaSHA256=_sha256(_canonical_json_bytes(c["schema"])),
                            reasoningEffort=c["reasoningEffort"],
                            **({"engineEvidenceSHA256": c["engineContext"].sha256} if c.get("engineContext") else {})) for c in cells])


def preview_prompts(corpus, configuration, price_table, *, engine_context=None):
    """Use exactly the candidate runner's initial/follow-up compilation."""
    cells = _preflight([configuration], corpus.turns, 1, price_table, engine_context=engine_context)
    return [dict(caseID=cell["turn"].identifier,
                 kind="followUp" if cell["turn"].step_index > 1 else "initial",
                 system=configuration.model_configuration.system_prompt,
                 user=cell["compilation"].markdown) for cell in cells]


def _preflight(configurations, turns, repetitions, price_table, *, engine_context=None):
    EngineContext.validate_assignment(configurations, engine_context)
    _validate_configurations(configurations, price_table)
    cells = []
    sequence_ids = _sequence_ids(turns)
    for configuration in configurations:
        model_configuration = configuration.model_configuration
        compilers = PROMPT_GENERATORS[model_configuration.user_prompt_generator]
        for repetition in range(1, repetitions + 1):
            for turn in turns:
                use_follow_up = (
                    turn.group_id in sequence_ids
                    and turn.step_index > 1
                )
                compiler = compilers[1] if use_follow_up else compilers[0]
                compilation = compiler(
                    turn.request,
                    model_configuration.prompt_version,
                )
                normalized_request = parse_neutral_request(turn.request)
                if model_configuration.response_contract == "chess-native-v14":
                    contract = VisualResponseContract.from_request(
                        normalized_request, delivery_policy=model_configuration.delivery_policy
                    )
                else:
                    contract = ChessNativeResponseContract.from_markdown(compilation.markdown)
                schema = contract.json_schema()
                if engine_context is not None:
                    compilation = engine_context.augment(turn, compilation, policy=configuration.engine_evidence)
                json.dumps(schema, sort_keys=True)
                cells.append(
                    {
                        "configuration": configuration,
                        "turn": turn,
                        "repetition": repetition,
                        "compilation": compilation,
                        "engineContext": engine_context,
                        "contract": contract,
                        "schema": schema,
                        "reasoningEffort": model_configuration.reasoning_effort(
                            normalized_request,
                            use_follow_up,
                        ),
                    }
                )
    return cells


def _validate_configurations(configurations, price_table):
    if price_table is None:
        raise ValueError("Candidate execution requires a pinned price table")
    pricing_versions = {configuration.pricing_version for configuration in configurations}
    if len(pricing_versions) != 1 or pricing_versions != {price_table.version}:
        raise ValueError("Candidate configurations must use the selected pricing version")

    zero_usage = {
        "inputTokens": 0,
        "cachedInputTokens": 0,
        "outputTokens": 0,
        "reasoningTokens": 0,
        "totalTokens": 0,
    }
    priced_models = set()
    for configuration in configurations:
        try:
            canonical = load_candidate(
                configuration.path,
                configuration.repository_root,
            )
        except (AttributeError, OSError, ValueError) as error:
            raise ValueError("Cannot reload pinned candidate configuration") from error
        if canonical != configuration:
            raise ValueError("Candidate configuration changed after loading")
        model_configuration = configuration.model_configuration
        if model_configuration.provider not in PROVIDERS:
            raise ValueError("Candidate provider is unsupported")
        if model_configuration.user_prompt_generator not in PROMPT_GENERATORS:
            raise ValueError("Candidate prompt generator is unsupported")
        if model_configuration.response_contract not in RESPONSE_CONTRACTS:
            raise ValueError("Candidate response contract is unsupported")
        if model_configuration.conversation_reuse and not model_configuration.store:
            raise ValueError("Conversation reuse requires response storage")
        try:
            configuration_bytes = model_configuration.path.read_bytes()
            prompt_bytes = model_configuration.system_prompt_path.read_bytes()
        except OSError as error:
            raise ValueError("Cannot reload pinned candidate configuration") from error
        if _sha256(configuration_bytes) != model_configuration.sha256:
            raise ValueError("Candidate model configuration changed after loading")
        if configuration.model_configuration_sha256 != model_configuration.sha256:
            raise ValueError("Candidate model configuration pin does not match")
        if _sha256(prompt_bytes) != model_configuration.system_prompt_sha256:
            raise ValueError("Candidate system prompt changed after loading")
        try:
            prompt_text = prompt_bytes.decode("utf-8")
        except UnicodeError as error:
            raise ValueError("Candidate system prompt is not UTF-8") from error
        if prompt_text != model_configuration.system_prompt:
            raise ValueError("Candidate system prompt content changed after loading")
        if model_configuration.model not in priced_models:
            price_table.estimate(model_configuration.model, zero_usage)
            priced_models.add(model_configuration.model)


def _validate_matrix(turns, include_holdout, diagnostic_subset):
    identifiers = [turn.identifier for turn in turns]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("Selected benchmark case IDs must be unique")
    if diagnostic_subset:
        return
    development_count = sum(turn.split == "development" for turn in turns)
    holdout_count = sum(turn.split == "holdout" for turn in turns)
    expected = (56, 14) if include_holdout else (56, 0)
    if (development_count, holdout_count) != expected or len(turns) != sum(expected):
        raise ValueError("Candidate matrix does not contain the complete requested corpus")


def _execute_cell(cell, client, *, previous_response_id, price_table):
    configuration = cell["configuration"]
    model_configuration = configuration.model_configuration
    record = _base_record(cell)
    record["candidateAccountingComplete"] = False
    record["candidateCostUSD"] = None
    response = None
    provider_returned = False
    final_category = "providerError"
    final_http_status = None
    started = time.monotonic()
    for attempt in range(1, model_configuration.maximum_attempts + 1):
        record["attemptCount"] = attempt
        try:
            response = client.complete(
                system_prompt=model_configuration.system_prompt,
                user_prompt=cell["compilation"].markdown,
                schema=cell["schema"],
                model=model_configuration.model,
                reasoning_effort=cell["reasoningEffort"],
                maximum_output_tokens=model_configuration.maximum_output_tokens,
                timeout=model_configuration.timeout_seconds,
                previous_response_id=previous_response_id,
                store=model_configuration.store,
            )
            provider_returned = True
            break
        except BudgetExceeded:
            raise
        except OpenAIResponsesError as error:
            final_category = error.category
            final_http_status = _bounded_http_status(error.http_status)
        except Exception:
            final_category = "providerError"
            final_http_status = None
    record["latencyMilliseconds"] = _bounded_float((time.monotonic() - started) * 1000)
    if not provider_returned:
        record["generationStatus"] = final_category
        record["providerHTTPStatus"] = final_http_status
        record["mechanicalValidation"] = {
            "valid": False,
            "categories": [final_category],
        }
        return record, None

    if isinstance(response, Mapping):
        provider_model = _bounded_identifier(response.get("model"))
        usage, accounting_complete = _usage(response.get("usage"))
        record["providerModel"] = provider_model
        record["usage"] = usage
        # Every earlier attempt raised without verifiable usage. A successful
        # retry preserves its known tokens but cannot make the total cost known.
        accounting_complete = accounting_complete and record["attemptCount"] == 1
        record["candidateAccountingComplete"] = accounting_complete
        if accounting_complete and price_table is not None:
            try:
                record["candidateCostUSD"] = str(
                    price_table.estimate(model_configuration.model, usage)
                )
            except ValueError:
                record["candidateAccountingComplete"] = False
                record["candidateCostUSD"] = None
    try:
        response_id, output = validate_provider_envelope(response)
    except ValueError:
        record["generationStatus"] = "invalid"
        record["mechanicalValidation"] = {
            "valid": False,
            "categories": ["invalidResponse"],
        }
        return record, None
    if not isinstance(output, str) or not output or _TRACE_MARKER.search(output):
        record["generationStatus"] = "invalid"
        record["mechanicalValidation"] = {
            "valid": False,
            "categories": ["invalidResponse"],
        }
        return record, response_id or None
    try:
        parsed = cell["contract"].parse_and_validate(output)
    except ChessNativeResponseValidationError as error:
        categories = list(error.categories)
        record["generationStatus"] = "invalid"
        record["mechanicalValidation"] = {"valid": False, "categories": categories}
        return record, response_id or None
    except ValueError:
        record["generationStatus"] = "invalid"
        record["mechanicalValidation"] = {
            "valid": False,
            "categories": ["validation"],
        }
        return record, response_id or None

    record["generationStatus"] = "completed"
    record["sanitizedOutput"] = output
    record["parsedTurn"] = parsed
    record["mechanicalValidation"] = {"valid": True, "categories": []}
    return record, response_id or None


def _base_record(cell):
    configuration = cell["configuration"]
    model_configuration = configuration.model_configuration
    turn = cell["turn"]
    repetition = cell["repetition"]
    user_prompt = cell["compilation"].markdown
    return {
        "schemaVersion": "coaching-quality-candidate-record.v1",
        "cellID": f"{configuration.identifier}|{turn.identifier}|r{repetition}",
        "configurationID": configuration.identifier,
        "caseID": turn.identifier,
        "groupID": turn.group_id,
        "stepIndex": turn.step_index,
        "split": turn.split,
        "category": turn.category,
        "repetition": repetition,
        "requestSHA256": _sha256(_canonical_json_bytes(turn.request)),
        "systemPromptSHA256": model_configuration.system_prompt_sha256,
        "userPrompt": user_prompt,
        "userPromptSHA256": _sha256(user_prompt.encode("utf-8")),
        **({"engineEvidenceSHA256": cell["engineContext"].sha256,
            "engineAnalysisMilliseconds": cell["engineContext"].analysis_milliseconds(turn.identifier)}
           if cell.get("engineContext") else {}),
        "providerModel": "",
        "providerHTTPStatus": None,
        "sanitizedOutput": "",
        "parsedTurn": None,
        "mechanicalValidation": {"valid": False, "categories": ["notRun"]},
        "generationStatus": "notRun",
        "usage": {
            "inputTokens": 0,
            "cachedInputTokens": 0,
            "outputTokens": 0,
            "reasoningTokens": 0,
            "totalTokens": 0,
        },
        "latencyMilliseconds": 0.0,
        "timeToFirstTokenMilliseconds": None,
        "attemptCount": 0,
        "candidateAccountingComplete": True,
        "candidateCostUSD": "0",
    }


def _bounded_http_status(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if 100 <= value <= 599 else None


def _manifest(
    corpus,
    configurations,
    mode,
    include_holdout,
    records,
    diagnostic_subset,
):
    resolved = []
    for configuration in configurations:
        model_configuration = configuration.model_configuration
        resolved.append(
            {
                "id": configuration.identifier,
                "configurationSHA256": configuration.sha256,
                "baseline": configuration.baseline,
                "modelConfigurationPath": configuration.raw[
                    "modelConfigurationPath"
                ],
                "modelConfigurationSHA256": configuration.model_configuration_sha256,
                "provider": model_configuration.provider,
                "model": model_configuration.model,
                "initialReasoningEffort": model_configuration.initial_reasoning_effort,
                "tacticalFollowUpReasoningEffort": (
                    model_configuration.tactical_follow_up_reasoning_effort
                ),
                "simpleFollowUpReasoningEffort": (
                    model_configuration.simple_follow_up_reasoning_effort
                ),
                "conversationReuse": model_configuration.conversation_reuse,
                "store": model_configuration.store,
                "maximumOutputTokens": model_configuration.maximum_output_tokens,
                "timeoutSeconds": model_configuration.timeout_seconds,
                "maximumAttempts": model_configuration.maximum_attempts,
                "systemPromptSHA256": model_configuration.system_prompt_sha256,
                "systemPrompt": model_configuration.system_prompt,
                "promptVersion": model_configuration.prompt_version,
                "userPromptGenerator": model_configuration.user_prompt_generator,
                "responseContract": model_configuration.response_contract,
                "deliveryPolicy": model_configuration.delivery_policy,
                "engineEvidence": configuration.engine_evidence,
                "pricingVersion": configuration.pricing_version,
            }
        )
    if diagnostic_subset:
        evidence_classification = "diagnosticSubset"
    elif mode == "regression":
        evidence_classification = "priorityTransferCheck" if include_holdout and corpus.manifest_schema == PRIORITY_SCHEMA else "regressionDevelopment"
    elif mode == "comparison" and include_holdout:
        evidence_classification = "holdoutComparison"
    elif mode == "comparison":
        evidence_classification = "developmentComparison"
    else:
        evidence_classification = "quickDevelopment"
    return {
        "schemaVersion": "coaching-quality-candidate-run.v1",
        "mode": mode,
        **({"regressionSuite": corpus.is_regression} if mode == "regression" else {}),
        **({"corpusManifestSchema": corpus.manifest_schema}
           if corpus.is_regression and corpus.manifest_path else {}),
        "diagnosticSubset": diagnostic_subset,
        "includeHoldout": include_holdout,
        "evidence": {
            "classification": evidence_classification,
            "trialEligible": (
                mode == "comparison" and not diagnostic_subset
            ),
            "promotionEvidenceEligible": (
                mode == "comparison"
                and include_holdout
                and not diagnostic_subset
            ),
        },
        "corpusSHA256": corpus.sha256,
        "sourceGitSHA": corpus.source_git_sha,
        "configurations": resolved,
        "recordIDs": [record["cellID"] for record in records],
        "recordsSHA256": _sha256(_jsonl_bytes(records)),
        "summary": {
            "recordCount": len(records),
            "validCount": sum(record["mechanicalValidation"]["valid"] for record in records),
            "failedCount": sum(not record["mechanicalValidation"]["valid"] for record in records),
        },
    }


def _append_progress(path, record):
    if path is not None:
        with path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, sort_keys=True) + "\n")
            file.flush()
            os.fsync(file.fileno())


def _publish(destination, manifest, records, transcripts):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.parent / f".{destination.name}.tmp-{uuid.uuid4()}"
    temporary.mkdir()
    try:
        records_bytes = _jsonl_bytes(records)
        (temporary / "records.jsonl").write_bytes(records_bytes)
        transcript_root = temporary / "transcripts"
        transcript_root.mkdir()
        for name, content in transcripts.items():
            (transcript_root / name).write_text(content, encoding="utf-8")
        (temporary / "run-manifest.json").write_bytes(_pretty_json_bytes(manifest))
        temporary.rename(destination)
    except Exception:
        _remove_tree(temporary)
        raise


def _validate_selected_groups(turns):
    groups = {}
    for turn in turns:
        groups.setdefault(turn.group_id, []).append(turn)
    for group in groups.values():
        if len(group) not in (1, 3):
            raise ValueError("Selected benchmark contains a partial sequence")
        if len(group) == 3 and [turn.step_index for turn in group] != [1, 2, 3]:
            raise ValueError("Selected benchmark sequence is out of order")


def _verify_corpus_binding(corpus, *, diagnostic_subset=False):
    root = Path(corpus.root).resolve()
    cases_path = (root / "cases.jsonl").resolve()
    manifest_path = (root / "benchmark-manifest.json").resolve()
    if (
        getattr(corpus, "cases_path", None) != cases_path
        or getattr(corpus, "manifest_path", None) != manifest_path
        or not cases_path.is_file()
        or not manifest_path.is_file()
    ):
        raise ValueError("Pinned benchmark corpus artifacts are missing or repointed")
    try:
        canonical = load_corpus(root)
    except (OSError, ValueError) as error:
        raise ValueError("Cannot reload pinned benchmark corpus") from error
    if diagnostic_subset:
        selected_ids = {turn.identifier for turn in corpus.turns}
        canonical = replace(
            canonical,
            turns=tuple(turn for turn in canonical.turns if turn.identifier in selected_ids),
            raw_cases=tuple(raw for raw in canonical.raw_cases if raw["id"] in selected_ids),
        )
    if canonical != corpus:
        raise ValueError("Loaded benchmark corpus changed after loading")
    if corpus.raw_cases:
        raw_ids = [value.get("id") if isinstance(value, Mapping) else None for value in corpus.raw_cases]
        turn_ids = [turn.identifier for turn in corpus.turns]
        if raw_ids != turn_ids:
            raise ValueError("Loaded benchmark corpus order changed after validation")
        for raw, turn in zip(corpus.raw_cases, corpus.turns):
            if not _turn_matches_raw_case(turn, raw):
                raise ValueError("Loaded benchmark corpus changed after loading")
    if cases_path.exists():
        if _sha256(cases_path.read_bytes()) != corpus.sha256:
            raise ValueError("Benchmark corpus bytes changed after validation")


def _sequence_ids(turns):
    counts = {}
    for turn in turns:
        counts[turn.group_id] = counts.get(turn.group_id, 0) + 1
    return frozenset(group_id for group_id, count in counts.items() if count == 3)


def _is_sequence(turns, group_id):
    return sum(turn.group_id == group_id for turn in turns) == 3


def _turn_matches_raw_case(turn, raw):
    if not isinstance(raw, Mapping):
        return False
    brief = turn.grader_brief
    expected = {
        "schemaVersion": "coaching-quality-benchmark-case.v1",
        "id": turn.identifier,
        "groupID": turn.group_id,
        "stepIndex": turn.step_index,
        "split": turn.split,
        "category": turn.category,
        "request": turn.request,
        "graderBrief": {
            "verifiedFacts": list(brief.verified_facts),
            "coachingPurpose": brief.coaching_purpose,
            "acceptableAlternatives": list(brief.acceptable_alternatives),
            "successCriteria": list(brief.success_criteria),
            "severeFailureCriteria": list(brief.severe_failure_criteria),
        },
    }
    if turn.source_trace_id is not None or "sourceTraceID" in raw:
        expected["sourceTraceID"] = turn.source_trace_id
    return dict(raw) == expected


def _usage(value):
    complete = isinstance(value, Mapping)
    value = value if complete else {}
    raw_values = (
        value.get("input_tokens"),
        value.get("cached_input_tokens"),
        value.get("output_tokens"),
        value.get("reasoning_tokens"),
        value.get("total_tokens"),
    )
    complete = complete and all(_valid_metric(value) for value in raw_values)
    usage = {
        "inputTokens": _bounded_int(value.get("input_tokens")),
        "cachedInputTokens": _bounded_int(value.get("cached_input_tokens")),
        "outputTokens": _bounded_int(value.get("output_tokens")),
        "reasoningTokens": _bounded_int(value.get("reasoning_tokens")),
        "totalTokens": _bounded_int(value.get("total_tokens")),
    }
    if usage["cachedInputTokens"] > usage["inputTokens"]:
        complete = False
    try:
        validate_candidate_usage(usage)
    except ValueError:
        complete = False
    return usage, complete


def _valid_metric(value):
    return (
        not isinstance(value, bool)
        and isinstance(value, int)
        and 0 <= value <= _MAXIMUM_METRIC
    )


def _bounded_int(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return 0
    return min(value, _MAXIMUM_METRIC)


def _bounded_float(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    value = float(value)
    if not math.isfinite(value) or value < 0:
        return 0.0
    return min(value, 86_400_000.0)


def _bounded_identifier(value):
    if not isinstance(value, str) or not value:
        return ""
    return value[:256]


def _transcript_name(record):
    return f"{record['configurationID']}--{record['caseID']}--r{record['repetition']}.md"


def _transcript(record):
    return (
        f"# {record['cellID']}\n\n"
        "## User prompt\n\n"
        f"{record['userPrompt']}\n\n"
        "## Validated response\n\n"
        f"```json\n{json.dumps(record['parsedTurn'], ensure_ascii=False)}\n```\n"
    )


def _canonical_json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _pretty_json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def _jsonl_bytes(values):
    return b"".join(_canonical_json_bytes(value) + b"\n" for value in values)


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _remove_tree(path):
    if not path.exists():
        return
    for child in path.iterdir():
        if child.is_dir():
            _remove_tree(child)
        else:
            child.unlink()
    path.rmdir()
