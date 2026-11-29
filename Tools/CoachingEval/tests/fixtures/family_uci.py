"""Stand-in for only the external UCI binary. A test writes the shebang and paths."""
import json
import os
from pathlib import Path
import sys
import time


def record(value):
    with Path(LOG_PATH).open("a") as stream:
        print(json.dumps(value), file=stream)


record({"pid": os.getpid(), "hasSecrets": bool({"OPENAI_API_KEY", "CHESS_TUTOR_COACHING_ACCESS_TOKEN"} & os.environ.keys()),
        "executable": sys.argv[0]})
for line in sys.stdin:
    command = line.strip()
    record(command)
    if command == "uci":
        print("id name Stockfish 18")
        print("option name Threads type spin default 1 min 1 max 4")
        print("option name Hash type spin default 16 min 1 max 256")
        print("option name MultiPV type spin default 1 min 1 max 8")
        print("option name Clear Hash type button")
        print("uciok", flush=True)
    elif command == "isready":
        print("readyok", flush=True)
    elif command.startswith("go"):
        if Path(STALL_PATH).exists():
            time.sleep(30)
        pv = "b1a3 e8f7 a3b5 b8a8 b5d6" if "searchmoves b1a3" in command else "b1c3"
        print("info depth 12 multipv 1 score cp 25 nodes 200000 pv " + pv)
        print("bestmove " + pv.split()[0], flush=True)
