"""Stockfish-backed visual coaching at the family WSGI entrypoint."""

import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import tempfile
import time
import weakref
from concurrent.futures import ThreadPoolExecutor, TimeoutError as SearchTimeout
from dataclasses import replace
from threading import Lock

import chess.engine

from CoachingServer.http_app import create_environment_application
from CoachingServer.service import HostedCoachingServiceError
from CoachingServer.structured_logging import emit_event
from Tools.CoachingEval.benchmark.configuration import load_candidate
from Tools.CoachingEval.benchmark.engine_context import EngineContext
from Tools.CoachingEval.stockfish_evidence import StockfishEvidence


_ENGINE_DIRECTORY = Path(__file__).resolve().parent
_CANDIDATE = "Tools/CoachingEval/benchmark/configs/astra-judgment-interaction-v4-low.json"
_CANDIDATE_SHA256 = "ef765a5b8cf4d8baa49f3ebc6a879e629139b2167f2dbc16b51dc800fad22a1a"
_ENGINE_SECONDS = 8  # Leaves room for the 60s provider deadline inside the client's 70s timeout.


def create_family_application():
    root = Path(__file__).resolve().parents[1]
    candidate = load_candidate(root / _CANDIDATE, root)
    if candidate.sha256 != _CANDIDATE_SHA256:
        raise ValueError("Family candidate differs from the play-tested configuration")
    stockfish = _FamilyStockfish(_ENGINE_DIRECTORY)
    return create_environment_application(
        visual_configuration=candidate.model_configuration,
        visual_enricher=lambda request, compilation: enrich_grounded_turn(
            request, compilation, stockfish.search, candidate.engine_evidence),
    )


class _FamilyStockfish:
    """One bounded search at a time per worker. No live process survives a turn."""

    def __init__(self, directory):
        self.directory = directory
        self.lock = Lock()
        self.binary = None
        self.extracted = None

    def _verified_binary(self):
        if self.binary is not None:
            return self.binary
        source = self.directory / "bin/stockfish"
        expected = json.loads((self.directory / "stockfish-release.json").read_text())["binarySHA256"]
        # Vercel may strip executable bits. Never chmod the read-only deployment,
        # search PATH, or reuse another worker's predictable path in shared /tmp.
        path = source
        if not os.access(source, os.X_OK):
            if self.extracted is None:
                self.extracted = tempfile.TemporaryDirectory(prefix="chess-stockfish-")
                weakref.finalize(self, self.extracted.cleanup)
            path = Path(self.extracted.name) / "stockfish"
            shutil.copyfile(source, path)
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError("Packaged engine checksum mismatch")
        if path != source:
            path.chmod(0o500)
        self.binary = path, expected
        return self.binary

    def search(self, request):
        if not self.lock.acquire(blocking=False):
            raise HostedCoachingServiceError("providerUnavailable")
        try:
            deadline = time.monotonic() + _ENGINE_SECONDS
            path, digest = self._verified_binary()
            with chess.engine.SimpleEngine.popen_uci(str(path), timeout=_remaining(deadline), env={}) as engine:
                # SimpleEngine's own timeout doesn't apply to a node-only search.
                worker = ThreadPoolExecutor(max_workers=1)
                try:
                    return worker.submit(_analyze, engine, digest, request).result(timeout=_remaining(deadline))
                finally:
                    worker.shutdown(wait=False)
        except (OSError, ValueError, KeyError, SearchTimeout, chess.engine.EngineError) as error:
            emit_event("family_stockfish_failed", level=logging.WARNING, reason=type(error).__name__)
            raise HostedCoachingServiceError("providerUnavailable") from error
        finally:
            self.lock.release()


def _remaining(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise SearchTimeout()
    return remaining


def _analyze(engine, binary_sha256, request):
    if engine.id.get("name") != "Stockfish 18":
        raise chess.engine.EngineError("Unexpected engine version")
    analyzer = StockfishEvidence(engine, binary_sha256=binary_sha256, nodes=200_000)
    return analyzer.analyze(request), analyzer.metadata


def enrich_grounded_turn(request, compilation, search, policy):
    """Shared by the family host and preview: exactly one verified board or rule explanation."""
    board = StockfishEvidence.committed_board(request)
    side = chess.COLOR_NAMES[board.turn]
    if request["position"]["sideToMove"] != side or not _matches_pieces(board, request["pieces"]):
        raise ValueError("Committed position does not match the native board")
    draft = request["interaction"]["tentativeMove"]
    if draft:
        rule_fact = _verify_draft(request, board, draft, side)
        if rule_fact:
            return replace(compilation, markdown=compilation.markdown + rule_fact)
    analysis, metadata = search(request)
    if not 1 <= len(analysis["candidates"]) <= 3:
        raise HostedCoachingServiceError("providerUnavailable")
    return EngineContext.augment_analysis(compilation, analysis, metadata, policy=policy)


def _matches_pieces(board, pieces):
    actual = [(chess.square_name(s), chess.COLOR_NAMES[p.color], chess.piece_name(p.piece_type))
              for s, p in board.piece_map().items()]
    return sorted(actual) == sorted((p["square"], p["color"], p["kind"]) for p in pieces)


def _verify_draft(request, board, draft, side):
    move = chess.Move.from_uci(draft["canonicalMove"])
    if (not any(p["id"] == draft["sourcePieceReference"] and p["square"] == chess.square_name(move.from_square)
                for p in request["pieces"])
            or not board.is_pseudo_legal(move) or board.is_legal(move) != draft["isLegal"]):
        raise ValueError("Draft does not match the committed board")
    if not draft["isLegal"] and (not board.is_into_check(move)
                                or any(m["canonicalMove"] == move.uci() for m in request["legalMoves"])):
        raise ValueError("Draft is not a verified king-unsafe move")
    board.push(move)
    displayed = request["tentativePosition"]
    if displayed is not None and not _matches_pieces(board, displayed["pieces"]):
        raise ValueError("Draft does not match the native displayed board")
    if draft["isLegal"]:
        return None
    king = board.king(not board.turn)
    attackers = board.attackers(board.turn, king)
    if not attackers:
        raise ValueError("Could not verify a check against the mover")
    threats = ", ".join(f"the {chess.COLOR_NAMES[board.turn].title()} {chess.piece_name(board.piece_type_at(s))} "
                        f"on {chess.square_name(s)}" for s in attackers)
    return (f"\n\n## Board-verified king safety\nThe staged move {move.uci()} would leave the "
            f"{side.title()} king on {chess.square_name(king)} in check from {threats}. "
            "It cannot be played. There is no engine score or continuation for this illegal draft.\n")
