---
name: astrella-game
description: How the phone game Astrella works - the Star Battle rules, board sizes, game modes (Daily puzzle, Quick game, Ranked, Tournament, The Mine), screens and touch controls. Use this when a question or a change to the code depends on how the game behaves, such as reading the board, placing stars or X's, or moving through its menus.
---

# Astrella, the game

Astrella is a Star Battle puzzle game for Android (`com.launion.astrella`), played alone or as a
race. To solve a screenshot of a board, see `CLAUDE.md`.

## Rules

- The board is an N×N grid split into N coloured regions. Each cell also shows its region's letter.
- Every row, every column and every region holds exactly K stars.
- Stars never touch, not even diagonally.
- Every board has exactly one solution.

| Level | Stars (K) | Board size |
|---|---|---|
| 1★ | 1 | up to 9×9 |
| 2★ | 2 | 10×10 to 12×12 |
| 3★ | 3 | always 14×14 |

The pill at the top of a game names the mode, size and level, like "Ranked · 12×12 · 2★". In a
tournament it can show only the round, like "Quarters".

X's are the player's own notes for "no star here". Only the stars count.

## Controls

| Touch | What it does |
|---|---|
| Tap an empty cell | Places an X |
| Tap an X | Clears it |
| Double tap | Places a star |
| Drag along cells | Places a line of X's; X's already there stay |

A drag works as a quick swipe, with no need to hold first.

Practice games also have Undo, Clear, Hint (3 per puzzle) and New puzzle buttons. The game has an
"auto X" helper too, which is off in tournaments along with hints.

## Modes, as on the main menu

- **Daily puzzle**: one puzzle a day. Afterwards the menu shows "Done today" and "View result".
- **Quick game**: free practice, alone. Tap the pill at the top to choose the size.
- **Ranked**: a race for ELO, with leagues and a ranking. See below.
- **Tournament**: 16 players, with a coin entry. See below.
- **The Mine**: "Dig for gold", limited to 3 a day. Not explored yet.

A solved board brings up "Solved! ★" with the moves, time, best time, coins and XP, and a Close
button at the lower left.

## Ranked

- It is free. Each race changes your ELO, which decides your league and the size of the boards:
  14×14 3★ from 1900 (Singularity, the top league).
- "Play" on the menu opens the Ranked page, with your ELO, the league rewards and "Find match" at the
  bottom. That shows "Finding an opponent..." with "Cancel search" for a few seconds, and then the
  race starts straight away, without a countdown.
- It is a "blind" race, against the time another player or a bot ("Astro-N") took, with a time limit
  and no hints.
- A window over the board then shows who won, both times and the ELO won or lost, with "Race again"
  (goes straight to finding an opponent) and "Back to Ranked".

## Tournament

- Entry costs 8 coins. First place pays 40 and second pays 12.
- Entering puts you in a room that starts on a countdown. "Leave the room" refunds the coins until
  then. Empty seats are filled with up to 15 bots, which are named "Astro-NN" and have a robot icon.
- **Group stage**: 4 groups of 4, and the top 2 of each go through.
- **Knockout**: quarterfinals (9×9), semifinals (10×10) and the final (11×11).
- Each duel is a race on the same board. If nobody finishes in time, most correct stars wins.
- Races start by themselves, after the other duels finish. A whole tournament takes about 11 minutes.
- The last page shows your place, the bracket and the groups, with "Another tournament" to go again.
