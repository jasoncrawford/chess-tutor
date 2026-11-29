"""Mechanical visual diagnostics; no semantic quality claims or altered artifacts."""
import re

# Fixed native fixture targets, not a general chess rule or a runtime filter.
_DISCOVERY_TARGETS = {
    "p07-defended-piece-answer": "e6", "v07-defended-target": "e6",
    "v02-threat-1": "b1", "v02-threat-2": "b1", "v03-source-hint": "b1",
}


def message_text(turn):
    value = turn.get("message", "")
    return "".join(run["text"] for run in value) if isinstance(value, list) else value


class VisualMetrics:
    @staticmethod
    def pronoun_piece_links(turn):
        """Narrow clarity diagnostic, not a chess-validity rejection or rewrite."""
        runs = turn.get("message", [])
        if not isinstance(runs, list):
            return []
        return [run for run in runs if run.get("type") == "piece" and
                re.fullmatch(r"\W*(?:it|them|this|that|this one|that one)\W*", run["text"], re.IGNORECASE)]

    @staticmethod
    def missing_move_arrows(records, required_case_ids):
        """Explicit fixture acceptance, separate from semantic judge scores."""
        return [row["cellID"] for row in records if row["caseID"] in required_case_ids
                and not any(cue.get("type") == "move" for cue in (row.get("parsedTurn") or {}).get("visuals", []))]

    @staticmethod
    def summarize(records):
        result = {}
        for row in records:
            stats = result.setdefault(row["configurationID"], dict(visualResponseCount=0,
                mechanicallyInvalidCount=0, visualCapabilityUnavailableCount=0,
                linkedReferenceCount=0, arrowCount=0, coordinateMentionCount=0, pronounPieceLinkCount=0,
                protectedTargetCueCells=[], skippedFirstClueCells=[], draftRevisionModeChangedCells=[]))
            if not row.get("mechanicalValidation", {}).get("valid"):
                stats["mechanicallyInvalidCount"] += 1
                continue
            turn = row.get("parsedTurn") or {}
            stats["coordinateMentionCount"] += len(re.findall(r"\b[a-h][1-8]\b", message_text(turn)))
            if not isinstance(turn.get("message"), list):
                stats["visualCapabilityUnavailableCount"] += 1
                continue
            stats["visualResponseCount"] += 1
            stats["linkedReferenceCount"] += sum(run["type"] != "text" for run in turn["message"])
            stats["pronounPieceLinkCount"] += len(VisualMetrics.pronoun_piece_links(turn))
            stats["arrowCount"] += len(turn["visuals"])
            case = row.get("caseID")
            if target := _DISCOVERY_TARGETS.get(case):
                linked = any(run.get("square") == target for run in turn["message"])
                marked = any(target in (cue["from"], cue["to"]) for cue in turn["visuals"])
                if linked or marked:
                    # A reviewer distinguishes eliciting the capture from simply explaining it.
                    stats["protectedTargetCueCells"].append(row["cellID"])
            if case == "v03-source-hint" and turn["expects"] != "findEndangeredPiece":
                stats["skippedFirstClueCells"].append(row["cellID"])
            if case == "v05-draft-revision" and turn["expects"] != "chooseWhetherToPlay":
                stats["draftRevisionModeChangedCells"].append(row["cellID"])
        return result
