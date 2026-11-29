"""Preflight a frozen coach on just the two priority holdouts; --live spends from one shared journal."""

import argparse
import fcntl
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from decimal import InvalidOperation
from pathlib import Path

from Tools.CoachingEval.benchmark.budget import BudgetedClient, BudgetExceeded
from Tools.CoachingEval.benchmark.cli import _select_cases
from Tools.CoachingEval.benchmark.configuration import load_candidate, load_judge, load_prices
from Tools.CoachingEval.benchmark.corpus import PRIORITY_SCHEMA, load_corpus
from Tools.CoachingEval.benchmark.engine_context import EngineContext
from Tools.CoachingEval.benchmark.grader import grade_run
from Tools.CoachingEval.benchmark.judge_contract import canonical_json_bytes, preflight_price
from Tools.CoachingEval.benchmark.qualification import JudgeQualification
from Tools.CoachingEval.benchmark.report import write_report
from Tools.CoachingEval.benchmark.runner import preview_prompts, run_candidates
from Tools.CoachingEval.benchmark.sensitivity import JudgeSensitivity
from Tools.CoachingEval.openai_responses import OpenAIResponsesClient


_BENCH = Path(__file__).resolve().parent
_CONTROLS = _BENCH / "judge-priority-v1.json"


def _run(args):
    root = _BENCH.parents[2]
    corpus, reference = load_corpus(args.corpus), load_corpus(args.reference_corpus)
    if any(c.manifest_schema != PRIORITY_SCHEMA for c in (corpus, reference)):
        raise ValueError("Both inputs must be full priority corpora")
    judge = load_judge(_BENCH / "configs/judge-v5.json", root)
    prices = load_prices(_BENCH / "pricing-v2.json")
    preflight_price(judge, prices)
    qualification = JudgeQualification.load_compatible(args.qualification, judge, datetime.now(timezone.utc))
    sensitivity = args.sensitivity.read_bytes()
    bindings = dict(judgeConfigurationSHA256=judge.sha256, judgePromptSHA256=judge.system_prompt_sha256)
    # The paid result certifies the earlier corpus. Never rewrite its binding to the new one.
    JudgeSensitivity.verify(json.loads(sensitivity), _CONTROLS, bindings, reference)
    _, earlier, controls_sha = JudgeSensitivity.preflight(_CONTROLS, reference)
    _, current, _ = JudgeSensitivity.preflight(_CONTROLS, corpus)
    payloads = canonical_json_bytes(earlier)
    if canonical_json_bytes(current) != payloads:
        raise ValueError("Blinded sensitivity payloads differ from the qualified reference corpus")

    candidate = load_candidate(args.candidate[0], root)
    if candidate.model_configuration.maximum_attempts != 1:
        raise ValueError("Priority transfer candidates must allow exactly one attempt per cell")
    engine = EngineContext(args.engine_evidence, corpus) if args.engine_evidence else None
    ids = [turn.identifier for turn in corpus.turns if turn.split == "holdout"]
    selected = _select_cases(corpus, ids, include_holdout=True)
    preview_prompts(selected, candidate, prices, engine_context=engine)
    plan = dict(schemaVersion="coaching-priority-transfer.v1", status="preflight",
                referenceCorpusSHA256=reference.sha256, corpusSHA256=corpus.sha256, holdoutIDs=ids,
                repetitions=3, plannedCandidates=len(ids) * 3, maximumAbsoluteGrades=len(ids) * 3,
                candidateID=candidate.identifier, candidateSHA256=candidate.sha256,
                engineEvidenceSHA256=engine.sha256 if engine else None, pricingSHA256=prices.sha256,
                controlsSHA256=controls_sha, blindedPayloadsSHA256=hashlib.sha256(payloads).hexdigest(),
                sensitivitySHA256=hashlib.sha256(sensitivity).hexdigest(),
                qualificationSHA256=hashlib.sha256(qualification.artifact_bytes).hexdigest(), **bindings)
    if not args.live:
        return plan

    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("--live requires OPENAI_API_KEY")
    if os.path.lexists(args.output):
        raise ValueError("Refusing to overwrite or replay an existing transfer arm")
    if any(parent.is_symlink() for parent in args.output.absolute().parents):
        raise ValueError("The grading checkpoint requires a non-symlink output path")
    if args.journal.resolve().is_relative_to(args.output.resolve()):
        raise ValueError("Place the shared budget journal outside the arm output directory")
    # Two simultaneous arms must not both reserve against a stale ledger balance.
    args.journal.parent.mkdir(parents=True, exist_ok=True)
    with args.journal.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        meter = BudgetedClient(OpenAIResponsesClient(api_key=key), prices, args.journal, args.max_cost)
        args.output.mkdir(parents=True, exist_ok=False)
        plan.update(startingCostUSD=str(meter.spent), maxCostUSD=str(meter.limit))
        (args.output / "transfer-plan.json").write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n")
        candidates = args.output / "candidates"
        try:
            manifest = run_candidates(corpus=selected, configurations=[candidate], mode="regression",
                destination=candidates, provider_factory=lambda _: meter, include_holdout=True,
                diagnostic_subset=True, stop_on_provider_failure=True, price_table=prices, engine_context=engine)
            grades = grade_run(run_root=candidates, corpus=corpus, judge_configuration=judge, client=meter,
                destination=args.output / "grades", qualification_path=qualification.path, price_table=prices,
                checkpoint_path=args.output / "grading-checkpoint.json")
            aggregate, _ = write_report(candidates, grades, prices, args.output / "report")
        finally:
            print(f"Conservative cumulative cost/reservations: ${meter.spent}; unknown calls: {meter.unknown_calls}",
                  file=sys.stderr, flush=True)
    issues = json.loads(aggregate.read_bytes())["integrityIssues"]
    return dict(plan, status="integrityFailure" if issues else "completed", integrityIssues=issues,
                summary=manifest["summary"], conservativeCostOrReservationUSD=str(meter.spent),
                unknownAccountingCalls=meter.unknown_calls, report=str(aggregate))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("corpus", "reference-corpus", "qualification", "sensitivity"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True, action="append")
    parser.add_argument("--engine-evidence", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--max-cost", help="Cumulative USD cap including prior charges and reservations")
    args = parser.parse_args(argv)
    if len(args.candidate) != 1:
        parser.error("Supply exactly one --candidate per transfer arm")
    if args.live and not (args.output and args.journal and args.max_cost):
        parser.error("--live requires --output, --journal and --max-cost")
    try:
        result = _run(args)
    except (BudgetExceeded, OSError, ValueError, InvalidOperation) as error:
        print(f"Priority transfer stopped: {error}", file=sys.stderr)
        return 1
    except RuntimeError:
        print("Transfer stopped; inspect retained progress before any further spending.", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return int(result["status"] == "integrityFailure")


if __name__ == "__main__":
    raise SystemExit(main())
