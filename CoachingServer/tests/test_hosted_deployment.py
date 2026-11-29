"""The deployable bundle, not the full checkout, must run the real server."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
import shutil

from CoachingServer.tests.test_service import RecordingProvider, hosted_request

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/deploy_coaching_server.py"


class HostedDeploymentTests(unittest.TestCase):
    def offline_package_source(self, temporary, *, bad_archive=False, bad_binary=False):
        """Exercise the real CLI against a tiny local release with fixture-only digest pins."""
        directory = Path(temporary)
        root = directory / "source"
        for name in ("CoachingServer", "Tools/CoachingEval", "api", "scripts"):
            shutil.copytree(ROOT / name, root / name, ignore=shutil.ignore_patterns("__pycache__", "tests"))
        for name in ("requirements.txt", ".python-version", "vercel.json"):
            shutil.copyfile(ROOT / name, root / name)
        binary = b"offline engine fixture\n"
        archive = directory / "fixture.tar"
        with tarfile.open(archive, "w") as release:
            for name, data in (("stockfish-ubuntu-x86-64-sse41-popcnt", binary),
                               ("Copying.txt", b"offline license"), ("AUTHORS", b"offline authors"),
                               ("src/unrelated", b"not deployable")):
                member = tarfile.TarInfo("stockfish/" + name)
                member.size = len(data)
                release.addfile(member, io.BytesIO(data))
        release_path = root / "CoachingServer/stockfish-release.json"
        metadata = json.loads(release_path.read_text())
        metadata.update(archiveURL=archive.as_uri(),
                        archiveSHA256="0" * 64 if bad_archive else hashlib.sha256(archive.read_bytes()).hexdigest(),
                        binarySHA256="0" * 64 if bad_binary else hashlib.sha256(binary).hexdigest())
        release_path.write_text(json.dumps(metadata))
        return root / "scripts/deploy_coaching_server.py", {"CHESS_TUTOR_STOCKFISH_ARCHIVE": str(archive)}

    def test_package_rejects_changed_archive_or_executable_without_publishing_a_partial_bundle(self):
        for field in ("archive", "binary"):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as temporary:
                bundle = Path(temporary) / "runtime"
                script, env = self.offline_package_source(temporary, **{"bad_" + field: True})
                result = subprocess.run([sys.executable, str(script), "--package", str(bundle)],
                                        env={**os.environ, **env}, capture_output=True, text=True)
                self.assertNotEqual(0, result.returncode)
                self.assertIn(field, result.stderr.lower())
                self.assertFalse(bundle.exists())

    def test_deploy_creates_private_configuration_without_secrets_in_arguments_or_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            # The fixture's release URL is a local file: exercise downloading via the manifest
            # when there is no operator-provided archive, without contacting an external service.
            script, _ = self.offline_package_source(temporary)
            for name in ("security", "vercel"):
                shutil.copyfile(ROOT / "CoachingServer/tests/fixtures/setup_command.py", directory / name)
                (directory / name).chmod(0o755)
            (directory / "keys.json").write_text(json.dumps({"ChessTutor-CoachingEval-OpenAI": "test-openai-key"}))
            environment = {**os.environ, "PATH": str(directory) + os.pathsep + os.environ["PATH"], "SETUP_TEST_STATE": temporary}
            environment.pop("CHESS_TUTOR_STOCKFISH_ARCHIVE", None)
            result = subprocess.run([sys.executable, str(script), "--deploy"], cwd=temporary, env=environment, capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stderr)
            keys = json.loads((directory / "keys.json").read_text())
            self.assertGreaterEqual(len(keys["ChessTutor-HostedCoaching-Family"]), 43)
            calls = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()]
            deploy, = [call for call in calls if call["command"] == "vercel" and call["args"][0] == "deploy"]
            self.assertIn("--archive=tgz", deploy["args"])
            argv = json.dumps([call["args"] for call in calls])
            for secret in keys.values():
                self.assertNotIn(secret, argv)
                self.assertNotIn(secret, result.stdout + result.stderr)
            inputs = {call["args"][2]: call["input"] for call in calls if call["command"] == "vercel" and call["args"][:2] == ["env", "add"]}
            self.assertEqual("test-openai-key", inputs["OPENAI_API_KEY"])
            self.assertEqual(keys["ChessTutor-HostedCoaching-Family"], inputs["CHESS_TUTOR_COACHING_ACCESS_TOKEN"])
            self.assertIn("https://chess-tutor-coaching.vercel.app", result.stdout)

            environment["SETUP_TEST_FAIL"] = "vercel"
            result = subprocess.run([sys.executable, str(script), "--deploy"], cwd=temporary, env=environment, capture_output=True, text=True)
            self.assertNotEqual(0, result.returncode)
            self.assertNotIn("test-openai-key", result.stdout + result.stderr)

    def test_packaged_server_boots_with_pinned_policy_and_enforces_authentication(self):
        # Catches missing runtime imports/resources and accidental inclusion of local data.
        self.assertTrue(SCRIPT.is_file(), "A reproducible deployment command is required")
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary) / "runtime"
            script, archive_env = self.offline_package_source(temporary)
            result = subprocess.run(
                [sys.executable, str(script), "--package", str(bundle)],
                cwd=temporary, env={**os.environ, **archive_env}, capture_output=True, text=True,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            files = {str(path.relative_to(bundle)) for path in bundle.rglob("*") if path.is_file()}
            self.assertIn("api/index.py", files)
            self.assertIn("CoachingServer/bin/stockfish", files)
            executable = bundle / "CoachingServer/bin/stockfish"
            self.assertEqual(b"offline engine fixture\n", executable.read_bytes())
            self.assertTrue(os.access(executable, os.X_OK))
            self.assertEqual(b"offline license", (executable.parent / "Copying.txt").read_bytes())
            self.assertEqual(b"offline authors", (executable.parent / "AUTHORS").read_bytes())
            self.assertFalse(any("unrelated" in name or name.endswith((".tar", ".jsonl")) for name in files))
            self.assertNotIn(".env", files)
            self.assertFalse(any("tests/" in name or name.startswith(("ChessTutor/", ".coaching-eval/", ".git/", ".venv/")) for name in files))
            self.assertLess(sum(path.stat().st_size for path in bundle.rglob("*") if path.is_file()), 1_000_000)
            environment = {**os.environ, "OPENAI_API_KEY": "test-not-a-real-key", "CHESS_TUTOR_COACHING_ACCESS_TOKEN": "test-family-token"}
            environment.pop("PYTHONPATH", None)
            environment.update(json.loads((bundle / "vercel.json").read_text())["env"])
            probe = '''
from pathlib import Path
import json
import os
import sys
from unittest.mock import patch
from api.index import app
from CoachingServer.model_configuration import HostedModelConfiguration
from Tools.CoachingEval.openai_responses import OpenAIResponsesClient
c = HostedModelConfiguration.load(os.environ["CHESS_TUTOR_COACHING_MODEL_CONFIG"], Path.cwd())
assert c.model == "gpt-6-astra"
assert c.user_prompt_generator == "chess-native-grounded-v4"
assert c.initial_reasoning_effort == c.simple_follow_up_reasoning_effort == "low"
assert c.system_prompt_sha256 == "d15b6f422607b4325089ca1a1522e5927d5afc46313bbdccb8cd90fd8b297225"
client = app.test_client()
assert client.get("/health").json == {"status": "ok"}
assert client.post("/v1/coaching-turn", json={}).status_code == 401
assert client.post("/v1/coaching-turn", json={}, headers={"Authorization": "Bearer wrong"}).status_code == 401
assert client.post("/v1/coaching-turn", json={}, headers={"Authorization": "Bearer test-family-token"}).status_code == 400
for path in ("/.env", "/CoachingServer/http_app.py", "/vercel.json"):
    assert client.get(path).status_code == 404
fixture = json.load(sys.stdin)
with patch.object(OpenAIResponsesClient, "complete", return_value=fixture["response"]) as provider:
    for previous in (None, "resp_previous"):
        fixture["request"]["previousResponseID"] = previous
        result = client.post("/v1/coaching-turn", json=fixture["request"],
                             headers={"Authorization": "Bearer test-family-token"})
        assert result.status_code == 200, result.json
        assert provider.call_args.kwargs["timeout"] == 60, provider.call_args.kwargs["timeout"]
    assert provider.call_count == 2  # one attempt per turn, no new automatic retry
platform = json.loads(Path("vercel.json").read_text())["functions"]["api/index.py"]["maxDuration"]
assert platform >= c.timeout_seconds + 30
'''
            fixture = json.dumps({"request": hosted_request(), "response": RecordingProvider().response})
            result = subprocess.run([sys.executable, "-c", probe], cwd=bundle, env=environment,
                                    input=fixture, capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stderr)

    def test_package_refuses_to_overwrite_an_existing_directory(self):
        self.assertTrue(SCRIPT.is_file())
        with tempfile.TemporaryDirectory() as temporary:
            result = subprocess.run([sys.executable, str(SCRIPT), "--package", temporary], capture_output=True, text=True)
            self.assertNotEqual(0, result.returncode)


if __name__ == "__main__":
    unittest.main()
