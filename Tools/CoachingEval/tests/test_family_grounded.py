"""Production WSGI routing; the model endpoint is recorded, never contacted."""

import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
from threading import Thread
import time
import unittest
from unittest import mock

from CoachingServer.tests.test_service import RecordingProvider, ROOT, hosted_request


FIXTURE = json.loads((ROOT / "Tools/CoachingEval/fixtures/visual-coaching-validation-v1.json").read_text())


class FamilyGroundedTests(unittest.TestCase):
    def setUp(self):
        self.provider = RecordingProvider()
        self.staged = next(c["turn"] for c in FIXTURE["cases"] if c["id"] == "staged-visible-piece")
        self.provider.response["output_text"] = json.dumps(self.staged)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        (self.directory / "bin").mkdir()
        self.engine = self.directory / "bin/stockfish"
        self.log = self.directory / "engine-log"
        self.stall = self.directory / "stall"

    def install_engine(self):
        fixture = Path(__file__).parent / "fixtures/family_uci.py"
        self.engine.write_text(f"#!{sys.executable}\nLOG_PATH = {str(self.log)!r}\nSTALL_PATH = {str(self.stall)!r}\n"
                               + fixture.read_text())
        self.engine.chmod(0o400)  # The platform dropped its execute bits.
        digest = hashlib.sha256(self.engine.read_bytes()).hexdigest()
        (self.directory / "stockfish-release.json").write_text(json.dumps({"binarySHA256": digest}))

    def events(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def assert_engine_exited(self, pid):
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.01)
        self.fail("An external engine outlived its turn")

    def client(self):
        with mock.patch.dict(os.environ, dict(OPENAI_API_KEY="offline", CHESS_TUTOR_COACHING_ACCESS_TOKEN="test",
                             CHESS_TUTOR_COACHING_MODEL_CONFIG="CoachingServer/configs/production-v2.json"), clear=True), \
             mock.patch("CoachingServer.http_app.OpenAIResponsesClient", return_value=self.provider), \
             mock.patch("CoachingServer.structured_logging.configure_application_logging"), \
             mock.patch("CoachingServer.family_grounded._ENGINE_DIRECTORY", self.directory):
            return runpy.run_path(str(ROOT / "api/index.py"))["app"].test_client()

    def post(self, client, version="v4", previous=None, token="test"):
        request = FIXTURE["requests"]["staged" if version == "v4" else "normal"]
        envelope = dict(hosted_request(request=request, previous_response_id=previous),
                        schemaVersion="hosted-coaching-request." + version)
        return client.post("/v1/coaching-turn", json=envelope, headers={"Authorization": "Bearer " + token})

    def test_wsgi_never_delivers_perfectly_valid_but_ungrounded_v4_when_engine_missing(self):
        response = self.post(self.client())
        self.assertEqual(503, response.status_code, response.json)
        self.assertEqual({"error": {"code": "providerUnavailable"}}, response.json)
        self.assertFalse(self.provider.calls)

    def test_health_auth_and_v3_need_no_engine(self):
        self.provider.response = RecordingProvider().response
        with mock.patch("chess.engine.SimpleEngine.popen_uci", side_effect=AssertionError("not a v4 request")) as spawn:
            client = self.client()
            self.assertEqual({"status": "ok"}, client.get("/health").json)
            self.assertEqual(401, self.post(client, token="wrong").status_code)
            response = self.post(client, version="v3", previous="resp_previous")
        self.assertEqual(200, response.status_code, response.json)
        self.assertEqual("hosted-coaching-turn.v3", response.json["schemaVersion"])
        self.assertEqual("resp_previous", self.provider.calls[0]["previous_response_id"])
        self.assertEqual("d15b6f422607b4325089ca1a1522e5927d5afc46313bbdccb8cd90fd8b297225",
                         hashlib.sha256(self.provider.calls[0]["system_prompt"].encode()).hexdigest())
        self.assertNotIn("engine cross-check", self.provider.calls[0]["user_prompt"])
        self.assertFalse(spawn.called)

    def test_wsgi_executes_verified_private_copy_and_delivers_the_frozen_grounded_candidate(self):
        self.install_engine()
        client = self.client()
        previous = None
        for _ in range(2):
            with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "not-for-child", "CHESS_TUTOR_COACHING_ACCESS_TOKEN": "private"}):
                response = self.post(client, previous=previous)
            self.assertEqual(200, response.status_code, response.json)
            self.assertEqual(self.staged, response.json["turn"])
            sent = self.provider.calls[-1]
            self.assertEqual("resp_provider-private-id" if previous else None, sent["previous_response_id"])
            previous = response.json["continuationID"]
            self.assertEqual("e7fd17d227be6e48b5e998f7e563bbf9aee70ab5702e058136b71820741aa06f",
                             hashlib.sha256(sent["system_prompt"].encode()).hexdigest())
            self.assertIn("check by the White knight displayed on a3", sent["user_prompt"])
            self.assertIn("Candidate 1: b1c3", sent["user_prompt"])
            self.assertEqual(("gpt-6-astra", "low", 2048, 60, True),
                             tuple(sent[k] for k in ("model", "reasoning_effort", "maximum_output_tokens", "timeout", "store")))
        events = self.events()
        children = [item for item in events if isinstance(item, dict)]
        self.assertEqual(2, len({c["pid"] for c in children}))
        self.assertFalse(any(c["hasSecrets"] for c in children))
        for child in children:
            self.assert_engine_exited(child["pid"])
        copy = Path(children[0]["executable"])
        self.assertNotEqual(self.engine, copy)
        self.assertEqual(0o700, copy.parent.stat().st_mode & 0o777)
        self.assertEqual(0o500, copy.stat().st_mode & 0o777)
        self.assertEqual(0o400, self.engine.stat().st_mode & 0o777)
        self.assertEqual(2, events.count("setoption name Hash value 64"))
        self.assertEqual(2, events.count("setoption name MultiPV value 3"))
        self.assertEqual(["go nodes 200000", "go nodes 200000 searchmoves b1a3"] * 2,
                         [s for s in events if isinstance(s, str) and s.startswith("go ")])

    def test_bad_digest_never_executes_or_calls_provider(self):
        self.install_engine()
        (self.directory / "stockfish-release.json").write_text(json.dumps({"binarySHA256": "0" * 64}))
        response = self.post(self.client())
        self.assertEqual(503, response.status_code, response.json)
        self.assertFalse(self.log.exists())
        self.assertFalse(self.provider.calls)

    def test_no_draft_with_a_contradictory_native_board_rejected_before_engine_or_provider(self):
        self.install_engine()
        normal = FIXTURE["requests"]["normal"]
        request = dict(normal, position=dict(normal["position"], fen="4k3/8/8/8/8/8/8/1N2K3 w - - 0 1"))
        envelope = dict(hosted_request(request=request), schemaVersion="hosted-coaching-request.v4")
        response = self.client().post("/v1/coaching-turn", json=envelope, headers={"Authorization": "Bearer test"})
        self.assertEqual(400, response.status_code, response.json)
        self.assertFalse(self.log.exists())
        self.assertFalse(self.provider.calls)

    def test_busy_or_stalled_search_fails_closed_and_the_next_turn_recovers(self):
        self.install_engine()
        self.stall.touch()
        client = self.client()
        statuses = []
        with mock.patch("CoachingServer.family_grounded._ENGINE_SECONDS", 1.5):
            first = Thread(target=lambda: statuses.append(self.post(client).status_code))
            first.start()
            try:
                deadline = time.monotonic() + 1
                while time.monotonic() < deadline and (not self.log.exists() or "go nodes 200000" not in self.log.read_text()):
                    time.sleep(0.01)
                self.assertIn("go nodes 200000", self.log.read_text())
                self.assertEqual(503, self.post(client).status_code)
            finally:
                first.join(3)
            self.assertEqual([503], statuses)
            self.assertFalse(self.provider.calls)
            self.assert_engine_exited(self.events()[0]["pid"])
        self.stall.unlink()
        self.assertEqual(200, self.post(client).status_code)
        self.assertEqual(1, len(self.provider.calls))
