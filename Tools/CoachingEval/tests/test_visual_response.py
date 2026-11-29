import copy
import json
import unittest
from pathlib import Path

from Tools.CoachingEval.visual_response import VisualResponseContract
from Tools.CoachingEval.chess_native_response import ChessNativeResponseValidationError


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/visual-coaching-validation-v1.json"


class VisualResponseTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(FIXTURE.read_text())

    def test_shared_visual_contract_cases(self):
        for case in self.fixture["cases"]:
            with self.subTest(case=case["id"]):
                contract = VisualResponseContract.from_request(self.fixture["requests"][case["context"]])
                payload = json.dumps(case["turn"])
                if case["valid"]:
                    self.assertEqual(case["turn"], contract.parse_and_validate(payload))
                else:
                    with self.assertRaises(ChessNativeResponseValidationError):
                        contract.parse_and_validate(payload)

    def test_plain_text_is_joined_without_losing_spaces_or_punctuation(self):
        case = next(c for c in self.fixture["cases"] if c["id"] == "linked-threat")
        self.assertEqual("This rook attacks your knight. Where could it go?",
                         VisualResponseContract.plain_text(case["turn"]))

    def deliver(self, context, turn):
        return VisualResponseContract.from_request(
            self.fixture["requests"][context], delivery_policy="visual-interaction-v1"
        ).parse_and_validate(json.dumps(turn))

    def test_only_ordinary_discovery_help_flattens_the_source_clue(self):
        for expects, square, label in (("findEndangeredPiece", "b8", "this rook"),
                                       ("findSafeCapture", "b1", "your knight")):
            with self.subTest(expects=expects):
                runs = [{"type": "text", "text": "Look at "},
                        {"type": "piece", "square": square, "text": label},
                        {"type": "text", "text": ". What can it take?"}]
                turn = dict(message=runs, actions=["hint"], visuals=[], expects=expects)
                delivered = self.deliver("normal", turn)
                self.assertEqual(dict(turn, message=[runs[0], {"type": "text", "text": label}, runs[2]]),
                                 delivered)
                self.assertEqual(turn, self.deliver("hint", turn))
                strict = VisualResponseContract.from_request(self.fixture["requests"]["normal"])
                self.assertEqual(delivered, strict.parse_and_validate(json.dumps(delivered)))
                with self.assertRaises(ChessNativeResponseValidationError):
                    strict.parse_and_validate(json.dumps(turn))

    def test_interaction_policy_cannot_hide_answer_links_or_other_invalid_output(self):
        clue = dict(type="piece", square="b8", text="the black rook")
        turn = dict(message=[clue], actions=["hint"], visuals=[], expects="findEndangeredPiece")
        changes = [
            {"message": [dict(clue, square="b1")]},  # endangered answer
            {"expects": "findSafeCapture"},  # capture answer
            {"message": [clue, dict(clue, square="b1")]},
            {"message": [dict(clue, square="h6")]},  # empty
            {"message": [dict(clue, square="z8")]},
            {"message": [dict(clue, type="square")]},
            {"message": [dict(clue, hidden=True)]},
            {"message": [dict(clue, text=" ")]},
            {"message": [clue, clue]},  # even Hint permits only one source
            {"message": [clue] * 3},
            {"visuals": [{"type": "attack", "from": "b8", "to": "b1"}]},
            {"visuals": [{"type": "move", "from": "b1", "to": "c7"}]},
            {"actions": ["playMove"]},
            {"message": [dict(clue, text="Nc3")]},
        ]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ChessNativeResponseValidationError):
                self.deliver("normal", dict(turn, **change))

    def test_stage_move_keeps_draft_controls_only_with_a_different_legal_move_arrow(self):
        arrow = {"type": "move", "from": "b1", "to": "c3"}
        turn = dict(message=[{"type": "text", "text": "Try your knight toward the middle."}],
                    actions=["hint"], visuals=[arrow], expects="stageMove")
        self.assertEqual(dict(turn, expects="chooseWhetherToPlay"), self.deliver("staged", turn))
        self.assertEqual(turn, self.deliver("normal", turn))
        for changes in ({"expects": "judgeMoveSafety"}, {"visuals": []},
                        {"visuals": [dict(arrow, to="a3")]},
                        {"expects": "findEndangeredPiece", "visuals": []}):
            with self.subTest(changes=changes):
                unchanged = dict(turn, **changes)
                self.assertEqual(unchanged, self.deliver("staged", unchanged))
        for changes in ({"visuals": [dict(arrow, to="c7")]},
                        {"expects": "findSafeCapture"},
                        {"actions": ["other"]}):
            with self.subTest(changes=changes), self.assertRaises(ChessNativeResponseValidationError):
                self.deliver("staged", dict(turn, **changes))

    def test_duplicate_keys_and_invalid_unicode_are_rejected(self):
        contract = VisualResponseContract.from_request(self.fixture["requests"]["normal"])
        for raw in ('{"message":[],"message":[]}',
                    '{"message":[{"type":"text","text":"a","text":"b"}],"actions":[],"visuals":[],"expects":"stageMove"}',
                    '{"message":[{"type":"text","text":"\\ud800"}],"actions":[],"visuals":[],"expects":"stageMove"}'):
            with self.subTest(raw=raw), self.assertRaises(ChessNativeResponseValidationError):
                contract.parse_and_validate(raw)

    def test_missing_displayed_facts_fail_closed_for_staged_piece_links(self):
        request = copy.deepcopy(self.fixture["requests"]["staged"])
        del request["tentativePosition"]
        contract = VisualResponseContract.from_request(request)
        turn = next(c["turn"] for c in self.fixture["cases"] if c["id"] == "staged-old-origin")
        with self.assertRaises(ChessNativeResponseValidationError):
            contract.parse_and_validate(json.dumps(turn))

    def test_schema_and_validation_accept_the_same_well_shaped_cases(self):
        # Strict schema must constrain shape without enumerating every chess fact.
        contract = VisualResponseContract.from_request(self.fixture["requests"]["normal"])
        schema = contract.json_schema()
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual({"message", "actions", "visuals", "expects"}, set(schema["required"]))
        variants = schema["properties"]["message"]["items"]["anyOf"]
        self.assertEqual({"text", "piece", "square"}, {v["properties"]["type"]["enum"][0] for v in variants})
        self.assertTrue(all(not v["additionalProperties"] for v in variants))
