import hashlib
import json
import unittest
from dataclasses import replace
import chess

from Tools.CoachingEval.benchmark.engine_context import EngineContext
from CoachingServer.service import HostedCoachingService
from CoachingServer.tests.test_service import RecordingProvider, hosted_request
from Tools.CoachingEval.benchmark.configuration import load_candidate, load_prices
from Tools.CoachingEval.benchmark.runner import _preflight, _base_record, run_candidates
from Tools.CoachingEval.tests import test_benchmark_runner as fixtures


class EngineContextTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.BenchmarkRunnerTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.turn = self.fixture.corpus.turns[0]
        self.corpus = replace(self.fixture.corpus, turns=(self.turn,))
        request = self.turn.request
        self.analysis = dict(positionFEN=request["position"]["fen"], sideToMove="white", historyMode="fullGame",
            draft=(request["interaction"].get("tentativeMove") or {}).get("canonicalMove"),
            analysisMilliseconds=240.0, candidates=[dict(move="b1c3", score={"centipawns": 25},
            line=["b1c3"], notation=["Nc3"], depth=12, nodes=200000)], proposed=None)
        self.data = dict(schemaVersion="coaching-engine-evidence.v1", corpusSHA256=self.corpus.sha256,
            metadata=dict(engine="Stockfish 18", binarySHA256="a" * 64, libraryVersion="1.11.2",
                          threads=1, hashMB=64, nodesPerSearch=200000, multiPV=3, maximumLinePlies=5),
            entries=[dict(caseID=self.turn.identifier, requestSHA256=hashlib.sha256(json.dumps(request,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest(), analysis=self.analysis)])
        self.path = self.fixture.root / "engine.json"

    def save(self):
        self.path.write_text(json.dumps(self.data))

    def test_runner_logs_exact_augmented_prompt_and_binds_engine_identity(self):
        self.save()
        context = EngineContext(self.path, self.corpus)
        old = _preflight([self.fixture.configuration], (self.turn,), 1, self.fixture.prices)[0]
        cell = _preflight([self.engine_candidate()], (self.turn,), 1, self.fixture.prices, engine_context=context)[0]
        row = _base_record(cell)
        self.assertTrue(row["userPrompt"].startswith(old["compilation"].markdown))
        self.assertIn("Stockfish 18", row["userPrompt"])
        self.assertIn("+0.25", row["userPrompt"])
        self.assertIn("not forced", row["userPrompt"])
        self.assertEqual(context.sha256, row["engineEvidenceSHA256"])
        self.assertEqual(240.0, row["engineAnalysisMilliseconds"])
        self.assertNotEqual(_base_record(old)["userPromptSHA256"], row["userPromptSHA256"])
        self.assertNotIn(self.turn.grader_brief.coaching_purpose, row["userPrompt"])

    def test_interaction_candidate_changes_only_delivery_and_matches_hosted_service(self):
        self.save()
        root = fixtures.ROOT
        benchmark = root / "Tools/CoachingEval/benchmark"
        v3, v4 = [load_candidate(benchmark / f"configs/astra-judgment-{name}-low.json", root)
                  for name in ("discovery-v3", "interaction-v4")]
        raw = json.dumps(dict(message=[dict(type="piece", text="your knight", square="b1"),
                                       dict(type="text", text=" can take which piece?")],
                              actions=["hint"], visuals=[], expects="findSafeCapture"))
        expected = dict(message=[dict(type="text", text="your knight"),
                                 dict(type="text", text=" can take which piece?")],
                        actions=["hint"], visuals=[], expects="findSafeCapture")
        provider = RecordingProvider()
        provider.response["output_text"] = raw
        out = self.fixture.root / "delivery"
        corpus = replace(self.corpus, raw_cases=self.corpus.raw_cases[:1])
        run_candidates(corpus=corpus, configurations=[v3, v4], mode="quick", diagnostic_subset=True,
                       destination=out, provider_factory=lambda _: provider,
                       price_table=load_prices(benchmark / "pricing-v2.json"),
                       engine_context=EngineContext(self.path, corpus))
        strict, repaired = [json.loads(row) for row in (out / "records.jsonl").read_text().splitlines()]
        self.assertEqual(provider.calls[0], provider.calls[1])  # includes rendered prompts, generated schema
        self.assertFalse(strict["mechanicalValidation"]["valid"])
        self.assertEqual(expected, repaired["parsedTurn"])
        self.assertEqual(raw, repaired["sanitizedOutput"])  # the model's original for reproducible replay
        transcript = next((out / "transcripts").glob(f"{v4.identifier}--*.md")).read_text()
        delivered_json = transcript.split("## Validated response\n\n```json\n")[1].split("\n```")[0]
        self.assertEqual(expected, json.loads(delivered_json))
        envelope = dict(hosted_request(request=self.turn.request), schemaVersion="hosted-coaching-request.v4")
        response = HostedCoachingService(provider=provider, configuration=v4.model_configuration).complete(envelope)
        self.assertEqual("hosted-coaching-turn.v4", response.response["schemaVersion"])
        self.assertEqual(expected, response.response["turn"])
        self.assertEqual(provider.calls[0]["schema"], provider.calls[-1]["schema"])

    def test_evidence_for_different_request_is_rejected_before_generation(self):
        self.data["entries"][0]["requestSHA256"] = "b" * 64
        self.save()
        with self.assertRaises(ValueError):
            EngineContext(self.path, self.corpus)

    def test_mate_distance_is_distinct_from_pawn_score(self):
        self.analysis["candidates"][0]["score"] = {"mate": -3}
        self.save()
        context = EngineContext(self.path, self.corpus)
        cell = _preflight([self.engine_candidate()], (self.turn,), 1, self.fixture.prices, engine_context=context)[0]
        self.assertIn("opponent can mate in 3", cell["compilation"].markdown)
        self.assertNotIn("-0.03", cell["compilation"].markdown)

    def engine_candidate(self, policy="stockfish"):
        candidate = self.fixture.make_configuration(identifier="engine", baseline=False)
        raw = dict(candidate.raw, schemaVersion="coaching-quality-candidate.v3", engineEvidence=policy)
        candidate.path.write_text(json.dumps(raw))
        return load_candidate(candidate.path, candidate.repository_root)

    def board_facts(self, fen, draft, alternative):
        # Exercise the evidence renderer with a legally replayed, bound artifact.
        board = chess.Board(fen)
        def line(moves):
            position = board.copy()
            notation = []
            for move in moves:
                notation.append(position.san(position.parse_uci(move)))
                position.push_uci(move)
            return dict(self.analysis["candidates"][0], move=moves[0], line=moves, notation=notation)
        request = json.loads(json.dumps(self.turn.request))
        request["position"]["fen"] = fen
        request["interaction"]["tentativeMove"] = {"canonicalMove": draft[0]}
        turn = replace(self.turn, request=request)
        self.analysis.update(positionFEN=fen, sideToMove="white" if board.turn else "black",
                             draft=draft[0], proposed=line(draft), candidates=[line(alternative)])
        self.data["entries"][0]["requestSHA256"] = hashlib.sha256(json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        self.save()
        context = EngineContext(self.path, replace(self.corpus, turns=(turn,)))
        compilation = _preflight([self.fixture.configuration], (self.turn,), 1, self.fixture.prices)[0]["compilation"]
        original = context.augment(turn, compilation).markdown
        result = context.augment(turn, compilation, policy="stockfish-board-facts-v1").markdown
        self.assertTrue(result.startswith(original))
        return result[len(original):]

    def test_board_facts_distinguish_knight_that_mates_from_knight_that_can_be_taken(self):
        text = self.board_facts("r2qkbnr/ppp2ppp/2np4/4N2b/2B1P3/2N4P/PPPP1PP1/R1BQK2R b KQkq - 0 6",
                                ["h5d1", "c4f7", "e8e7", "c3d5"], ["d6e5"])
        self.assertRegex(text, r"captures [Ww]hite knight on e5")
        self.assertRegex(text, r"checkmate[^\n]*[Ww]hite knight[^\n]*displayed on c3")
        self.assertNotRegex(text, r"checkmate[^\n]*displayed on e5")

    def test_board_facts_describe_real_double_attack_not_material_won(self):
        text = self.board_facts("r1b2r2/ppp1qp1k/2np3p/4pP1Q/2B4N/3P4/PPP2PPP/R4RK1 w - - 1 14",
                                ["f1e1"], ["h4g6"])
        self.assertRegex(text, r"attacks[^\n]*[Bb]lack queen on e7")
        self.assertRegex(text, r"attacks[^\n]*[Bb]lack rook on f8")
        self.assertNotIn("wins", text)

    def test_discovered_check_identifies_the_stationary_checker_not_the_mover(self):
        text = self.board_facts("4k3/7p/8/8/8/8/4B3/K3R3 b - - 0 1", ["h7h6", "e2d3"], ["h7h5"])
        self.assertRegex(text, r"check[^\n]*[Ww]hite rook[^\n]*displayed on e1")
        self.assertNotRegex(text, r"check[^\n]*[Ww]hite bishop")

    def test_facts_policy_cannot_run_without_evidence(self):
        with self.assertRaisesRegex(ValueError, "supplied experiment treatment"):
            _preflight([self.engine_candidate("stockfish-board-facts-v1")], (self.turn,), 1, self.fixture.prices)

    def test_runner_only_sends_checkers_displayed_square_for_board_facts_policy(self):
        request = json.loads(json.dumps(self.turn.request))
        request["interaction"]["tentativeMove"] = next(m for m in request["legalMoves"] if m["canonicalMove"] == "b1c3")
        turn = replace(self.turn, request=request)
        self.analysis.update(draft="b1c3", proposed=dict(self.analysis["candidates"][0],
                             line=["b1c3", "e8e7", "c3d5"], notation=["Nc3", "Ke7", "Nd5+"]))
        self.data["entries"][0]["requestSHA256"] = hashlib.sha256(json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        self.save()
        context = EngineContext(self.path, replace(self.corpus, turns=(turn,)))
        def sent_prompt(policy):
            cells = _preflight([self.engine_candidate(policy)], (turn,), 1, self.fixture.prices, engine_context=context)
            return _base_record(cells[0])["userPrompt"]
        raw, grounded = sent_prompt("stockfish"), sent_prompt("stockfish-board-facts-v1")
        self.assertTrue(grounded.startswith(raw))
        self.assertRegex(grounded[len(raw):], r"check[^\n]*White knight displayed on c3")

    def test_plain_candidate_cannot_silently_receive_engine_evidence(self):
        self.save()
        with self.assertRaisesRegex(ValueError, "engine evidence"):
            _preflight([self.fixture.configuration], (self.turn,), 1, self.fixture.prices,
                       engine_context=EngineContext(self.path, self.corpus))

    def test_engine_candidate_requires_evidence_and_cannot_share_it_with_plain_arm(self):
        engine = self.engine_candidate()
        self.save()
        with self.assertRaisesRegex(ValueError, "engine evidence"):
            _preflight([engine], (self.turn,), 1, self.fixture.prices)
        with self.assertRaisesRegex(ValueError, "engine evidence"):
            _preflight([engine, self.fixture.configuration], (self.turn,), 1, self.fixture.prices,
                       engine_context=EngineContext(self.path, self.corpus))

    def test_missing_swapped_or_mislabeled_proposal_is_rejected(self):
        request = json.loads(json.dumps(self.turn.request))
        board = chess.Board(request["position"]["fen"])
        self.assertIn(chess.Move.from_uci("b1c3"), board.legal_moves)
        self.assertIn(chess.Move.from_uci("b1a3"), board.legal_moves)
        request["interaction"]["tentativeMove"] = {"canonicalMove": "b1c3"}
        self.turn = replace(self.turn, request=request)
        self.corpus = replace(self.corpus, turns=(self.turn,))
        self.data["entries"][0]["requestSHA256"] = hashlib.sha256(json.dumps(request,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
        self.analysis["draft"] = "b1c3"
        valid = dict(self.analysis["candidates"][0])
        for proposed in (None, dict(valid, move="b1a3", line=["b1a3"], notation=["Na3"]),
                         dict(valid, line=["b1a3"], notation=["Na3"]), dict(valid, notation=["Na3"])):
            self.analysis["proposed"] = proposed
            self.save()
            with self.assertRaises(ValueError):
                EngineContext(self.path, self.corpus)
