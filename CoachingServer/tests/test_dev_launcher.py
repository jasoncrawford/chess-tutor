import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import textwrap
import unittest

from CoachingServer.model_configuration import HostedModelConfiguration
from Tools.CoachingEval.benchmark.configuration import load_candidate


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = REPOSITORY_ROOT / "scripts" / "run_hosted_coaching_dev.sh"


class HostedCoachingDevelopmentLauncherTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temporary_directory.name)
        self.fake_bin = self.temp_path / "bin"
        self.fake_bin.mkdir()
        self.command_log = self.temp_path / "commands.log"
        self.env = os.environ.copy()
        self.env.pop("CHESS_TUTOR_COACHING_MODEL_CONFIG", None)
        self.env.pop("CHESS_TUTOR_STOCKFISH", None)
        self.env.pop("CHESS_TUTOR_COACHING_PREVIEW_CANDIDATE", None)
        self.env.update(
            {
                "PATH": f"{self.fake_bin}:/usr/bin:/bin:/usr/sbin:/sbin",
                "FAKE_COMMAND_LOG": str(self.command_log),
                "CHESS_TUTOR_COACHING_DEV_PORT": "18787",
                "CHESS_TUTOR_COACHING_VENV_DIR": str(self.temp_path / "venv"),
                "SIMCTL_CHILD_UNRELATED_SECRET": "do-not-forward",
                "SIMCTL_CHILD_CHESS_TUTOR_COACHING_MODEL_CONFIG": "do-not-forward-model",
            }
        )
        self._install_successful_fakes()

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_launches_configured_app_without_printing_secrets_and_stops_server(self):
        returncode, combined_output, command_log = self._launch_and_stop()

        self.assertEqual(returncode, 130, combined_output)
        self.assertNotIn("sk-private-key", combined_output)
        self.assertNotIn("local-token-secret", combined_output)
        self.assertNotIn("sk-private-key", command_log)
        self.assertNotIn("local-token-secret", command_log)
        self.assertIn("simctl boot AA821CF0", command_log)
        self.assertIn("simctl bootstatus AA821CF0 -b", command_log)
        self.assertIn("simctl install AA821CF0", command_log)
        self.assertIn(
            "simctl launch --terminate-running-process AA821CF0 "
            "org.jasoncrawford.chesstutor base-url=set token=set extra-child=missing model-config=missing",
            command_log,
        )
        self.assertIn("server-start key=set token=set", command_log)
        self.assertIn("server-stopped", command_log)
        self.assertIn("venv-create", command_log)
        self.assertIn("dependency-install requirements.txt", command_log)
        selected = "CoachingServer/configs/production-v2.json"
        self.assertIn(f"server-model-config={selected}\n", command_log)
        self.assertIn("Local coaching: family deployment policy.", combined_output)
        self.assertIn(f"Model configuration: {selected}", combined_output)
        self.assertNotIn("explicit model configuration override", combined_output)

    def test_explicit_model_configuration_override_is_preserved(self):
        for selected in (
            "CoachingServer/configs/production-v1.json",
            "Tools/CoachingEval/benchmark/configs/models/astra-discovery-low-model.json",
            "",
            "missing model configuration.json",
        ):
            with self.subTest(selected=selected):
                self.env["CHESS_TUTOR_COACHING_MODEL_CONFIG"] = selected
                self.command_log.write_text("")
                returncode, output, command_log = self._launch_and_stop()
                self.assertEqual(returncode, 130, output)
                self.assertIn(f"server-model-config={selected}\n", command_log)
                self.assertIn("Local coaching: explicit model configuration override.", output)
                self.assertNotIn("provisional Astra experience trial", output)
                self.assertIn(f"Model configuration: {selected}\n", output)
                self.assertNotIn("sk-private-key", output + command_log)
                self.assertNotIn("local-token-secret", output + command_log)
                self.assertIn("server-stopped", command_log)

    def test_explicit_preview_launches_loopback_candidate_for_the_selected_simulator(self):
        self._write_executable("stockfish", "#!/bin/bash\nexit 0")
        returncode, output, commands = self._launch_and_stop("--grounded-preview", "ChessTutor Coaching Smoke")
        self.assertEqual(130, returncode, output)
        self.assertIn("Tools.CoachingEval.grounded_preview", commands)
        self.assertIn("astra-judgment-interaction-v4-low.json", commands)
        self.assertIn("simctl install SMOKE123", commands)
        self.assertIn("Stockfish", output)
        self.assertNotIn("family deployment policy", output)
        self.assertNotIn("sk-private-key", output + commands)

    def test_preview_missing_engine_stops_before_boot_and_credentials(self):
        self.env["CHESS_TUTOR_STOCKFISH"] = str(self.temp_path / "missing")
        result = subprocess.run([str(LAUNCHER), "--grounded-preview"], env=self.env,
                                capture_output=True, text=True, timeout=10)
        self.assertNotEqual(0, result.returncode)
        self.assertIn("Stockfish", result.stderr)
        self.assertFalse(self.command_log.exists())

    def test_live_policy_matches_deployment_and_benchmark_except_timeout(self):
        candidate = load_candidate(
            REPOSITORY_ROOT / "Tools/CoachingEval/benchmark/configs/astra-experience-v7-low.json",
            REPOSITORY_ROOT,
        )
        status, output, commands = self._launch_and_stop()
        self.assertEqual(130, status, output)
        selected = next(line.split("=", 1)[1] for line in commands.splitlines()
                        if line.startswith("server-model-config="))
        deployment = json.loads((REPOSITORY_ROOT / "CoachingServer/deployment.json").read_text())
        self.assertEqual(selected, deployment["modelConfiguration"])
        live = HostedModelConfiguration.load(Path(selected), REPOSITORY_ROOT)
        expected = dict(candidate.model_configuration.raw)
        self.assertEqual(expected["timeoutSeconds"], 30)  # historical benchmark remains frozen
        expected["timeoutSeconds"] = 60
        self.assertEqual(dict(live.raw), expected)
        self.assertEqual(live.system_prompt, candidate.model_configuration.system_prompt)

    def test_example_environment_does_not_restore_the_old_timeout(self):
        example = subprocess.run(
            ["/bin/bash", "-c", '. "$1"; printf "%s" "${CHESS_TUTOR_COACHING_MODEL_CONFIG-}"',
             "example-env", str(REPOSITORY_ROOT / ".env.example")],
            env={}, capture_output=True, text=True, check=True,
        )
        if example.stdout:
            self.env["CHESS_TUTOR_COACHING_MODEL_CONFIG"] = example.stdout
        status, output, commands = self._launch_and_stop()
        self.assertEqual(130, status, output)
        selected = next(line.split("=", 1)[1] for line in commands.splitlines()
                        if line.startswith("server-model-config="))
        live = HostedModelConfiguration.load(Path(selected), REPOSITORY_ROOT)
        self.assertEqual(live.timeout_seconds, 60)

    def test_opens_legacy_simulator_without_trying_device_hub(self):
        returncode, output, command_log = self._launch_and_stop()

        self.assertEqual(returncode, 130, output)
        self.assertIn("ChessTutor is ready", output)
        self.assertEqual(
            [line for line in command_log.splitlines() if line.startswith("open ")],
            ["open -a Simulator"],
        )

    def test_opens_device_hub_when_legacy_simulator_is_unavailable(self):
        self.env["FAKE_SIMULATOR_OPEN_FAILS"] = "1"

        returncode, output, command_log = self._launch_and_stop()

        self.assertEqual(returncode, 130, output)
        self.assertIn("ChessTutor is ready", output)
        self.assertEqual(
            [line for line in command_log.splitlines() if line.startswith("open ")],
            ["open -a Simulator", "open -b com.apple.dt.Devices"],
        )
        self.assertIn("simctl bootstatus AA821CF0 -b", command_log)
        self.assertIn("simctl install AA821CF0", command_log)
        self.assertIn("server-stopped", command_log)

    def test_stops_before_server_or_build_when_neither_frontend_opens(self):
        self.env["FAKE_SIMULATOR_OPEN_FAILS"] = "1"
        self.env["FAKE_DEVICE_HUB_OPEN_FAILS"] = "1"

        result = subprocess.run(
            [str(LAUNCHER)],
            cwd=REPOSITORY_ROOT,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
        )

        output = result.stdout + result.stderr
        command_log = self.command_log.read_text()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Could not open Simulator or Device Hub", output)
        self.assertNotIn("ChessTutor is ready", output)
        self.assertEqual(
            [line for line in command_log.splitlines() if line.startswith("open ")],
            ["open -a Simulator", "open -b com.apple.dt.Devices"],
        )
        self.assertNotIn("server-start", command_log)
        self.assertNotIn("xcodebuild", command_log)
        self.assertNotIn("simctl install", command_log)
        self.assertNotIn("simctl launch", command_log)

    def _launch_and_stop(self, *arguments):
        process = subprocess.Popen(
            [str(LAUNCHER), *arguments],
            cwd=REPOSITORY_ROOT,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        observed_lines = []
        assert process.stdout is not None
        for _ in range(80):
            line = process.stdout.readline()
            if line:
                observed_lines.append(line)
            if "ChessTutor is ready" in line:
                break
            if process.poll() is not None:
                break
        else:
            self.fail("launcher never reported readiness")

        process.send_signal(signal.SIGINT)
        remaining_output, _ = process.communicate(timeout=10)
        combined_output = "".join(observed_lines) + remaining_output
        command_log = self.command_log.read_text() if self.command_log.exists() else ""

        return process.returncode, combined_output, command_log

    def test_reports_actionable_error_when_keychain_item_is_missing(self):
        self._write_executable(
            "security",
            """
            #!/bin/bash
            exit 44
            """,
        )

        result = subprocess.run(
            [str(LAUNCHER)],
            cwd=REPOSITORY_ROOT,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
        )

        combined_output = result.stdout + result.stderr
        command_log = self.command_log.read_text() if self.command_log.exists() else ""
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ChessTutor-CoachingEval-OpenAI", combined_output)
        self.assertIn("Keychain", combined_output)
        self.assertNotIn("xcodebuild", command_log)

    def test_does_not_launch_app_when_spawned_server_exits_before_health_check(self):
        self.env["FAKE_SERVER_EXITS_IMMEDIATELY"] = "1"

        result = subprocess.run(
            [str(LAUNCHER)],
            cwd=REPOSITORY_ROOT,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
        )

        combined_output = result.stdout + result.stderr
        command_log = self.command_log.read_text() if self.command_log.exists() else ""
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("server stopped before it became ready", combined_output)
        self.assertNotIn("xcodebuild", command_log)
        self.assertNotIn("simctl install", command_log)

    def test_does_not_accept_health_from_listener_unowned_by_spawned_server(self):
        self.env["FAKE_SERVER_FAILS_AFTER_DELAY"] = "1"

        result = subprocess.run(
            [str(LAUNCHER)],
            cwd=REPOSITORY_ROOT,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
        )

        command_log = self.command_log.read_text() if self.command_log.exists() else ""
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("xcodebuild", command_log)
        self.assertNotIn("simctl install", command_log)

    def test_optional_simulator_name_selects_that_device(self):
        result = subprocess.Popen(
            [str(LAUNCHER), "ChessTutor Coaching Smoke"],
            cwd=REPOSITORY_ROOT,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        observed_lines = []
        assert result.stdout is not None
        for _ in range(80):
            line = result.stdout.readline()
            if line:
                observed_lines.append(line)
            if "ChessTutor is ready" in line or result.poll() is not None:
                break
        result.send_signal(signal.SIGINT)
        remaining_output, _ = result.communicate(timeout=10)
        combined_output = "".join(observed_lines) + remaining_output
        command_log = self.command_log.read_text() if self.command_log.exists() else ""

        self.assertEqual(result.returncode, 130, combined_output)
        self.assertIn("simctl install SMOKE123", command_log)

    def _install_successful_fakes(self):
        self._write_executable(
            "security",
            """
            #!/bin/bash
            printf '%s\n' 'sk-private-key'
            """,
        )
        self._write_executable(
            "openssl",
            """
            #!/bin/bash
            printf '%s\n' 'local-token-secret'
            """,
        )
        self._write_executable(
            "python3",
            """
            #!/bin/bash
            if [ "${1:-}" = "-m" ] && [ "${2:-}" = "venv" ]; then
              printf '%s\n' 'venv-create' >> "$FAKE_COMMAND_LOG"
              mkdir -p "$3/bin"
              cp "$0" "$3/bin/python"
              exit 0
            fi
            if [ "${1:-}" = "-m" ] && [ "${2:-}" = "pip" ]; then
              printf '%s\n' 'dependency-install requirements.txt' >> "$FAKE_COMMAND_LOG"
              exit 0
            fi
            key_state=missing
            token_state=missing
            [ -n "${OPENAI_API_KEY:-}" ] && key_state=set
            [ -n "${CHESS_TUTOR_COACHING_ACCESS_TOKEN:-}" ] && token_state=set
            printf 'server-start key=%s token=%s\n' "$key_state" "$token_state" >> "$FAKE_COMMAND_LOG"
            printf 'server-command=%s\n' "$*" >> "$FAKE_COMMAND_LOG"
            printf 'server-model-config=%s\n' "${CHESS_TUTOR_COACHING_MODEL_CONFIG-unset}" >> "$FAKE_COMMAND_LOG"
            [ "${FAKE_SERVER_EXITS_IMMEDIATELY:-}" = "1" ] && exit 0
            [ "${FAKE_SERVER_FAILS_AFTER_DELAY:-}" = "1" ] && sleep 2 && exit 0
            trap 'printf "%s\n" server-stopped >> "$FAKE_COMMAND_LOG"; exit 0' TERM INT
            while true; do sleep 1; done
            """,
        )
        self._write_executable(
            "lsof",
            """
            #!/bin/bash
            [ "${FAKE_SERVER_FAILS_AFTER_DELAY:-}" = "1" ] && exit 1
            printf '%s\n' '12345'
            """,
        )
        self._write_executable(
            "curl",
            """
            #!/bin/bash
            printf '%s\n' '{"status":"ok"}'
            """,
        )
        self._write_executable(
            "xcrun",
            """
            #!/bin/bash
            if [ "$*" = "simctl list devices available -j" ]; then
              printf '%s\n' '{"devices":{"com.apple.CoreSimulator.SimRuntime.iOS-26-5":[{"name":"iPad (A16)","udid":"AA821CF0","state":"Shutdown","isAvailable":true},{"name":"ChessTutor Coaching Smoke","udid":"SMOKE123","state":"Booted","isAvailable":true}]}}'
              exit 0
            fi
            if [ "${1:-}" = "simctl" ] && [ "${2:-}" = "launch" ]; then
              base_state=missing
              token_state=missing
              extra_child_state=missing
              model_config_state=missing
              [ -n "${SIMCTL_CHILD_CHESS_TUTOR_COACHING_BASE_URL:-}" ] && base_state=set
              [ -n "${SIMCTL_CHILD_CHESS_TUTOR_COACHING_ACCESS_TOKEN:-}" ] && token_state=set
              [ -n "${SIMCTL_CHILD_UNRELATED_SECRET:-}" ] && extra_child_state=present
              [ -n "${SIMCTL_CHILD_CHESS_TUTOR_COACHING_MODEL_CONFIG:-}" ] && model_config_state=present
              printf '%s base-url=%s token=%s extra-child=%s model-config=%s\n' "$*" "$base_state" "$token_state" "$extra_child_state" "$model_config_state" >> "$FAKE_COMMAND_LOG"
              printf '%s\n' 'org.jasoncrawford.chesstutor: 12345'
              exit 0
            fi
            printf '%s\n' "$*" >> "$FAKE_COMMAND_LOG"
            """,
        )
        self._write_executable(
            "xcodebuild",
            """
            #!/bin/bash
            printf 'xcodebuild %s\n' "$*" >> "$FAKE_COMMAND_LOG"
            derived_data=''
            previous=''
            for argument in "$@"; do
              if [ "$previous" = "-derivedDataPath" ]; then
                derived_data="$argument"
                break
              fi
              previous="$argument"
            done
            mkdir -p "$derived_data/Build/Products/Debug-iphonesimulator/ChessTutor.app"
            """,
        )
        self._write_executable(
            "open",
            """
            #!/bin/bash
            printf 'open %s\n' "$*" >> "$FAKE_COMMAND_LOG"
            case "$*" in
              "-a Simulator")
                [ "${FAKE_SIMULATOR_OPEN_FAILS:-}" != "1" ]
                ;;
              "-b com.apple.dt.Devices")
                [ "${FAKE_DEVICE_HUB_OPEN_FAILS:-}" != "1" ]
                ;;
              *) exit 1 ;;
            esac
            """,
        )

    def _write_executable(self, name, body):
        path = self.fake_bin / name
        path.write_text(textwrap.dedent(body).lstrip())
        path.chmod(0o755)


if __name__ == "__main__":
    unittest.main()
