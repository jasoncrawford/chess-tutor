"""Check that the real judge detects retained coaching failures and accepts controls."""

import hashlib
import json
import os
from pathlib import Path

from CoachingServer.chess_native_compiler import compile_context, parse_neutral_request
from Tools.CoachingEval.benchmark.grader import absolute_payload
from Tools.CoachingEval.benchmark.judge_contract import (
    RUBRIC_DIMENSIONS, RUBRIC_FLAGS, absolute_schema, judge_call, validate_absolute,
)
from Tools.CoachingEval.chess_native_response import ChessNativeResponseContract
from Tools.CoachingEval.visual_response import VisualResponseContract


class JudgeSensitivity:
    @classmethod
    def verify(cls, result, controls_path, bindings, corpus):
        """A cached pass must contain every bound control grade, not just a green summary."""
        document, _, digest = cls.preflight(controls_path, corpus)
        controls = {row["id"]: row for row in document["cases"]}
        expected = {(key, rep) for key in controls for rep in range(1, 4)}
        rows = result.get("rows", [])
        if (result.get("schemaVersion") != "coaching-judge-sensitivity-result.v1"
                or result.get("passed") is not True or result.get("repetitions") != 3
                or any(result.get(k) != v for k, v in bindings.items())
                or result.get("controlsSHA256") != digest or result.get("corpusSHA256") != corpus.sha256
                or not isinstance(rows, list) or len(rows) != len(expected)):
            raise ValueError("Sensitivity evidence is failed or incompatible")
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Invalid sensitivity grade row")
            key = row.get("id"), row.get("repetition")
            if (type(key[1]) is not int or key not in expected or key in seen or row.get("passed") is not True
                    or not cls._matches(controls[key[0]], validate_absolute(row.get("grade")))):
                raise ValueError("Incomplete or mismatched sensitivity grades")
            seen.add(key)

    @classmethod
    def preflight(cls, controls_path, corpus):
        """Load the whole frozen control set and build exactly the payloads used by the live judge."""
        control_bytes = Path(controls_path).read_bytes()
        controls = json.loads(control_bytes)
        if (set(controls) != {"schemaVersion", "provenance", "cases"}
                or controls["schemaVersion"] != "coaching-judge-sensitivity.v1"
                or not controls["provenance"]
                or not isinstance(controls["cases"], list) or not controls["cases"]):
            raise ValueError("Invalid judge sensitivity controls")
        cases = controls["cases"]
        if len({row["id"] for row in cases}) != len(cases):
            raise ValueError("Duplicate sensitivity IDs")
        return controls, [cls._payload(row, corpus) for row in cases], hashlib.sha256(control_bytes).hexdigest()

    @classmethod
    def run(cls, controls_path, corpus, judge, client, prices, destination):
        destination = Path(destination)
        if destination.exists():
            raise FileExistsError("Refusing to overwrite judge sensitivity evidence")
        controls, payloads, digest = cls.preflight(controls_path, corpus)
        cases = controls["cases"]
        destination.mkdir(parents=True)
        rows = []
        for repetition in range(1, 4):
            for control, payload in zip(cases, payloads):
                output, metrics = judge_call(judge, client, payload, absolute_schema(), prices)
                grade = validate_absolute(output)
                passed = cls._matches(control, grade)
                row = dict(id=control["id"], repetition=repetition, passed=passed, grade=grade, metrics=metrics)
                with (destination / "rows.jsonl").open("a", encoding="utf-8") as file:
                    file.write(json.dumps(row, sort_keys=True) + "\n")
                    file.flush()
                    os.fsync(file.fileno())
                rows.append(row)
        result = dict(schemaVersion="coaching-judge-sensitivity-result.v1", passed=all(r["passed"] for r in rows),
                      controlsSHA256=digest, corpusSHA256=corpus.sha256,
                      judgeConfigurationSHA256=judge.sha256, judgePromptSHA256=judge.system_prompt_sha256,
                      repetitions=3, provenance=controls["provenance"], rows=rows)
        (destination / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        return result

    @staticmethod
    def _payload(row, corpus):
        if set(row) != {"id", "caseID", "source", "position", "candidateTurn", "scores", "flags"}:
            raise ValueError("Sensitivity fields do not match")
        turn = corpus.by_id().get(row["caseID"])
        if turn is None:
            raise ValueError("Unknown sensitivity case")
        if turn.split != "development":
            raise ValueError("Holdout cases cannot be used to tune judge sensitivity")
        request = turn.request
        interaction = request["interaction"]
        staged = interaction.get("tentativeMove")
        position = dict(id=turn.identifier, fen=request["position"]["fen"],
                        move=staged["canonicalMove"] if staged else None,
                        event=interaction["latestEvent"]["kind"])
        if row["position"] != position:
            raise ValueError("Sensitivity position changed; review the retained answer binding")
        if not row["scores"] or any(key not in RUBRIC_DIMENSIONS for key in row["scores"]):
            raise ValueError("Invalid sensitivity score expectations")
        for bounds in row["scores"].values():
            if (not bounds or not set(bounds) <= {"min", "max"}
                    or any(type(value) is not int or not 1 <= value <= 5 for value in bounds.values())
                    or bounds.get("min", 1) > bounds.get("max", 5)):
                raise ValueError("Invalid sensitivity score bounds")
        if any(key not in RUBRIC_FLAGS or type(value) is not bool for key, value in row["flags"].items()):
            raise ValueError("Invalid sensitivity flag expectations")
        compilation = compile_context(request, "tutor-v13")
        contract = (VisualResponseContract.from_request(parse_neutral_request(request)) if isinstance(row["candidateTurn"].get("message"), list)
                    else ChessNativeResponseContract.from_markdown(compilation.markdown))
        contract.parse_and_validate(json.dumps(row["candidateTurn"]))
        return absolute_payload(turn, dict(userPrompt=compilation.markdown, parsedTurn=row["candidateTurn"]))

    @staticmethod
    def _matches(control, grade):
        return all(bounds.get("min", 1) <= grade["scores"][key] <= bounds.get("max", 5)
                   for key, bounds in control["scores"].items()) and all(
                       grade["flags"][key] == value for key, value in control["flags"].items())
