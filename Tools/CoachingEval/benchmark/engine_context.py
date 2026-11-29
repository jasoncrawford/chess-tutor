"""Bind frozen, locally generated engine evidence to the exact benchmark inputs."""

import hashlib
import json
import math
from dataclasses import replace
from pathlib import Path

import chess


class EngineContext:
    def __init__(self, path, corpus):
        data = Path(path).read_bytes()
        raw = json.loads(data)
        self.sha256 = hashlib.sha256(data).hexdigest()
        self.corpus_sha256 = corpus.sha256
        if raw.get("schemaVersion") != "coaching-engine-evidence.v1" or raw.get("corpusSHA256") != corpus.sha256:
            raise ValueError("Engine evidence corpus binding changed")
        entries = raw["entries"]
        self._entries = {entry["caseID"]: entry for entry in entries}
        if len(self._entries) != len(entries) or set(self._entries) != {turn.identifier for turn in corpus.turns}:
            raise ValueError("Engine evidence must cover exactly this corpus")
        self.metadata = raw["metadata"]
        for turn in corpus.turns:
            entry = self._entries[turn.identifier]
            sha = hashlib.sha256(json.dumps(turn.request, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
            analysis = entry["analysis"]
            draft = (turn.request["interaction"].get("tentativeMove") or {}).get("canonicalMove")
            side = "white" if turn.request["position"]["fen"].split()[1] == "w" else "black"
            elapsed = analysis["analysisMilliseconds"]
            if (entry["requestSHA256"] != sha or analysis["positionFEN"] != turn.request["position"]["fen"]
                    or analysis["draft"] != draft or analysis["sideToMove"] != side
                    or type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0
                    or not 1 <= len(analysis["candidates"]) <= 3):
                raise ValueError("Engine evidence request/position binding changed")
            proposed = analysis["proposed"]
            if (draft is None) != (proposed is None) or (draft and proposed["move"] != draft):
                raise ValueError("Engine evidence proposed move differs from the child's draft")
            board = chess.Board(analysis["positionFEN"])
            for line in analysis["candidates"] + ([proposed] if proposed else []):
                self._validate_line(board, line)

    @staticmethod
    def validate_assignment(candidates, context):
        for candidate in candidates:
            required = candidate.engine_evidence != "none"
            if required != (context is not None):
                raise ValueError("Candidate engine evidence policy does not match the supplied experiment treatment")
        if context is not None and not context.metadata["engine"].startswith("Stockfish "):
            raise ValueError("Candidate requires Stockfish engine evidence")

    @classmethod
    def _validate_line(cls, board, line):
        moves = line["line"]
        if not isinstance(moves, list) or not 1 <= len(moves) <= 5 or line["move"] != moves[0]:
            raise ValueError("Engine move label and continuation disagree")
        position, notation = board.copy(), []
        for canonical in moves:
            move = chess.Move.from_uci(canonical)
            if move not in position.legal_moves:
                raise ValueError("Engine evidence contains an illegal continuation")
            notation.append(position.san(move))
            position.push(move)
        if notation != line["notation"]:
            raise ValueError("Engine notation and continuation disagree")
        cls._line("validation", line)

    def augment(self, turn, compilation, *, policy="stockfish"):
        return self.augment_analysis(compilation, self._entries[turn.identifier]["analysis"],
                                     self.metadata, policy=policy)

    @classmethod
    def augment_analysis(cls, compilation, analysis, metadata, *, policy):
        text = ["", "## Optional engine cross-check",
                f"{metadata['engine']}; {metadata['nodesPerSearch']} nodes per search, 1 thread. Scores favor {analysis['sideToMove']} when positive.",
                "Scores are approximate pawn units, not a child's win probability. Small differences are not reasons to reject a sound move. Sample continuations are not forced; verify any explanation on the board."]
        for index, line in enumerate(analysis["candidates"], 1):
            text.append(cls._line(f"Candidate {index}", line))
        if analysis["proposed"]:
            text.append(cls._line("Child's proposed move (searched from the same original position)", analysis["proposed"]))
            if policy == "stockfish-board-facts-v1":
                facts = cls._board_facts(analysis)
                if facts:
                    text.extend(["", "Board-verified details (only if useful to the child):", *facts])
        return replace(compilation, markdown=compilation.markdown + "\n".join(text) + "\n")

    @staticmethod
    def _board_facts(analysis):
        def piece_name(piece):
            return f"{chess.COLOR_NAMES[piece.color].title()} {chess.piece_name(piece.piece_type)}"

        board = chess.Board(analysis["positionFEN"])
        best = board.parse_uci(analysis["candidates"][0]["move"])
        draft = analysis["proposed"]["line"]
        facts = []
        if best.uci() != draft[0]:
            after = board.copy(stack=False)
            after.push(best)
            consequence = []
            if board.is_capture(best):
                square = (chess.square(chess.square_file(best.to_square), chess.square_rank(best.from_square))
                          if board.is_en_passant(best) else best.to_square)
                consequence.append(f"captures {piece_name(board.piece_at(square))} on {chess.square_name(square)}")
            if after.is_checkmate():
                consequence.append("gives checkmate")
            else:
                targets = [f"{piece_name(p)} on {chess.square_name(s)}" for s in after.attacks(best.to_square)
                           if (p := after.piece_at(s)) and p.color == after.turn and p.piece_type != chess.PAWN]
                if len(targets) >= 2:
                    consequence.append("geometrically attacks " + ", ".join(targets) + " (not guaranteed captures)")
            if consequence:
                facts.append(f"From the original position, {board.san(best)} " + "; ".join(consequence) + ".")

        board.push_uci(draft[0])  # This, not the root or the end of the line, is what the child sees.
        origins = {s: s for s in board.piece_map()}
        for canonical in draft[1:]:
            move = board.parse_uci(canonical)
            before = board.piece_map()
            origin = origins.get(move.from_square)
            notation = board.san(move)
            board.push(move)
            # Drop captured, promoted or displaced pieces. This also invalidates a castling
            # rook's old anchor; omit an uncertain link rather than guessing its identity.
            origins = {s: o for s, o in origins.items() if board.piece_at(s) == before.get(s)}
            if origin is not None and not move.promotion:
                origins[move.to_square] = origin
            for square in board.checkers():
                if square in origins:
                    status = "checkmate" if board.is_checkmate() else "check"
                    facts.append(f"In the draft's sample line, {notation} is {status} by the "
                                 f"{piece_name(board.piece_at(square))} displayed on {chess.square_name(origins[square])}.")
        return facts

    def analysis_milliseconds(self, case_id):
        return self._entries[case_id]["analysis"]["analysisMilliseconds"]

    @staticmethod
    def _line(label, line):
        score = line["score"]
        if set(score) == {"centipawns"} and type(score["centipawns"]) is int:
            value = f"{score['centipawns'] / 100:+.2f}"
        elif set(score) == {"mate"} and type(score["mate"]) is int:
            mate = score["mate"]
            value = f"can mate in {mate}" if mate > 0 else f"opponent can mate in {abs(mate)}"
        else:
            raise ValueError("Invalid engine score")
        bound = line.get("bound", "exact")
        if bound not in ("exact", "lower", "upper"):
            raise ValueError("Invalid engine score bound")
        if bound != "exact":
            value += f" ({bound} bound, not an exact score)"
        notation = line["notation"]
        if not isinstance(notation, list) or not 1 <= len(notation) <= 5:
            raise ValueError("Engine continuation exceeds its bound")
        return f"{label}: {line['move']}, {value}; sample {' '.join(notation)}; depth {line['depth']}."
