"""Validate the priority anchors offline; --live grades only the judge, never a coach."""

import argparse
import os
from pathlib import Path

from Tools.CoachingEval.benchmark.budget import BudgetedClient
from Tools.CoachingEval.benchmark.configuration import load_judge, load_prices
from Tools.CoachingEval.benchmark.corpus import PRIORITY_SCHEMA, load_corpus
from Tools.CoachingEval.benchmark.sensitivity import JudgeSensitivity
from Tools.CoachingEval.openai_responses import OpenAIResponsesClient


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--journal", type=Path)
    parser.add_argument("--max-cost")
    args = parser.parse_args(argv)
    base = Path(__file__).resolve().parent
    judge = load_judge(base / "configs/judge-v5.json", base.parents[2])
    controls = base / "judge-priority-v1.json"
    corpus = load_corpus(args.corpus)
    if corpus.manifest_schema != PRIORITY_SCHEMA:
        parser.error("Expected the priority corpus")
    _, payloads, _ = JudgeSensitivity.preflight(controls, corpus)
    print(f"{len(payloads)} blinded controls validated; {len(corpus.select())} development boards.", flush=True)
    if not args.live:
        return 0
    if not (args.output and args.journal and args.max_cost and os.environ.get("OPENAI_API_KEY")):
        parser.error("--live requires --output, --journal, --max-cost and OPENAI_API_KEY")
    prices = load_prices(base / "pricing-v2.json")
    meter = BudgetedClient(OpenAIResponsesClient(api_key=os.environ["OPENAI_API_KEY"]), prices, args.journal, args.max_cost)
    try:
        result = JudgeSensitivity.run(controls, corpus, judge, meter, prices, args.output)
    finally:
        print(f"Conservative cumulative cost/reservations: ${meter.spent}; unknown calls: {meter.unknown_calls}")
    passed = sum(row["passed"] for row in result["rows"])
    print(f"{passed}/{len(result['rows'])} checks passed. Evidence: {args.output}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
