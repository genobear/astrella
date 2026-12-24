# Astrella solver

A Windows app that watches the Android game Astrella over wifi and shows each board solved as soon
as it appears. It can also play the board on the phone, and queue for tournaments or ranked races.

Astrella boards are Star Battle puzzles: every row, column and coloured region holds the same
number of stars, and stars never touch. The [game notes](.claude/skills/astrella-game/SKILL.md)
cover the rules, modes and controls.

## Using the app

1. Install adb, which talks to the phone: `winget install Google.PlatformTools`
2. Download the installer from the [latest release](https://github.com/genobear/astrella/releases/latest)
   and run it. It is not signed, so Windows may warn about it.
3. On the phone, turn on **Developer options > Wireless debugging**, on the same wifi as the PC.
4. The first time, press **Phone** and copy in the address and code from **Pair device with
   pairing code** on the phone. After that the app finds the phone by itself.
5. Press **Start**. The app always opens stopped, and **Stop** stops it again at any time.

| Option | What it does |
|---|---|
| Auto-solve, Fast | Double taps every star |
| Auto-solve, Natural | Solves step by step at a person's pace, X's included |
| Thinking time | With Natural: how long to think when no move is obvious, from 0 to 300% of what is usual for the board, which is more on boards with more stars. Each time is random. Obvious stars go down quickly, one after the other |
| Finger speed | With Fast and Natural: how quickly the finger gets from one tap to the next, from 50 to 300% of the usual speed. Each time is random, and slightly longer when the next spot is further away. Swiping a line of X's always takes the same time. At 300% it does not pause at all, which is as fast as the phone can go |
| Auto-queue, Tournament | Enters and plays the number of tournaments you set, **paying the coin entry each time** |
| Auto-queue, Ranked | Finds and plays the number of ranked races you set, one after the other. They cost no coins, but each one changes your ELO |

Under the board, **Solved** shows the answer and **Live** shows the board as it is on the phone right
now, with the stars and X's placed so far. Live keeps reading the screen while auto-solve taps, and
celebrates when the last star is placed, with the time the board took.

The app remembers your options between launches. The phone is only touched while one of these is on
and the app is started, so with auto-queue left on, pressing **Start** carries on entering
tournaments or ranked races. It queues for one or the other, never both: switch it off to change
which, or how many.

New versions download by themselves and install when you close the app, or straight away with
the **Update** button at the top of the window. The cog beside it opens the settings, which show your
version and have **Check for updates**, to look for a new one without waiting for the check every 4
hours. Updating stops the app if it is running, and the settings say so first. Running a newer
installer over the app works too. Settings, the log and saved boards are in `%APPDATA%\Astrella`, so
they stay when you update or uninstall.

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
| `ui/` | The window: Electron and React. `src/main` starts the engine, `src/renderer` is what you see |
| `src/engine.py` | What the window talks to: options, pairing, start and stop |
| `src/watch.py` | The phone: pairing, connecting, screen capture, spotting boards |
| `src/solve.py` | Reads a board from an image, solves it and draws the answer |
| `src/play.py` | Auto-solve |
| `src/queues.py` | Decides what to press between races, in tournaments and in ranked |
| `src/words.py` | Reads text on the phone's screen |

The window starts the engine and they talk in lines of JSON, listed at the top of `src/engine.py`.
The engine ends when the window does, even if that crashes, so it never plays on unseen.

It needs Windows, Python 3.13 and Node 24. To run it from source, with changes to the interface
showing straight away:

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
cd ui
npm install
npm run dev
```

Run the tests with `python -m unittest discover -s tests`. To try the app without touching a real
phone, run
`.venv\Scripts\python tests/pretend_phone.py npm run dev --prefix ui`.

`build.ps1` runs the tests and builds the installer, `Astrella-Dev-Setup.exe`, into the project
folder. It installs **Astrella Dev**, an app of its own beside the released one, so you can keep both.
It has a red star for its icon, shows its version as `dev_0.0.0`, does not update itself, and keeps its
settings, log and saved boards in `%APPDATA%\Astrella Dev`, as does the app when run from source. Only
press Start in one of the two at a time, or both will tap the phone:

```
powershell -ExecutionPolicy Bypass -File build.ps1
```

## Releasing

Releases are only made by hand:

1. On GitHub, open **Actions > Release > Run workflow**.
2. Enter a version like `1.2.0` and, if you like, some release notes. The list of changes since the
   last release is added below them.
3. It runs the tests, builds the installer and saves a **draft** release with it attached. Edit the
   notes under **Releases**, then publish it. Untick the draft box to publish straight away.

Publishing is what sends the update to everyone who has the app, so keep all three attached files:
the installer, its `.blockmap` and `latest.yml`. This only works while the repository is public.

## Licence

[MIT](LICENSE)
