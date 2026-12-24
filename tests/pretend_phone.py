"""A pretend phone: stands in for adb, shows a board and marks it when it is tapped.

    from pretend_phone import install
    env = install(folder)        # an environment whose adb is this file, and whose settings are apart

What it was told to do is in folder/taps.log. Lets the real app run without touching a real phone:
    python tests/pretend_phone.py npm start --prefix ui
"""
import json, os, re, site, subprocess, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

BOARD = """
AAAABACCCDDDCC
EEABBAFCCCCDCG
EAABAAFCCCCDCG
EABBAAFCCCCCCG
EABAAAFCCCCCCG
EAAAAHFCICCCIG
EAAAAHHHICIIII
AAAAAHHIIIIIII
JJJAHHIIKIIIIK
JJHHHHHKKIKKKK
HJHHHHHKKKKKKK
HHHHHHHLLLKKMK
HNNNNNHLKKKKMK
HHHHHHHLKKMMMK
""".split()
X, Y, SIDE = 36, 600, 1008       # where the board is on the 1080x2400 screen


def install(folder, board=BOARD):
    folder = Path(folder)
    (folder / "adb.bat").write_text(f'@"{sys.executable}" "{Path(__file__).resolve()}" %*\n')
    (folder / "marks.json").write_text(json.dumps([[0] * len(board) for _ in board]))
    (folder / "board.txt").write_text("\n".join(board))
    (folder / "taps.log").touch()
    return {**os.environ, "PRETEND_PHONE": str(folder), "APPDATA": str(folder / "appdata"),
            "PYTHONUSERBASE": site.getuserbase(),        # or packages in the real APPDATA are lost
            "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}


def read_marks(folder):
    while True:
        try:
            return json.loads((folder / "marks.json").read_text())
        except (ValueError, OSError):            # just being written by a tap
            time.sleep(.005)


def screen(folder):
    from PIL import Image, ImageDraw
    from solve import PALETTE, render
    board = (folder / "board.txt").read_text().split()
    picture = Image.new("RGBA", (1080, 2400), (18, 18, 40, 255))
    if board:
        n = len(board)
        grid = [["ABCDEFGHIJKLMNOP".index(ch) for ch in row] for row in board]
        plain = render(grid, PALETTE, [])
        draw = ImageDraw.Draw(plain)
        cell = plain.width / n
        for r in range(n):                       # the game's lines are thicker than ours
            for c in range(1, n):
                x, y = c * cell, r * cell
                for one, other, line in (
                        (grid[r][c], grid[r][c - 1], [x, y, x, y + cell]),
                        (grid[c][r], grid[c - 1][r], [y, x, y + cell, x])):
                    if one != other:
                        draw.line(line, fill=(20, 18, 30), width=11)
                    else:
                        draw.line(line, fill=(235, 235, 235), width=3)
        for r, row in enumerate(read_marks(folder)):
            for c, mark in enumerate(row):
                x, y = (c + .5) * cell, (r + .5) * cell
                if mark != 1:                    # render() put an X here
                    m = cell * .27
                    draw.rectangle([x - m, y - m, x + m, y + m], fill=PALETTE[grid[r][c]])
                if mark == 2:
                    m = cell * .25
                    draw.ellipse([x - m, y - m, x + m, y + m], fill=(255, 200, 60))
        picture.paste(plain, (X, Y))
    return picture


def touch(folder, script):
    marks = read_marks(folder)
    n, last = len(marks), None
    for step in script.split("; "):
        step, _, answer = step.partition(" && echo ")
        with open(folder / "taps.log", "a") as log:
            log.write(f"{time.time():.3f} {step}\n")
        if not marks:                            # a screen without a board
            continue
        kind, *numbers = re.findall(r"tap|swipe|sleep|\d+(?:\.\d+)?", step)
        if kind == "sleep":
            time.sleep(float(numbers[0]))
            continue
        spots = [(int((int(y) - Y) * n / SIDE), int((int(x) - X) * n / SIDE))
                 for x, y in zip(numbers[0:4:2], numbers[1:4:2])]
        (r, c), (rr, cc) = spots[0], spots[-1]
        if kind == "swipe":
            for y in range(min(r, rr), max(r, rr) + 1):
                for x in range(min(c, cc), max(c, cc) + 1):
                    marks[y][x] = marks[y][x] or 1
            last = None
        elif last == (r, c):
            marks[r][c], last = 2, None
        else:
            marks[r][c], last = int(not marks[r][c]), (r, c)
        (folder / "marks.json").write_text(json.dumps(marks))
        time.sleep(.03)                          # a real tap takes a moment as well
        print(answer, flush=True)


def adb(folder, args):
    if args[0] == "devices":
        print("List of devices attached\npretend\tdevice")
    elif args[0] == "pair":
        print("Successfully paired" if args[2] == "123456" else "Failed")
    elif "exec-out" in args:
        if args[-1] != "screencap":
            sys.exit(1)                          # only the plain format
        picture = screen(folder)
        header = b"".join(v.to_bytes(4, "little") for v in (*picture.size, 1, 0))
        sys.stdout.buffer.write(header + picture.tobytes())
    elif "shell" in args:
        touch(folder, args[-1])


if __name__ == "__main__":
    if os.environ.get("PRETEND_PHONE"):
        adb(Path(os.environ["PRETEND_PHONE"]), sys.argv[1:])
    else:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            subprocess.run(subprocess.list2cmdline(sys.argv[1:]), env=install(place), shell=True)
