"""Explicit loopback-only play-test of a pinned, engine-grounded v4 candidate."""

import argparse
from concurrent.futures import ThreadPoolExecutor, TimeoutError as SearchTimeout
import hashlib
import logging
from pathlib import Path
from threading import Lock

import chess.engine

from CoachingServer.family_grounded import enrich_grounded_turn
from CoachingServer.http_app import create_environment_application
from CoachingServer.service import HostedCoachingServiceError
from CoachingServer.structured_logging import configure_application_logging, emit_event
from Tools.CoachingEval.benchmark.configuration import load_candidate
from Tools.CoachingEval.stockfish_evidence import StockfishEvidence


_SEARCH_SECONDS = 8  # Leaves transport headroom under the iPad's 70s deadline and the model's 60s.


def create_preview_application(candidate, engine, *, binary_sha256):
    if (candidate.engine_evidence != "stockfish-board-facts-v1" or
            candidate.model_configuration.response_contract != "chess-native-v14"):
        raise ValueError("Preview requires a native v4 candidate with Stockfish board facts")
    if engine.id["name"] != "Stockfish 18":
        raise ValueError("Preview requires Stockfish 18, as used by the benchmark")
    analyzer = StockfishEvidence(engine, binary_sha256=binary_sha256, nodes=200_000)
    engine_lock = Lock()
    unavailable = False

    def search(request):
        nonlocal unavailable
        # A request's hash clears and both searches must stay together. Never queue stale turns.
        if not engine_lock.acquire(blocking=False):
            raise HostedCoachingServiceError("providerUnavailable")
        try:
            if unavailable:
                raise HostedCoachingServiceError("providerUnavailable")
            # SimpleEngine's built-in timeout does not cover a node-only search.
            worker = ThreadPoolExecutor(max_workers=1)
            try:
                analysis = worker.submit(analyzer.analyze, request).result(timeout=_SEARCH_SECONDS)
            finally:
                worker.shutdown(wait=False)
            if not 1 <= len(analysis["candidates"]) <= 3:
                raise chess.engine.EngineError("Stockfish returned no usable multiPV evidence")
            return analysis, analyzer.metadata
        except (chess.engine.EngineError, OSError, SearchTimeout) as error:
            unavailable = True
            engine.close()  # Interrupt an outstanding UCI call. Restart the preview to recover.
            emit_event("preview_stockfish_failed", level=logging.WARNING, reason=type(error).__name__)
            raise HostedCoachingServiceError("providerUnavailable") from error
        finally:
            engine_lock.release()

    return create_environment_application(
        visual_configuration=candidate.model_configuration,
        visual_enricher=lambda request, compilation: enrich_grounded_turn(
            request, compilation, search, candidate.engine_evidence),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--engine", required=True, type=Path)
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    candidate = load_candidate(args.candidate, Path(__file__).resolve().parents[2])
    configure_application_logging(suppress_werkzeug=True)
    engine_path = args.engine.resolve()
    binary_sha256 = hashlib.sha256(engine_path.read_bytes()).hexdigest()
    # Stockfish needs neither the provider key nor the loopback bearer token.
    with chess.engine.SimpleEngine.popen_uci(str(engine_path), timeout=15, env={}) as engine:
        app = create_preview_application(candidate, engine, binary_sha256=binary_sha256)
        print(f"Preview: {candidate.identifier} ({candidate.sha256}); {engine.id['name']} ({binary_sha256}).", flush=True)
        app.run(host="127.0.0.1", port=args.port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
