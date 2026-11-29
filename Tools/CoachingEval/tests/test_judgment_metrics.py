import unittest

from Tools.CoachingEval.benchmark.judgment_metrics import JudgmentMetrics


class JudgmentMetricsTests(unittest.TestCase):
    def test_transfer_is_reported_separately_even_when_a_cell_was_never_attempted(self):
        plan = [dict(cellID=f"a|{case}|r1", configurationID="a", caseID=case, split=split)
                for case, split in [("d", "development"), ("t", "holdout")]]
        rows = [dict(plan[0], mechanicalValidation={"valid": True})]
        grades = [dict(cellID=rows[0]["cellID"], disposition="judged", scores={"coachingJudgment": 5},
                       flags={"severeError": False})]
        splits = JudgmentMetrics.summarize(rows, grades, expected_cells=plan)["a"]["bySplit"]
        self.assertEqual(1, splits["development"]["usefulResponseRate"])
        self.assertEqual(0, splits["holdout"]["usefulResponseRate"])
        self.assertEqual(1, splits["holdout"]["notAttemptedCount"])
        self.assertFalse(splits["holdout"]["complete"])

    def test_failures_and_missing_grades_cannot_inflate_useful_response_rate(self):
        rows = [dict(cellID=f"a|j1|r{i}", configurationID="a", caseID="j1",
                     mechanicalValidation={"valid": i != 3}) for i in range(1, 5)]
        grades = [dict(cellID="a|j1|r1", disposition="judged", scores={"coachingJudgment": 5}, flags={"severeError": False}),
                  dict(cellID="a|j1|r2", disposition="judged", scores={"coachingJudgment": 2}, flags={"severeError": False}),
                  dict(cellID="a|j1|r3", disposition="invalidResponse", scores=None, flags={})]
        result = JudgmentMetrics.summarize(rows, grades)["a"]
        self.assertEqual(3.5, result["judgedMean"])
        self.assertEqual(0.25, result["usefulResponseRate"])
        self.assertEqual(1, result["failedOrInvalidCount"])
        self.assertEqual(1, result["ungradedValidCount"])
        self.assertEqual([5, 2], result["cases"]["j1"]["scores"])

    def test_high_judgment_with_a_severe_error_is_not_a_useful_response(self):
        rows = [dict(cellID="a|j1|r1", configurationID="a", caseID="j1", mechanicalValidation={"valid": True})]
        grades = [dict(cellID="a|j1|r1", disposition="judged", scores={"coachingJudgment": 5}, flags={"severeError": True})]
        self.assertEqual(0, JudgmentMetrics.summarize(rows, grades)["a"]["usefulResponseRate"])
        with self.assertRaises(ValueError):
            JudgmentMetrics.summarize(rows, grades + grades)
        with self.assertRaises(ValueError):
            JudgmentMetrics.summarize([], grades)


if __name__ == "__main__":
    unittest.main()
