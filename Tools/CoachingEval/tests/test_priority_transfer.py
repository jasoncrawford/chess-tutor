import hashlib
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from Tools.CoachingEval.benchmark import priority_transfer
from Tools.CoachingEval.benchmark.configuration import load_judge, load_prices
from Tools.CoachingEval.benchmark.corpus import load_corpus
from Tools.CoachingEval.benchmark.qualification import JudgeQualification
from Tools.CoachingEval.benchmark.reference_set import JudgeReferenceSet
from Tools.CoachingEval.benchmark.sensitivity import JudgeSensitivity
from Tools.CoachingEval.tests import test_benchmark_qualification as qualification
from Tools.CoachingEval.tests import test_judge_sensitivity as sensitivity


ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "Tools/CoachingEval/benchmark"


class PriorityTransferTests(unittest.TestCase):
    def setUp(self):
        fixture = sensitivity.JudgeSensitivityTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root = fixture.root.resolve()
        self.reference = self.root / "reference"
        self.corpus = self.root / "transfer"
        self.output = self.root / "arm"
        self.ledger = self.root / "budget.jsonl"
        self.approval = self.root / "sensitivity" / "result.json"
        self.controls = fixture.path
        # Same retained judge input, different holdout IDs and grader-only facts.
        self.cases = list(fixture.fixture.corpus.raw_cases[:7] + fixture.fixture.corpus.raw_cases[32:34])
        self.write_corpus(self.reference)
        self.cases[-2:] = [dict(row, id=new_id, groupID=new_id,
            graderBrief=dict(row["graderBrief"], coachingPurpose="Private transfer brief."))
            for row, new_id in zip(self.cases[-2:], ("unseen-A", "unseen-B"))]
        self.write_corpus(self.corpus)

        judge = load_judge(BENCH / "configs/judge-v5.json", ROOT)
        prices = load_prices(BENCH / "pricing-v2.json")
        ref = qualification.JudgeQualificationTests()
        ref.reference = JudgeReferenceSet.load(judge.reference_set_path, judge.reference_set_sha256)
        self.qualified = JudgeQualification.ensure(judge, qualification.QueueJudge(ref.passing_outputs()),
            prices, self.root / "qualifications", datetime.now(timezone.utc))
        JudgeSensitivity.run(self.controls, load_corpus(self.reference), judge, fixture.client(2)[0],
                             prices, self.approval.parent)
        self.args = ["--corpus", self.corpus, "--reference-corpus", self.reference,
                     "--sensitivity", self.approval, "--qualification", self.qualified, "--candidate",
                     BENCH / "configs/astra-visual-v5-low.json"]
        self.live = ["--live", "--output", self.output, "--journal", self.ledger, "--max-cost", "5"]
        patch = mock.patch.object(priority_transfer, "_CONTROLS", self.controls)
        patch.start()
        self.addCleanup(patch.stop)

    def write_corpus(self, path):
        path.mkdir(exist_ok=True)
        data = "".join(json.dumps(row) + "\n" for row in self.cases).encode()
        (path / "cases.jsonl").write_bytes(data)
        (path / "benchmark-manifest.json").write_text(json.dumps(dict(
            schemaVersion="coaching-quality-priority-manifest.v1", sourceGitSHA="fixture",
            independentGroupCount=9, sequenceGroupCount=0, turnCount=9, developmentTurnCount=7,
            holdoutTurnCount=2, turnIDs=[r["id"] for r in self.cases],
            casesSHA256=hashlib.sha256(data).hexdigest())))

    def invoke(self, args):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            status = priority_transfer.main([str(arg) for arg in args])
        return status, output.getvalue()

    def test_offline_preflight_keeps_original_evidence_and_projects_only_new_holdouts(self):
        original = self.approval.read_bytes()
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(
                priority_transfer, "OpenAIResponsesClient", side_effect=AssertionError("opened provider")):
            status, output = self.invoke(self.args + ["--output", self.output])
        self.assertEqual(0, status, output)
        plan = json.loads(output)
        self.assertEqual(["unseen-A", "unseen-B"], plan["holdoutIDs"])
        self.assertEqual(6, plan["plannedCandidates"])
        self.assertNotEqual(plan["corpusSHA256"], plan["referenceCorpusSHA256"])
        self.assertEqual(original, self.approval.read_bytes())
        self.assertFalse(self.output.exists())

    def test_control_payload_or_reference_binding_change_stops_live_before_spending(self):
        original = self.approval.read_bytes()
        with mock.patch.object(priority_transfer, "OpenAIResponsesClient", side_effect=AssertionError("opened provider")):
            self.cases[0]["graderBrief"]["coachingPurpose"] = "A different private judgment."
            self.write_corpus(self.corpus)
            status, message = self.invoke(self.args + self.live)
            self.assertNotEqual(0, status)
            self.assertIn("payload", message.lower())
            # The saved artifact cannot be used with a different claimed reference corpus either.
            status, message = self.invoke(self.args + ["--reference-corpus", self.corpus] + self.live)
            self.assertNotEqual(0, status)
            self.assertIn("sensitivity", message.lower())
        self.assertEqual(original, self.approval.read_bytes())
        self.assertFalse(self.output.exists())
        self.assertFalse(self.ledger.exists())

    def test_incomplete_sensitivity_and_absent_qualification_and_engine_assignment_fail_closed(self):
        original = self.approval.read_bytes()
        with mock.patch.object(priority_transfer, "OpenAIResponsesClient", side_effect=AssertionError("opened provider")):
            data = json.loads(original)
            data["rows"].pop()
            self.approval.write_text(json.dumps(data))
            self.assertNotEqual(0, self.invoke(self.args + self.live)[0])
            self.approval.write_bytes(original)
            for args in (self.args + ["--qualification", self.root / "missing"],
                         self.args[:-1] + [BENCH / "configs/astra-judgment-consequences-v2-low.json"]):
                with self.subTest(args=args):
                    self.assertNotEqual(0, self.invoke(args + self.live)[0])
        self.assertFalse(self.ledger.exists())
        self.assertFalse(self.output.exists())

    def test_budgeted_run_preserves_invalid_cell_and_uses_private_briefs_only_for_grading(self):
        class CoachAndJudge:
            calls = []
            def complete(inner, **args):
                inner.calls.append(args)
                if "scores" in args["schema"]["properties"]:
                    answer = json.loads(self.approval.read_text())["rows"][0]["grade"]
                else:
                    answer = ({} if len(inner.calls) == 1 else dict(
                        message=[dict(type="text", text="Can you find a safe square?")],
                        actions=[], visuals=[], expects="stageMove"))
                return dict(id="resp_" + str(len(inner.calls)), status="completed", model=args["model"],
                    output_text=json.dumps(answer), usage=dict(input_tokens=10, output_tokens=5,
                    cached_input_tokens=0, reasoning_tokens=0, total_tokens=15))
        provider = CoachAndJudge()
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "offline-test"}), mock.patch.object(
                priority_transfer, "OpenAIResponsesClient", return_value=provider):
            status, output = self.invoke(self.args + self.live)
            self.assertEqual(0, status, output)
            self.assertNotEqual(0, self.invoke(self.args + self.live)[0])
        records = self.jsonl(self.output / "candidates/records.jsonl")
        self.assertEqual([(case, rep) for rep in (1, 2, 3) for case in ("unseen-A", "unseen-B")],
                         [(r["caseID"], r["repetition"]) for r in records])
        self.assertFalse(records[0]["mechanicalValidation"]["valid"])
        self.assertEqual(6, len(self.jsonl(self.output / "grades/absolute-grades.jsonl")))
        self.assertEqual(11, len(provider.calls))  # Six candidates, five grades; never reroll.
        self.assertEqual(11, sum(r["state"] == "completed" for r in self.jsonl(self.ledger)))
        self.assertTrue(all("Private transfer brief." not in c["user_prompt"] for c in provider.calls[:6]))
        self.assertTrue(all("Private transfer brief." in c["user_prompt"] for c in provider.calls[6:]))
        report = json.loads((self.output / "report/aggregate.json").read_text())
        self.assertEqual([], report["integrityIssues"])
        self.assertFalse(report["evidence"]["promotionEvidenceEligible"])

    def test_transport_failure_keeps_first_attempt_and_stops_later_spending(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "offline-test"}), mock.patch.object(
                priority_transfer, "OpenAIResponsesClient") as provider:
            provider.return_value.complete.side_effect = RuntimeError("provider-private")
            status, message = self.invoke(self.args + self.live)
        self.assertNotEqual(0, status, message)
        self.assertNotIn("provider-private", message)
        rows = self.jsonl(self.output / "candidates.progress.jsonl")
        self.assertEqual(["providerError"], [r["generationStatus"] for r in rows])
        self.assertEqual(["reserved"], [r["state"] for r in self.jsonl(self.ledger)])

    def test_unusable_grading_output_path_is_rejected_before_generation(self):
        symlink = self.root / "alias"
        symlink.symlink_to(self.root, target_is_directory=True)
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "offline-test"}), mock.patch.object(
                priority_transfer, "OpenAIResponsesClient", side_effect=AssertionError("opened provider")):
            status, _ = self.invoke(self.args + self.live + ["--output", symlink / "arm"])
        self.assertNotEqual(0, status)
        self.assertFalse(self.ledger.exists())

    @staticmethod
    def jsonl(path):
        return [json.loads(line) for line in path.read_text().splitlines()]
