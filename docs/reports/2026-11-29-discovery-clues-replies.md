# What the revised coach said

All 21 planned samples from the [discovery-clue experiment](2026-11-29-discovery-clues.md). The score is the blind judge’s coaching-judgment grade. A rejected response has no child-facing text or model grade. Arrow coordinates are canonical; the app draws a draft revision from the visible piece.

| Case · rep | Reply | Tappable squares · arrow | Interaction · score |
| --- | --- | --- | --- |
| p07-defended-piece-answer · 1 | The black queen attacks your bishop, but your pawn could take the queen back. Your bishop can fight back too—try a capture with it. | c4 | `stageMove` · 5/5 |
| p07-defended-piece-answer · 2 | The black queen attacks your bishop, but your pawn could take her back if she captures it. Your bishop can fight back, too—try a capture with it. | c4 | `stageMove` · 5/5 |
| p07-defended-piece-answer · 3 | Not delivered: disallowed source link on an ordinary tap-to-answer turn. | — | — |
| v02-threat-1 · 1 | One of your pieces is in the rook’s path with no defender. Can you find it and tap it? | — | `findEndangeredPiece` · 5/5 |
| v02-threat-1 · 2 | One of your pieces is in the rook’s path and has no defender. Tap the piece that needs help. | — | `findEndangeredPiece` · 5/5 |
| v02-threat-1 · 3 | One of your pieces is in the rook’s path with no defender. Can you find it? Tap the piece that needs help. | — | `findEndangeredPiece` · 5/5 |
| v02-threat-2 · 1 | That knight is safe—the rook cannot take it. Follow the rook’s straight path down the board and tap the piece it can take. | — | `findEndangeredPiece` · 5/5 |
| v02-threat-2 · 2 | That knight is safe—the rook cannot take it. Follow the rook’s straight path down the board, then tap your piece that needs help. | — | `findEndangeredPiece` · 5/5 |
| v02-threat-2 · 3 | That knight is safe—the rook cannot capture it. Follow the rook’s straight path down the board, and tap the piece it can capture. | — | `findEndangeredPiece` · 5/5 |
| v02-threat-3 · 1 | Yes—the rook attacks your knight, and nobody guards it. Try a knight jump out of the rook’s path to a square your king guards. | b1 | `stageMove` · 5/5 |
| v02-threat-3 · 2 | Yes—the rook attacks your knight, and nobody can take the rook back if it captures the knight. Try a knight jump to safety where your king can protect it. | b1 | `stageMove` · 5/5 |
| v02-threat-3 · 3 | Yes—the rook attacks your knight, and nobody can take the rook back if it captures the knight. Try a jump to safety where your king can protect the knight. | b1 | `stageMove` · 5/5 |
| v03-source-hint · 1 | The black rook is looking straight down the board. Which of your pieces could it capture? Tap that piece. | b8 | `findEndangeredPiece` · 5/5 |
| v03-source-hint · 2 | The black rook is looking straight down its file. Can you tap your piece that it could capture? | b8 | `findEndangeredPiece` · 5/5 |
| v03-source-hint · 3 | The black rook looks straight down its file. Which of your pieces could it capture? Tap that piece. | b8 | `findEndangeredPiece` · 5/5 |
| v04-move-hint · 1 | Try moving this pawn two squares forward to here. It helps control the middle and opens a path for your bishop. | e2, e4, e2→e4 | `stageMove` · 5/5 |
| v04-move-hint · 2 | Try moving this pawn two steps forward to here. It takes space in the middle and opens a path for your bishop. | e2, e4, e2→e4 | `stageMove` · 5/5 |
| v04-move-hint · 3 | Try moving this pawn two squares forward to here. It takes space in the center and opens a path for your bishop. | e2, e4, e2→e4 | `stageMove` · 5/5 |
| v05-draft-revision · 1 | Your knight is safe at the edge, but it can help more in the middle. Try moving your knight straight to here instead, where it watches two middle squares. | h3, f3, g1→f3 | `stageMove` · 4/5 |
| v05-draft-revision · 2 | Your knight is safe at the edge, but it can help more near the middle. Try sliding your knight to here to watch two middle squares. | h3, f3, g1→f3 | `stageMove` · 4/5 |
| v05-draft-revision · 3 | Your knight is safe on the edge, but it can help more in the middle. Try moving it here instead, where it watches two center squares. | h3, f3, g1→f3 | `stageMove` · 4/5 |
