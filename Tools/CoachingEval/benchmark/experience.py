"""Bounded, repeatable coaching-experience experiments with a frozen grading gate."""

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from Tools.CoachingEval.benchmark.budget import BudgetedClient, BudgetExceeded
from Tools.CoachingEval.benchmark.configuration import load_candidate, load_judge, load_prices
from Tools.CoachingEval.benchmark.corpus import PRIORITY_SCHEMA, load_corpus
from Tools.CoachingEval.benchmark.grader import grade_run
from Tools.CoachingEval.benchmark.experience_metrics import ExperienceMetrics
from Tools.CoachingEval.benchmark.judgment_metrics import JudgmentMetrics
from Tools.CoachingEval.benchmark.judge_contract import canonical_json_bytes, validate_absolute
from Tools.CoachingEval.benchmark.engine_context import EngineContext
from Tools.CoachingEval.benchmark.qualification import JudgeQualification
from Tools.CoachingEval.benchmark.regression import RegressionEvaluation
from Tools.CoachingEval.benchmark.report import write_report
from Tools.CoachingEval.benchmark.runner import run_candidates
from Tools.CoachingEval.benchmark.sensitivity import JudgeSensitivity
from Tools.CoachingEval.openai_responses import OpenAIResponsesClient


class ExperienceEvaluation:
    @classmethod
    def run(cls, *, repository_root, corpus_path, candidate_paths, controls_path,
            output, client, qualification_path, journal, max_cost="10", sensitivity_path=None, engine_evidence_path=None,
            include_priority_transfer=False):
        root, output = Path(repository_root), Path(output)
        if output.exists():
            raise FileExistsError("Refusing to overwrite or replay an experience evaluation")
        config = root / "Tools/CoachingEval/benchmark"
        corpus = load_corpus(corpus_path)
        engine_context = EngineContext(engine_evidence_path, corpus) if engine_evidence_path else None
        candidates = [load_candidate(path, root) for path in candidate_paths]
        if not candidates:
            raise ValueError("At least one candidate is required")
        EngineContext.validate_assignment(candidates, engine_context)
        priority = corpus.manifest_schema == PRIORITY_SCHEMA
        if include_priority_transfer and not priority:
            raise ValueError("Reserved priority transfer games require the priority corpus")
        if priority and Path(controls_path).read_bytes() != (config / "judge-priority-v1.json").read_bytes():
            raise ValueError("Priority runs require the frozen priority sensitivity controls")
        judge = load_judge(config / ("configs/judge-v5.json" if priority else "configs/judge-v4.json"), root)
        prices = load_prices(config / "pricing-v2.json")
        JudgeQualification.load_compatible(qualification_path, judge, datetime.now(timezone.utc))
        bindings = dict(controlsSHA256=hashlib.sha256(Path(controls_path).read_bytes()).hexdigest(),
                        corpusSHA256=corpus.sha256, judgeConfigurationSHA256=judge.sha256,
                        judgePromptSHA256=judge.system_prompt_sha256)
        sensitivity = None
        if sensitivity_path:
            sensitivity = json.loads(Path(sensitivity_path).read_text())
            JudgeSensitivity.verify(sensitivity, controls_path, bindings, corpus)
        meter = BudgetedClient(client, prices, journal, max_cost)
        result = dict(schemaVersion="coaching-experience-evaluation.v1", status="running",
                      createdAt=datetime.now(timezone.utc).isoformat(),
                      executionSource=RegressionEvaluation._execution_source(),
                      sourceGitSHA=corpus.source_git_sha, bindings=bindings,
                      candidates={c.identifier: c.sha256 for c in candidates},
                      pricingSHA256=prices.sha256, qualification=str(qualification_path),
                      repetitions=3, includeHoldout=include_priority_transfer, maxConservativeCostUSD=str(meter.limit),
                      budgetJournal=str(Path(journal).resolve()), startingCostUSD=str(meter.spent))
        output.mkdir(parents=True)
        try:
            RegressionEvaluation._save(output, result, meter)
            if sensitivity is None:
                sensitivity = JudgeSensitivity.run(controls_path, corpus, judge, meter, prices, output / "sensitivity")
                sensitivity_path = output / "sensitivity/result.json"
            result["sensitivity"] = str(sensitivity_path)
            if not sensitivity["passed"]:
                result["status"] = "judgeSensitivityFailed"
                return result
            run_candidates(corpus=corpus, configurations=candidates, mode="regression",
                           include_holdout=include_priority_transfer,
                           destination=output / "candidates", provider_factory=lambda _: meter,
                           price_table=prices, stop_on_provider_failure=True, engine_context=engine_context)
            grade_run(run_root=output / "candidates", corpus=corpus, judge_configuration=judge,
                      client=meter, destination=output / "grades", qualification_path=qualification_path,
                      price_table=prices, checkpoint_path=output / "grading-checkpoint.json")
            aggregate, summary = write_report(output / "candidates", output / "grades", prices, output / "report")
            report = json.loads(aggregate.read_text())
            records = [json.loads(line) for line in (output / "candidates/records.jsonl").read_text().splitlines()]
            grades = [json.loads(line) for line in (output / "grades/absolute-grades.jsonl").read_text().splitlines()]
            result["judgmentMetrics"] = JudgmentMetrics.summarize(records, grades)
            result["experienceMetrics"] = ExperienceMetrics.summarize(records, {
                c.identifier: c.model_configuration.conversation_reuse for c in candidates})
            result.update(report=str(summary), integrityIssues=report["integrityIssues"],
                          status="completed" if not report["integrityIssues"] else "integrityFailure")
            return result
        except BudgetExceeded:
            result["status"] = "budgetStopped"
            raise
        except BaseException as error:
            result.update(status="stopped", failureCategory=type(error).__name__)
            raise
        finally:
            try:
                cls.retain_metrics(output, result, corpus, candidates)
            except (ValueError, KeyError, TypeError, OSError) as error:
                result.pop("judgmentMetrics", None)
                result["metricsIntegrityFailure"] = type(error).__name__
                if result["status"] == "completed":
                    result["status"] = "integrityFailure"
            RegressionEvaluation._save(output, result, meter)

    @staticmethod
    def retain_metrics(output, result, corpus, candidates):
        """Keep incomplete runs visible without treating ungraded cells as successes."""
        output = Path(output)
        records_path = output / "candidates/records.jsonl"
        if not records_path.exists():
            records_path = output / "candidates.progress.jsonl"
        rows = [json.loads(line) for line in records_path.read_text().splitlines()] if records_path.exists() else []
        grades, unknown = [], []
        pending = output / "candidates.inflight.json"
        if pending.exists():
            unknown.append(json.loads(pending.read_text())["cellID"])
        grade_path = output / "grades/absolute-grades.jsonl"
        checkpoint = output / "grading-checkpoint.json"
        if grade_path.exists():
            grades = [json.loads(line) for line in grade_path.read_text().splitlines()]
        elif checkpoint.exists():
            envelope = json.loads(checkpoint.read_text())
            state = envelope["state"]
            if envelope["sha256"] != hashlib.sha256(canonical_json_bytes(state)).hexdigest():
                raise ValueError("Grading checkpoint checksum does not match")
            expected_binding = dict(
                corpusSHA256=corpus.sha256,
                recordsSHA256=hashlib.sha256(records_path.read_bytes()).hexdigest(),
                runManifestSHA256=hashlib.sha256((output / "candidates/run-manifest.json").read_bytes()).hexdigest(),
                judgeConfigurationSHA256=result["bindings"]["judgeConfigurationSHA256"],
                judgePromptSHA256=result["bindings"]["judgePromptSHA256"])
            if any(state.get("bindings", {}).get(k) != v for k, v in expected_binding.items()):
                raise ValueError("Partial grades are not bound to this run")
            for key, cell in state["cells"].items():
                if key.startswith("absolute|") and cell.get("output") is not None:
                    grades.append(dict(cellID=key[len("absolute|"):], disposition="judged",
                                       **validate_absolute(cell["output"])))
        expected = [dict(cellID=f"{c.identifier}|{turn.identifier}|r{rep}",
                         configurationID=c.identifier, caseID=turn.identifier, split=turn.split)
                    for c in candidates for rep in range(1, 4)
                    for turn in corpus.select(include_holdout=result.get("includeHoldout", False))]
        result["judgmentMetrics"] = JudgmentMetrics.summarize(
            rows, grades, expected_cells=expected, unknown_cells=unknown)
        result["experienceMetrics"] = ExperienceMetrics.summarize(rows, {
            c.identifier: c.model_configuration.conversation_reuse for c in candidates})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("corpus", "controls", "output", "qualification", "journal"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--candidate", required=True, action="append", type=Path)
    parser.add_argument("--sensitivity", type=Path)
    parser.add_argument("--engine-evidence", type=Path)
    parser.add_argument("--include-priority-transfer", action="store_true",
                        help="Explicitly unseal the two reserved games after freezing candidates")
    parser.add_argument("--max-cost", default="10")
    args = parser.parse_args(argv)
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        parser.error("OPENAI_API_KEY is not configured")
    root = Path(__file__).resolve().parents[3]
    result = ExperienceEvaluation.run(repository_root=root, corpus_path=args.corpus,
        candidate_paths=args.candidate, controls_path=args.controls, output=args.output,
        qualification_path=args.qualification, journal=args.journal, max_cost=args.max_cost,
        sensitivity_path=args.sensitivity, engine_evidence_path=args.engine_evidence,
        client=OpenAIResponsesClient(api_key=key), include_priority_transfer=args.include_priority_transfer)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
