# Astrella solver

A Windows app that watches the Android game Astrella over wifi and shows each board solved as soon
as it appears. It can also play the board on the phone, and queue for tournaments.

Astrella boards are Star Battle puzzles: every row, column and coloured region holds the same
number of stars, and stars never touch. The [game notes](.claude/skills/astrella-game/SKILL.md)
cover the rules, modes and controls.

## Using the app

1. Install adb, which talks to the phone: `winget install Google.PlatformTools`
2. Download the exe from the latest release and run it. It keeps its settings, log and saved
   boards in `%APPDATA%\Astrella`, so the exe can go anywhere.
3. On the phone, turn on **Developer options > Wireless debugging**, on the same wifi as the PC.
4. The first time, press **Pair a phone** and copy in the address and code from **Pair device with
   pairing code** on the phone. After that the app finds the phone by itself.
5. Press **Start**. The app always opens stopped, and **Stop** stops it again at any time.

| Option | What it does |
|---|---|
| Auto-solve, Fast | Double taps every star |
| Auto-solve, Natural | Solves step by step at a person's pace, X's included |
| Auto-queue tournaments | Enters and plays the number of tournaments you set, **paying the coin entry each time** |

The app remembers your options between launches. The phone is only touched while one of these is on
and the app is started, so with auto-queue left on, pressing **Start** carries on entering
tournaments.

## Solving a screenshot

```
pip install -r requirements.txt
python src/solve.py screenshot.png
```

This saves the solved board in `solved/`. Use `--stars` and `--size` to force the level, or pass a
`.txt` file with the region letters, one row per line.

## Code

| File | What is in it |
|---|---|
| `src/app.py` | The window |
| `src/watch.py` | The phone: pairing, connecting, screen capture, spotting boards |
| `src/solve.py` | Reads a board from an image, solves it and draws the answer |
| `src/play.py` | Auto-solve |
| `src/tournament.py` | Decides what to press between tournament races |
| `src/words.py` | Reads text on the phone's screen |

It needs Windows and Python 3.13. Run it with `python src/app.py`, and the tests with
`python -m unittest discover -s tests`.

`build.ps1` runs the tests and builds `Astrella.exe` into the project folder. Close the app first:

```
powershell -ExecutionPolicy Bypass -File build.ps1
```

## Releasing

Releases are only made by hand:

1. On GitHub, open **Actions > Release > Run workflow**.
2. Enter a version like `1.2.0` and, if you like, some release notes. The list of changes since the
   last release is added below them.
3. It runs the tests, builds the exe and saves a **draft** release with the exe attached. Edit the
   notes under **Releases**, then publish it. Untick the draft box to publish straight away.
