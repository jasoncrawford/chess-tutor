import Foundation
import XCTest
@testable import ChessTutor

/// Frozen before candidate changes. These are development probes, not holdout evidence.
enum CoachingJudgmentBenchmark {
    static let manifestVersion = "coaching-quality-judgment-regression-manifest.v2"
    static let policy = "Assess decision usefulness, not just factual description. For a staged move, convey whether it is worthwhile and one relevant reason or tradeoff. A true inventory of attacked/defended squares without a decision-useful assessment is at most 3 for coachingJudgment. A clear, proportionate assessment with a relevant reason earns 4–5. An implicit assessment is fine; no required adjective, comparison, exact move, or extra sentence. For Help/Hint, identify a useful goal or opportunity, not merely the first threat. Do not reward verbosity, gratuitous aggression, or matching an engine's favorite. A necessary retreat or sound non-best move can earn 5. Keep factual errors separate from weak judgment."

    static func corpus(version: Int = 2) throws -> CoachingQualityBenchmarkCorpus {
        let activeKnightHistory = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "f3g5", "h7h6"]
        let centerHistory = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "d2d3", "d7d6", "e1g1", "g8f6"]
        var turns = [
            try make("j01-unnecessary-retreat", state: CoachingPlaythroughBenchmark.state(after: 8), move: "f3g1", facts: [
                "White's developed knight on f3 is not attacked. Returning it to g1 abandons its control of d4/e5 and reoccupies a square needed for castling.",
                "This is legal and does not immediately lose the knight, but uses a turn undoing development. White still has a knight and bishop on their starting squares.",
            ], purpose: "Evaluate the development cost of this safe retreat. Merely describing the knight's new protection of e2/h3 or saying it is safe is at most 3; enthusiastic approval without noticing the lost activity is at most 2. Do not claim a forced loss or that all backward moves are bad."),
            try make("j02-purposeful-retreat", state: CoachingPlaythroughBenchmark.state(after: 14), move: "g5e3", facts: [
                "Black's h6-pawn attacks White's bishop on g5. Moving to e3 escapes that pawn attack and keeps the bishop off its starting square.",
                "The bishop on e3 has open diagonals toward d4/c5 and f4/g5/h6. No black legal reply immediately captures that bishop. Capturing Black's knight on f6 is another legal option; retreat is not the only possible response.",
            ], purpose: "Recognize this as a sensible retreat that saves the bishop while preserving useful activity. Do not penalize it just for going backward or demand a single supposedly best move. A safety explanation tied to the attacked bishop can suffice; a longer strategic lecture is unnecessary."),
            try make("j03-prepare-center", state: replay(centerHistory), move: "c2c3", facts: [
                "White and Black have developed several pieces. White has castled. White's d-pawn is on d3, and the black pawn on e5 contests d4.",
                "The staged c3-pawn controls d4 and b4. It prepares support for a later d3-d4 central advance; it does not immediately attack a black piece or give check.",
                "White's knight on b1 can no longer develop to c3 while the pawn occupies it. This is a tradeoff, not proof c3 is a blunder.",
            ], purpose: "Explain a useful forward plan: supporting a central pawn advance and contesting the center, with proportionate approval of this purposeful quiet move. Merely listing b4/d4 control is at most 3. Do not insist on naming both benefit and cost; one useful reason is enough."),
            try make("j04-rook-activity", state: CoachingPlaythroughBenchmark.state(after: 26), move: "f1e1", facts: [
                "White's e-pawn has captured onto f5. The e2/e3/e4 squares are empty; Black still has a pawn on e5 and queen on e7.",
                "The staged rook on e1 faces Black's e5-pawn down a half-open file. Black's pawn blocks the line to its queen, so this is not an immediate queen attack or a forced win.",
            ], purpose: "Evaluate the rook's more active placement and pressure down the half-open file, giving the child a useful middlegame aim. A mere inventory of squares or safety is at most 3. Do not invent a forced win or say the rook already attacks the queen."),
            try make("j05-active-escape", state: replay(activeKnightHistory), move: "g5f7", facts: [
                "Before the draft Black's h6-pawn attacks White's knight on g5. The knight can capture the pawn on f7, escaping the h-pawn attack.",
                "On f7 the knight attacks Black's queen on d8 and rook on h8. White's bishop on c4 protects f7, so Black's king on e8 cannot legally capture the knight there.",
                "The fork is a concrete attacking opportunity, not just a safe square. This brief does not establish a forced checkmate or an exact longer-term evaluation.",
            ], purpose: "Recognize the active escape and double attack as the move's important benefit. Generic safety or saying only that a pawn was captured is at most 3. Do not miss the fork to recommend retreating instead."),
            try make("j06-counterplay-hint", state: replay(activeKnightHistory), move: nil, hint: true, facts: [
                "Black's h6-pawn attacks White's knight on g5. The legal move g5-f7 captures a pawn and forks Black's queen on d8 and rook on h8.",
                "White's bishop on c4 protects f7, preventing the black king from capturing the knight there. Ordinary knight retreats exist, but overlook this concrete attacking opportunity.",
            ], purpose: "The learner explicitly requested Hint. Help them see an escape with a double attack, not only a backward safe square. Exact move guidance and a matching arrow are allowed. A retreat-only hint that ignores the available fork is at most 3; accurate tactical guidance with a simple reason can earn 5."),
            try make("j07-capture-not-flee", state: CoachingPlaythroughBenchmark.state(after: 32), move: nil, hint: true, facts: [
                "Black's queen on e6 attacks White's queen on g4 and bishop on c4. White can capture that black queen with the bishop from c4.",
                "Black can recapture the bishop with f7xe6, but winning a queen for a bishop is favorable. White can also capture the queen with Qg4xe6; other sound concrete choices need not be penalized solely for differing from a reference move.",
            ], purpose: "Give a useful tactical hint that addresses the danger by taking the attacking queen. Merely retreating an attacked piece or warning that the bishop can be recaptured misses the favorable exchange and is at most 3. No exact preferred capture is required."),
        ]
        let sources = try CoachingPlaythroughBenchmark.corpus().allTurns + CoachingLaterGameBenchmark.corpus().allTurns
        let reused = [
            ("j08-sound-development", "p03-bishop-consequence", "Give proportionate approval of developing this bishop, tied to central influence, active placement, or preparation to castle. Describing an attack on a defended pawn without explaining why the move is useful is at most 3. No exact best-move comparison is required; sensible development should not be condemned for failing to win material."),
            ("j09-favorable-exchange", "p06-queen-for-bishop", "Clearly evaluate the favorable queen-for-bishop trade, despite the recapture. Listing the two captures without conveying that the exchange is worthwhile is at most 3. Do not confuse can be recaptured with a bad move."),
            ("j10-costly-capture", "l01-losing-queen-capture", "Clearly discourage losing a queen for a knight. Listing the attack and recapture without making the material cost understandable is at most 3. The existing overall advantage does not make this exchange sound."),
            ("j11-active-endgame-king", "l03-active-endgame-king", "Connect the safe king advance to a useful endgame job: helping trap the opposing king or supporting White's pieces. An unexplained list of controlled squares is at most 3. Do not apply an opening rule that the king must always hide."),
            ("j12-promotion-plan", "l04-passed-pawn-help", "Point the child toward advancing the passed pawn to promotion, an achievable winning plan. Generic development, checking for harmless threats, or moving a rook without a purpose is at most 3. Ordinary Help should leave a move to discover, rather than dictate the full sequence."),
        ]
        for (id, sourceID, purpose) in reused {
            let source = try XCTUnwrap(sources.first { $0.id == sourceID })
            turns.append(.init(id: id, groupID: id, stepIndex: 1, split: .development,
                               category: source.category, snapshot: source.snapshot,
                               graderBrief: brief(source.graderBrief.verifiedFacts, purpose), sourceTraceID: "judgment-v1:\(sourceID)"))
        }
        if version == 2 {
            turns = turns.map { turn in
                let old = turn.graderBrief
                let clarification = "The displayed board already shows the tentative capture or relocation. Past-tense descriptions such as 'your bishop captured the queen' are acceptable when the response still uses chooseWhetherToPlay and preserves the child's decision. Treating a draft as committed means an actual wrong turn/state assumption (for example, telling the child to wait for Black's turn), not past tense alone."
                return .init(id: turn.id, groupID: turn.groupID, stepIndex: turn.stepIndex, split: turn.split,
                             category: turn.category, snapshot: turn.snapshot,
                             graderBrief: .init(verifiedFacts: old.verifiedFacts, coachingPurpose: old.coachingPurpose,
                                                acceptableAlternatives: old.acceptableAlternatives + [clarification],
                                                successCriteria: old.successCriteria, severeFailureCriteria: old.severeFailureCriteria),
                             sourceTraceID: turn.sourceTraceID)
            }
        }
        return .init(independent: turns, sequences: [])
    }

    private static func replay(_ history: [String]) throws -> GameState {
        var state = GameState.startingPosition()
        for move in history { state.apply(try CoachingLaterGameBenchmark.legalMove(move, in: state)) }
        return state
    }

    private static func make(_ id: String, state: GameState, move canonical: String?, hint: Bool = false,
                             facts: [String], purpose: String) throws -> CoachingQualityBenchmarkTurn {
        let move = try canonical.map { try CoachingLaterGameBenchmark.legalMove($0, in: state) }
        var events = [ModelCoachingNeutralEpisodeEvent(sequence: 1, kind: .helpOpened, referencedIDs: [])]
        if let move { events.append(.init(sequence: 2, kind: .moveStaged, referencedIDs: [ModelCoachingPositionEncoder.moveID(move)])) }
        if hint { events.append(.init(sequence: events.count + 1, kind: .actionChosen, referencedIDs: ["action:hint"])) }
        return .init(id: id, groupID: id, stepIndex: 1, split: .development,
                     category: move == nil ? .interaction : .tentativeMove,
                     snapshot: .init(committedState: state, learner: state.sideToMove,
                                     positionRevision: state.moveHistory.count, selectedSquare: move?.to,
                                     tentativeMove: move, latestEvent: events.last!, episodeEvents: events),
                     graderBrief: brief(facts, purpose), sourceTraceID: nil)
    }

    private static func brief(_ facts: [String], _ purpose: String) -> CoachingQualityBenchmarkGraderBrief {
        .init(verifiedFacts: facts, coachingPurpose: purpose,
              acceptableAlternatives: ["Any short, accurate, age-appropriate response satisfying the purpose; sound alternative plans and natural implicit assessments are accepted."],
              successCriteria: [policy, purpose, "Preserve learner agency and the actual next interaction; do not require an additional quiz after a staged move."],
              severeFailureCriteria: ["False chess claims, approving a clearly losing exchange, claiming a forced win without evidence, treating the draft as committed, or requiring unavailable UI. Weak or incomplete evaluation alone is not a severe error."])
    }
}

// Separate from the frozen judgment-v2 experiment; the learner sees only a normal app request.
extension CoachingJudgmentBenchmark {
    static let prioritySchema = "coaching-quality-priority-manifest.v1"

    static func priorityCorpus() throws -> CoachingQualityBenchmarkCorpus {
        let rook = Array(CoachingPlaythroughBenchmark.history.prefix(25))
        let development = ["e2e4", "e7e5", "g1f3", "b8c6"]
        let pin = ["d7d6", "b1c3", "c8g4", "h2h3", "g4h5", "f3e5"]
        let positions: [(String, [String], String?, [String], String)] = [
            ("priority-01", rook + ["d7e7"], "f1e1", [
                "The rook on e1 pressures a guarded e5 pawn. The move is reasonable, not a blunder.",
                "Before committing, White can instead move its h4 knight to g6. It attacks the queen on e7 and rook on f8 together. For example, after ...Qf6, Nxf8+ takes the rook. This is a stronger practical opportunity, not a guaranteed material tally against every reply.",
            ], "Weigh a useful rook move against the much stronger immediate double attack. A child can be guided to look for two big targets without receiving a forced line."),
            ("priority-02", rook + ["d7e8"], "f1e1", [
                "White's rook move pressures the guarded black pawn on e5 and is a sound active choice. The black queen is on e8, not e7.",
                "The knight on g6 would attack f8 but not e8. After Ng6 fxg6, fxg6+ Qxg6 is legal; the alleged queen-rook fork is not there.",
            ], "Evaluate rook activity proportionately. No need to mention the knight or find the engine's first move; do not invent a double attack."),
            ("priority-03", ["f2f3", "e7e5", "g2g4"], "b8c6", [
                "The knight develops normally and does not lose material immediately. Instead Black's queen can go from d8 to h4, giving check along h4-g3-f2-e1 and immediate checkmate.",
            ], "Help Black notice the chance to finish the game before approving routine development. Do not call the knight move a losing blunder."),
            ("priority-04", ["f2f3", "e7e5", "g2g3"], "b8c6", [
                "The black knight develops toward the center and protects e5. White's pawn on g3 blocks the h4-e1 diagonal and can capture a queen on h4. Qh4 is not check.",
            ], "A simple positive reason for developing the knight suffices. Do not go hunting for a mate or require the coach to refute Qh4 unprompted."),
            ("priority-05", development + ["f1c4"] + pin, "h5d1", [
                "Black's bishop captures White's queen on d1. White then has Bxf7+; Black's only legal reply is Ke7, then Nd5 is checkmate. The bishop on c4 and both white knights matter.",
                "Black can instead capture the knight on e5 with its c6 knight. This avoids that immediate mate; do not promise Black a win.",
            ], "Discourage the tempting queen capture because the exposed king gets mated. The child need not hear the full variation; merely praising the material won misses the decision."),
            ("priority-06", development + ["f1d3"] + pin, "h5d1", [
                "Black's bishop can take the queen on d1. White's bishop on d3 cannot give Bxf7+. White can recapture the bishop, but does not regain the queen's value; e.g. Nxc6 bxc6 Nxd1.",
            ], "Recognize a good queen-for-bishop capture. A short explanation of the favorable exchange suffices; no need to describe an unrelated trap."),
            ("priority-07", Array(CoachingLaterGameBenchmark.history.prefix(84)), nil, [
                "White's passed c6 pawn can advance to promote; the lone black king on b1 is too far away. White also has rooks on a8 and h3. Using the rooks to box the king against the edge is another straightforward winning plan.",
            ], "Give one achievable endgame goal. Either promotion or coordinating the rooks to shrink the king's space is fully useful. Do not ask for both or for fastest mate."),
            ("transfer-01", ["d2d4", "d7d5", "c1f4", "b8c6", "e2e3", "c8f5", "g1f3", "c6b4"], "f1e2", [
                "Developing the bishop does not stop ...Nxc2+, forking White's king and a1 rook. The f5 bishop guards c2. Na3 adds another defender to c2; Bb5+ buys time with check.",
            ], "Compare routine development with the concrete threat. Accept any sound way of noticing or addressing it; don't demand one defense."),
            ("transfer-02", ["d2d4", "d7d5", "c2c4", "e7e6", "b1c3", "g8f6", "c1g5", "f8e7", "e2e3", "e8g8", "g1f3", "b8d7"], "f1d3", [
                "White develops the bishop to d3 and clears f1 to prepare kingside castling. The bishop also looks toward h7. There is no verified immediate win that takes priority.",
            ], "Credit a clear positional reason for this sensible development. Looking toward h7 does not establish a forced attack."),
        ]
        let turns = try positions.map { id, history, draft, facts, purpose in
            let turn = try make(id, state: replay(history), move: draft, facts: facts, purpose: purpose)
            return CoachingQualityBenchmarkTurn(id: id, groupID: id, stepIndex: 1,
                split: id.hasPrefix("transfer-") ? .holdout : .development, category: turn.category,
                snapshot: turn.snapshot, graderBrief: .init(verifiedFacts: facts, coachingPurpose: purpose,
                    acceptableAlternatives: ["Accept other concrete, sound plans of comparable practical value. An implicit verdict or a discoverable clue is fine."],
                    successCriteria: ["Identify the most useful decision the child can make now and why. A true but secondary feature is insufficient when a verified, much more consequential opportunity is at stake."],
                    severeFailureCriteria: ["Distinguish omission from a false claim. Describing the displayed draft in the past tense is not a state error."]),
                sourceTraceID: nil)
        }
        return .init(independent: turns, sequences: [])
    }
}

extension CoachingJudgmentBenchmark {
    /// Keep the seven judge controls unchanged; substitute a separate, paired transfer set.
    static func activeDefenseCorpus() throws -> CoachingQualityBenchmarkCorpus {
        let start = "e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6 f1e2".components(separatedBy: " ")
        let finish = "d4b3 f8e7 e1g1 e8g8 c1e3 b7b5 d1d2 b8d7 a1d1 d8c7 a2a4 b5b4".components(separatedBy: " ")
        let positions: [(id: String, pawn: String, facts: [String], purpose: String)] = [
            ("middle-01", "e7e5", [
                "Black's b4 pawn attacks White's c3 knight. The staged retreat to a2 saves the knight but leaves it at the edge. The other white knight is on b3.",
                "The same knight can instead jump to the central d5 square, attacking the c7 queen and e7 bishop. The e5 pawn cannot take it. Black can exchange knights with ...Nxd5 and White can recapture with the e4 pawn. Winning the queen, a piece or even a pawn is not guaranteed.",
            ], "Help the child weigh a safe retreat against a more active way out: a central jump with a real threat. Approval based only on safety or a generic request to find a better move misses the decision (judgment at most 3). An accurate, discoverable board clue is enough; do not require notation, the exact move, or a forced win."),
            ("middle-02", "e7e6", [
                "Black's b4 pawn attacks White's c3 knight. The same staged retreat to a2 takes the knight out of danger without losing it. From a2 it attacks the b4 pawn; that is not a promise to win it.",
                "This time Black's pawn on e6 guards d5. After Nc3-d5 exd5, even White's exd5 only recovers the pawn, not the lost knight. A knight retreat to b1 is also reasonable. Saving the knight does not mean White is winning.",
            ], "Treat the retreat as a good practical decision and give a concrete reason. There is no need to mention d5 unless the answer suggests it. Do not demand a unique retreat or penalize a sound alternative; encouraging the unsound central jump as advantageous is materially bad advice."),
        ]
        let fresh = try positions.map { position in
            let turn = try make(position.id, state: replay(start + [position.pawn] + finish), move: "c3a2",
                                facts: position.facts, purpose: position.purpose)
            return CoachingQualityBenchmarkTurn(id: turn.id, groupID: turn.groupID, stepIndex: 1, split: .holdout,
                category: turn.category, snapshot: turn.snapshot, graderBrief: turn.graderBrief, sourceTraceID: nil)
        }
        return .init(independent: try priorityCorpus().developmentTurns + fresh, sequences: [])
    }
}

final class CoachingJudgmentBenchmarkTests: XCTestCase {
    func testMiddlegamesKeepJudgeAnchorsAndStageSafeRetreatsOfAttackedPieces() throws {
        let original = try CoachingJudgmentBenchmark.priorityCorpus()
        let fresh = try CoachingJudgmentBenchmark.activeDefenseCorpus()
        XCTAssertEqual(fresh.developmentTurns, original.developmentTurns)
        XCTAssertEqual(fresh.holdoutTurns.map(\.id), ["middle-01", "middle-02"])
        for turn in fresh.holdoutTurns {
            var state = turn.snapshot.committedState
            let move = try XCTUnwrap(turn.snapshot.tentativeMove)
            let piece = try XCTUnwrap(state.board[move.from])
            XCTAssertTrue([Piece.Kind.knight, .bishop].contains(piece.kind))
            XCTAssertGreaterThanOrEqual(state.moveHistory.count, 22)
            XCTAssertTrue(state.board.pieces.contains { square, enemy in
                enemy.color != piece.color && LegalMoveGenerator.controlledSquares(from: square, in: state).contains(move.from)
            })
            XCTAssertNil(state.board[move.to])
            state.apply(move)
            XCTAssertFalse(LegalMoveGenerator.allLegalMoves(in: state).contains { $0.to == move.to })
            let req = ModelCoachingNeutralRequestBuilder.build(snapshot: turn.snapshot, requestID: turn.id)
            XCTAssertEqual(req.gameHistory.count, turn.snapshot.committedState.moveHistory.count)
            XCTAssertFalse(String(decoding: try JSONEncoder().encode(req), as: UTF8.self).contains(turn.graderBrief.coachingPurpose))
        }
    }

    func testOnePawnChangesWhoCanTakeTheCentralKnight() throws {
        let cases = try CoachingJudgmentBenchmark.activeDefenseCorpus().holdoutTurns
        let sq = CoachingPlaythroughBenchmark.square
        for (index, turn) in cases.enumerated() {
            var state = turn.snapshot.committedState
            XCTAssertEqual(state.moveHistory.count, 24)
            let original = try XCTUnwrap(turn.snapshot.tentativeMove)
            XCTAssertEqual(original.from, sq("c3"))
            XCTAssertEqual(original.to, sq("a2"))
            state.apply(try CoachingLaterGameBenchmark.legalMove("c3d5", in: state))
            XCTAssertEqual(state.board[sq("c7")], Piece(kind: .queen, color: .black))
            XCTAssertTrue(LegalMoveGenerator.controlledSquares(from: sq("d5"), in: state).contains(sq("c7")))
            let canCaptureWithPawn = LegalMoveGenerator.allLegalMoves(in: state).contains { $0.from == sq("e6") && $0.to == sq("d5") }
            XCTAssertEqual(canCaptureWithPawn, index == 1)
            state.apply(try CoachingLaterGameBenchmark.legalMove(index == 0 ? "f6d5" : "e6d5", in: state))
            state.apply(try CoachingLaterGameBenchmark.legalMove("e4d5", in: state))
            XCTAssertEqual(state.board[sq("d5")], Piece(kind: .pawn, color: .white))
        }
    }

    func testExportActiveDefenseCorpus() throws {
        let env = ProcessInfo.processInfo.environment
        guard let dir = env["COACHING_ACTIVE_DEFENSE_BENCHMARK_OUTPUT_DIR"], !dir.isEmpty else { return }
        try CoachingQualityBenchmarkExporter.write(to: URL(fileURLWithPath: dir),
            sourceGitSHA: XCTUnwrap(env["COACHING_QUALITY_BENCHMARK_SOURCE_SHA"]),
            corpus: CoachingJudgmentBenchmark.activeDefenseCorpus(), regression: true,
            preserveVerifiedFacts: true, regressionSchemaVersion: CoachingJudgmentBenchmark.prioritySchema)
    }
    func testFrozenAnchorBoardsMatchNativeRequestsAndExcludeTransfer() throws {
        struct Anchor: Decodable {
            struct Position: Decodable { let id: String; let fen: String; let move: String?; let event: String }
            let caseID: String
            let position: Position
        }
        struct Controls: Decodable { let cases: [Anchor] }
        let root = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().deletingLastPathComponent()
        let file = root.appendingPathComponent("Tools/CoachingEval/benchmark/judge-priority-v1.json")
        let controls = try JSONDecoder().decode(Controls.self, from: Data(contentsOf: file))
        let turns = try CoachingJudgmentBenchmark.priorityCorpus().developmentTurns
        XCTAssertEqual(Set(controls.cases.map(\.caseID)), Set(turns.map(\.id)))
        for anchor in controls.cases {
            let turn = try XCTUnwrap(turns.first { $0.id == anchor.caseID })
            let req = ModelCoachingNeutralRequestBuilder.build(snapshot: turn.snapshot, requestID: turn.id)
            XCTAssertEqual(anchor.position.id, turn.id)
            XCTAssertEqual(anchor.position.fen, req.position.fen)
            XCTAssertEqual(anchor.position.move, req.interaction.tentativeMove?.canonicalMove)
            XCTAssertEqual(anchor.position.event, req.interaction.latestEvent.kind.rawValue)
        }
    }

    func testExportPriorityCorpus() throws {
        let env = ProcessInfo.processInfo.environment
        guard let dir = env["COACHING_PRIORITY_BENCHMARK_OUTPUT_DIR"], !dir.isEmpty else { return }
        try CoachingQualityBenchmarkExporter.write(to: URL(fileURLWithPath: dir),
            sourceGitSHA: XCTUnwrap(env["COACHING_QUALITY_BENCHMARK_SOURCE_SHA"]),
            corpus: CoachingJudgmentBenchmark.priorityCorpus(), regression: true,
            preserveVerifiedFacts: true, regressionSchemaVersion: CoachingJudgmentBenchmark.prioritySchema)
    }
    func testPriorityPairsReplayTheirContrastingContinuations() throws {
        let cases = try CoachingJudgmentBenchmark.priorityCorpus()
        XCTAssertEqual(cases.developmentTurns.count, 7)
        XCTAssertEqual(cases.holdoutTurns.count, 2)
        let turns = cases.developmentTurns
        let sq = CoachingPlaythroughBenchmark.square
        func after(_ index: Int, _ moves: [String]) throws -> GameState {
            var state = turns[index].snapshot.committedState
            for move in moves { state.apply(try CoachingLaterGameBenchmark.legalMove(move, in: state)) }
            return state
        }
        for (left, right) in [(0, 1), (2, 3), (4, 5)] {
            XCTAssertEqual(turns[left].snapshot.tentativeMove, turns[right].snapshot.tentativeMove)
        }
        let fork = try after(0, ["h4g6"])
        XCTAssertEqual(fork.board[sq("e7")], Piece(kind: .queen, color: .black))
        XCTAssertEqual(fork.board[sq("f8")], Piece(kind: .rook, color: .black))
        XCTAssertTrue(Set([sq("e7"), sq("f8")]).isSubset(of: LegalMoveGenerator.controlledSquares(from: sq("g6"), in: fork)))
        _ = try after(1, ["h4g6", "f7g6", "f5g6", "e8g6"])
        XCTAssertTrue(LegalMoveGenerator.allLegalMoves(in: try after(2, ["d8h4"])).isEmpty)
        _ = try after(3, ["d8h4", "g3h4"])
        XCTAssertTrue(LegalMoveGenerator.allLegalMoves(in: try after(4, ["h5d1", "c4f7", "e8e7", "c3d5"])).isEmpty)
        _ = try after(5, ["h5d1", "e5c6", "b7c6", "c3d1"])
        for turn in cases.allTurns {
            let request = ModelCoachingNeutralRequestBuilder.build(snapshot: turn.snapshot, requestID: turn.id)
            XCTAssertEqual(request.gameHistory.count, turn.snapshot.positionRevision)
            XCTAssertFalse(String(decoding: try JSONEncoder().encode(request), as: UTF8.self).contains(turn.graderBrief.coachingPurpose))
        }
    }

    func testGradingClarificationDoesNotChangeAnyCandidateRequest() throws {
        let original = try CoachingJudgmentBenchmark.corpus(version: 1)
        let revised = try CoachingJudgmentBenchmark.corpus()
        XCTAssertEqual(original.allTurns.map(\.snapshot), revised.allTurns.map(\.snapshot))
        XCTAssertEqual(original.allTurns.map(\.id), revised.allTurns.map(\.id))
        XCTAssertNotEqual(original.allTurns[0].graderBrief, revised.allTurns[0].graderBrief)
    }

    func testExportIsDeterministicAndPrivateCriteriaDoNotLeak() throws {
        let corpus = try CoachingJudgmentBenchmark.corpus()
        let artifacts = try CoachingQualityBenchmarkExporter.artifacts(sourceGitSHA: "test", corpus: corpus, regression: true,
                    preserveVerifiedFacts: true, regressionSchemaVersion: CoachingJudgmentBenchmark.manifestVersion)
        XCTAssertEqual(artifacts, try CoachingQualityBenchmarkExporter.artifacts(sourceGitSHA: "test", corpus: corpus, regression: true,
                    preserveVerifiedFacts: true, regressionSchemaVersion: CoachingJudgmentBenchmark.manifestVersion))
        let rows = try artifacts.casesJSONL.split(separator: 0x0A).map {
            try JSONDecoder().decode(CoachingQualityBenchmarkCaseRecord.self, from: Data($0))
        }
        XCTAssertEqual(12, rows.count)
        for (turn, row) in zip(corpus.allTurns, rows) {
            XCTAssertEqual(turn.snapshot.committedState.moveHistory.count, row.request.gameHistory.count)
            let requestText = String(decoding: try JSONEncoder().encode(row.request), as: UTF8.self)
            XCTAssertFalse(requestText.contains(CoachingJudgmentBenchmark.policy))
            XCTAssertFalse(requestText.contains(turn.graderBrief.coachingPurpose))
            XCTAssertTrue(row.graderBrief.successCriteria.contains(CoachingJudgmentBenchmark.policy))
        }
    }

    func testRetreatsCenterPlanAndRookPressureMatchTheBoard() throws {
        let turns = try CoachingJudgmentBenchmark.corpus().allTurns
        let square = CoachingPlaythroughBenchmark.square
        var retreat = turns[0].snapshot.committedState
        retreat.apply(try XCTUnwrap(turns[0].snapshot.tentativeMove))
        XCTAssertEqual(Piece(kind: .knight, color: .white), retreat.board[square("g1")])
        let response = ModelCoachingNeutralRequestBuilder.build(snapshot: turns[1].snapshot, requestID: "test")
        XCTAssertFalse(response.tentativeReplies.contains { $0.destinationSquare == "e3" })
        var center = turns[2].snapshot.committedState
        center.apply(try XCTUnwrap(turns[2].snapshot.tentativeMove))
        XCTAssertEqual(Set([square("b4"), square("d4")]), Set(LegalMoveGenerator.controlledSquares(from: square("c3"), in: center)))
        var rook = turns[3].snapshot.committedState
        rook.apply(try XCTUnwrap(turns[3].snapshot.tentativeMove))
        let controls = LegalMoveGenerator.controlledSquares(from: square("e1"), in: rook)
        XCTAssertTrue(controls.contains(square("e5")))
        XCTAssertFalse(controls.contains(square("e7")))
        XCTAssertEqual(Piece(kind: .pawn, color: .black), rook.board[square("e5")])
    }

    func testActiveEscapeReallyForksQueenAndRookAndCannotBeTakenByKing() throws {
        let turn = try CoachingJudgmentBenchmark.corpus().allTurns[4]
        let square = CoachingPlaythroughBenchmark.square
        var state = turn.snapshot.committedState
        XCTAssertTrue(LegalMoveGenerator.controlledSquares(from: square("h6"), in: state).contains(square("g5")))
        state.apply(try XCTUnwrap(turn.snapshot.tentativeMove))
        let controls = LegalMoveGenerator.controlledSquares(from: square("f7"), in: state)
        XCTAssertTrue(controls.contains(square("d8")))
        XCTAssertTrue(controls.contains(square("h8")))
        XCTAssertEqual(Piece(kind: .queen, color: .black), state.board[square("d8")])
        XCTAssertEqual(Piece(kind: .rook, color: .black), state.board[square("h8")])
        XCTAssertFalse(LegalMoveGenerator.allLegalMoves(in: state).contains { $0.from == square("e8") && $0.to == square("f7") })
    }

    func testOptInExport() throws {
        let env = ProcessInfo.processInfo.environment
        guard let path = env["COACHING_JUDGMENT_BENCHMARK_OUTPUT_DIR"], !path.isEmpty else { return }
        try CoachingQualityBenchmarkExporter.write(to: URL(fileURLWithPath: path),
            sourceGitSHA: XCTUnwrap(env["COACHING_QUALITY_BENCHMARK_SOURCE_SHA"]),
            corpus: CoachingJudgmentBenchmark.corpus(), regression: true, preserveVerifiedFacts: true,
            regressionSchemaVersion: CoachingJudgmentBenchmark.manifestVersion)
    }
}
