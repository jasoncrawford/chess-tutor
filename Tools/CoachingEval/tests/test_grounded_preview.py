import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
from threading import Event, Thread
from types import SimpleNamespace
import unittest
from unittest import mock

import chess
import chess.engine

from CoachingServer.tests.test_service import RecordingProvider, ROOT, hosted_request
from Tools.CoachingEval.benchmark.configuration import load_candidate, load_prices
from Tools.CoachingEval.benchmark.engine_context import EngineContext
from Tools.CoachingEval.benchmark.runner import _preflight
from Tools.CoachingEval.grounded_preview import create_preview_application


BENCHMARK = ROOT / "Tools/CoachingEval/benchmark"
FIXTURE = json.loads((ROOT / "Tools/CoachingEval/fixtures/visual-coaching-validation-v1.json").read_text())
DRAFT_LINE = ["b1a3", "e8f7", "a3b5", "b8a8", "b5d6"]


class OfflineEngine:
    """Only replace external UCI I/O; StockfishEvidence still replays the board and both searches."""
    id = {"name": "Stockfish 18"}

    def __init__(self):
        self.options = {}
        self.searches = []

    def configure(self, options):
        self.options.update(options)

    def close(self):
        pass

    def analyse(self, board, limit, *, game, multipv=None, root_moves=None):
        self.searches.append((board.fen(), limit.nodes, multipv, root_moves))
        moves = ["b1c3"] if multipv else DRAFT_LINE
        info = dict(pv=[chess.Move.from_uci(move) for move in moves],
                    score=chess.engine.PovScore(chess.engine.Cp(25), chess.WHITE), depth=12, nodes=200000)
        return [info] if multipv else info


class GroundedPreviewTests(unittest.TestCase):
    def setUp(self):
        self.request = FIXTURE["requests"]["staged"]
        self.candidate = load_candidate(BENCHMARK / "configs/astra-judgment-interaction-v4-low.json", ROOT)
        self.engine = OfflineEngine()
        self.provider = RecordingProvider()
        self.turn = next(c["turn"] for c in FIXTURE["cases"] if c["id"] == "staged-visible-piece")
        self.provider.response["output_text"] = json.dumps(self.turn)

    def client(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "offline", "CHESS_TUTOR_COACHING_ACCESS_TOKEN": "test"}, clear=True), \
             mock.patch("CoachingServer.http_app.OpenAIResponsesClient", return_value=self.provider):
            return create_preview_application(self.candidate, self.engine, binary_sha256="a" * 64).test_client()

    def post(self, client, previous=None, version="v4", token="test"):
        envelope = dict(hosted_request(request=self.request, previous_response_id=previous),
                        schemaVersion="hosted-coaching-request." + version)
        return client.post("/v1/coaching-turn", json=envelope, headers={"Authorization": "Bearer " + token})

    def test_grounded_native_initial_and_followup_match_frozen_benchmark_inputs(self):
        # The benchmark reads its independently specified, board-checked frozen artifact.
        ids = ["first", "second", "third"]
        turns = [SimpleNamespace(identifier=i, group_id="sequence", step_index=n, request=self.request)
                 for n, i in enumerate(ids, 1)]
        corpus = SimpleNamespace(sha256="b" * 64, turns=turns)
        fen = self.request["position"]["fen"]
        line = dict(move="b1c3", score={"centipawns": 25}, line=["b1c3"], notation=["Nc3"], depth=12)
        analysis = dict(positionFEN=fen, sideToMove="white", draft="b1a3", candidates=[line], analysisMilliseconds=1,
                        proposed=dict(line, move="b1a3", line=DRAFT_LINE, notation=["Na3", "Kf7", "Nb5", "Ra8", "Nd6+"]))
        sha = hashlib.sha256(json.dumps(self.request, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "engine.json"
            path.write_text(json.dumps(dict(schemaVersion="coaching-engine-evidence.v1", corpusSHA256=corpus.sha256,
                entries=[dict(caseID=i, requestSHA256=sha, analysis=analysis) for i in ids],
                metadata=dict(engine="Stockfish 18", nodesPerSearch=200000))))
            cells = _preflight([self.candidate], turns, 1, load_prices(BENCHMARK / "pricing-v2.json"),
                               engine_context=EngineContext(path, corpus))

        client = self.client()
        previous = None
        for cell in cells[:2]:
            response = self.post(client, previous)
            self.assertEqual(200, response.status_code, response.json)
            self.assertEqual(self.turn, response.json["turn"])
            self.assertEqual("hosted-coaching-turn.v4", response.json["schemaVersion"])
            sent = self.provider.calls[-1]
            self.assertEqual(cell["compilation"].markdown, sent["user_prompt"])
            self.assertIn("check by the White knight displayed on a3", sent["user_prompt"])
            self.assertEqual(self.candidate.model_configuration.system_prompt, sent["system_prompt"])
            self.assertEqual(cell["schema"], sent["schema"])
            self.assertEqual(cell["reasoningEffort"], sent["reasoning_effort"])
            self.assertEqual("resp_provider-private-id" if previous else None, sent["previous_response_id"])
            previous = response.json["continuationID"]
        self.assertEqual([(fen, 200000, 3, None), (fen, 200000, None, [chess.Move.from_uci("b1a3")])] * 2,
                         self.engine.searches)
        self.assertEqual(1, self.engine.options["Threads"])
        self.assertEqual(64, self.engine.options["Hash"])

    def test_unauthorized_and_legacy_requests_do_not_use_engine(self):
        client = self.client()
        self.assertEqual(401, self.post(client, token="wrong").status_code)
        self.assertFalse(self.provider.calls)
        self.provider.response = RecordingProvider().response
        self.request = FIXTURE["requests"]["normal"]
        response = self.post(client, version="v3")
        self.assertEqual(200, response.status_code, response.json)
        self.assertEqual("hosted-coaching-turn.v3", response.json["schemaVersion"])
        self.assertNotIn("engine cross-check", self.provider.calls[-1]["user_prompt"])
        self.assertFalse(self.engine.searches)

    def test_failed_search_never_sends_ungrounded_prompt(self):
        client = self.client()
        with mock.patch.object(self.engine, "analyse", side_effect=chess.engine.EngineTerminatedError()):
            response = self.post(client)
        self.assertEqual(503, response.status_code)
        self.assertFalse(self.provider.calls)

    def test_empty_engine_result_is_not_a_successful_cross_check(self):
        client = self.client()
        self.request = FIXTURE["requests"]["normal"]
        self.provider.response["output_text"] = json.dumps(next(c["turn"] for c in FIXTURE["cases"] if c["id"] == "plain"))
        with mock.patch.object(self.engine, "analyse", return_value=[]):
            response = self.post(client)
        self.assertEqual(503, response.status_code)
        self.assertFalse(self.provider.calls)

    def test_busy_or_timed_out_engine_never_forwards_a_request(self):
        client = self.client()
        entered, closed = Event(), Event()
        def hang(*args, **kwargs):
            entered.set()
            closed.wait(2)  # Upper bound on the double even if the watchdog is broken.
            raise chess.engine.EngineTerminatedError()

        with mock.patch.object(self.engine, "analyse", side_effect=hang) as search, \
             mock.patch.object(self.engine, "close", closed.set, create=True), \
             mock.patch("Tools.CoachingEval.grounded_preview._SEARCH_SECONDS", 0.3, create=True):
            result = []
            first = Thread(target=lambda: result.append(self.post(client).status_code))
            first.start()
            self.assertTrue(entered.wait(1))
            self.assertEqual(503, self.post(client).status_code)
            first.join(1)
            self.assertEqual([503], result)
            self.assertTrue(closed.is_set())
            self.assertEqual(503, self.post(client).status_code)
            self.assertEqual(1, search.call_count)  # Busy and subsequent requests never start another search.
        self.assertFalse(self.provider.calls)

    def test_native_king_unsafe_draft_gets_verified_rule_fact_without_an_illegal_search(self):
        self.request = copy.deepcopy(self.request)
        self.request["position"]["fen"] = "1r2k3/8/8/8/8/8/8/rN2K3 w - - 0 1"
        self.request["interaction"]["tentativeMove"]["isLegal"] = False
        self.request["legalMoves"] = []
        displayed = self.request["tentativePosition"]
        displayed["status"] = None
        for pieces in (self.request["pieces"], displayed["pieces"]):
            pieces.append(dict(color="black", kind="rook", square="a1", id="piece:black:rook:a1"))
        client = self.client()
        response = self.post(client)
        self.assertEqual(200, response.status_code, response.json)
        prompt = self.provider.calls[-1]["user_prompt"]
        self.assertIn("White king on e1 in check from the Black rook on a1", prompt)
        self.assertNotIn("Child's proposed move (searched", prompt)
        self.assertFalse(self.engine.searches)
        # The display must actually be the result of the claimed move.
        displayed["pieces"].pop()
        self.assertEqual(400, self.post(client).status_code)
        self.assertEqual(1, len(self.provider.calls))

    def test_legal_draft_mislabeled_as_unsafe_is_not_sent(self):
        self.request = copy.deepcopy(self.request)
        self.request["tentativePosition"]["status"] = None
        self.request["interaction"]["tentativeMove"]["isLegal"] = False
        response = self.post(self.client())
        self.assertEqual(400, response.status_code)
        self.assertFalse(self.provider.calls)

    def test_legal_draft_rejects_contradictory_display_but_accepts_absent_legacy_display(self):
        client = self.client()
        self.request = copy.deepcopy(self.request)
        displayed = self.request["tentativePosition"]["pieces"]
        next(p for p in displayed if p["square"] == "a3")["kind"] = "queen"
        self.assertEqual(400, self.post(client).status_code)
        self.assertFalse(self.provider.calls)
        self.assertFalse(self.engine.searches)
        del self.request["tentativePosition"]
        self.provider.response["output_text"] = json.dumps(dict(message=[dict(type="text", text="Is your knight safe?")],
            actions=["hint"], visuals=[], expects="chooseWhetherToPlay"))
        self.assertEqual(200, self.post(client).status_code)
        self.assertEqual(1, len(self.provider.calls))

    def test_wrong_engine_or_plain_candidate_refused_before_serving(self):
        self.engine.id = {"name": "Other engine"}
        with self.assertRaisesRegex(ValueError, "Stockfish 18"):
            self.client()
        self.engine = OfflineEngine()
        self.candidate = load_candidate(BENCHMARK / "configs/astra-visual-v5-low.json", ROOT)
        with self.assertRaisesRegex(ValueError, "board.facts"):
            self.client()
