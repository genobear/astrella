# Astrella

A screenshot of a game board means: solve it now, the user is against the clock.
Run this from the project folder, send the PNG it prints with SendUserFile (display "render"),
reply in one line (e.g. "14x14 3★ solved"). Do not view the screenshot first and do not make a
task list.

```bash
python src/solve.py "<screenshot path>"
```

It takes about half a second, and several paths can be passed at once.

## If it errors or says NOT unique

A real board has exactly one solution, so either message means the board was misread.
Fix it in this order, cheapest first:

1. Wrong size or colour count: rerun with `--size N --stars K`, taken from the header pill.
2. Still wrong (new theme, popup over the board, cropped shot): look at the image, type the
   region letters into a text file, one row per line, and run
   `python src/solve.py board.txt --stars K`. It draws its own board with the stars on it.

After the answer is sent, fix the reader in `src/solve.py` so it does not fail again. Board
detection is in `find_board`, size in `grid_size`, regions in `read_borders` (dark lines, with
`read_regions` colour matching as the fallback).

## Working on the app

The game's rules, modes and controls are in the `astrella-game` skill. `README.md` has the file
list and how to build and release.

- The window (`ui/`, Electron and React) only shows things and sends commands. Everything else is
  Python, behind `src/engine.py`, whose top lists the messages between them.
- The engine must end when the window does, however that happens, or it would keep tapping the phone
  and paying entries unseen. `ProcessTest` checks it.
- Try changes on the pretend phone, not the real one:
  `python tests/pretend_phone.py npm run dev --prefix ui`.
- The installed app holds its own copy of the code: after changing `src/` or `ui/`, run
  `powershell -ExecutionPolicy Bypass -File build.ps1`, then the `Astrella-Dev-Setup.exe` it makes.
  That installs "Astrella Dev" beside the released app, sharing nothing with it but adb. It is an
  installer because a single portable exe took over 7 seconds to open.
- Releases update installed copies by themselves (`ui/src/main/updates.js`), as soon as one is
  published. A build made here is always `dev_0.0.0`, has a red star for its icon
  (`src/astrella-dev.ico`), and never updates itself. `ui/installer.nsh` is what the installer says
  and asks when the app is already installed.
- The app keeps everything it writes in `%APPDATA%\Astrella` (`HOME` in `src/watch.py`), or
  `%APPDATA%\Astrella Dev` for a dev build and when run from source: `settings.json`,
  `auto-solve-log.txt`, `solved/` and Electron's own `window/`.
  `src/solve.py` run by hand still saves in the project's own `solved/`.
- It always opens stopped, and only connects to the phone once Start is pressed.
- `auto-solve-log.txt` has every auto-solve move: the board as seen (`.x*`), then the cells
  touched, as row,column.
- Boards the app could not read are saved as `solved/unread-*.png`; use them to fix the reader.
- The app looks for the phone itself (`discover` in `src/watch.py`), because adb's own search
  misses it on PCs with VPN or virtual network adapters. Wireless debugging changes its port each
  time it is switched on.
- The queues (`src/queues.py`) read the buttons with Windows' own text reader. A screen they do not
  know stops them and is saved as `solved/unknown-*.png`; teach it in `Tournament.step` or
  `Ranked.step`. Turning the tournament queue on is the player's permission to pay the coin entry
  every time, so which queue it is (`queue_for`) cannot change while it is on.
