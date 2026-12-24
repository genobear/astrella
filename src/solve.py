"""Astrella board solver: screenshot in, solved-board PNG out.

usage: python solve.py SCREENSHOT|GRID.txt [...] [--stars K] [--size N] [--out DIR]
"""
import argparse, itertools, math, sys, time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


# ---------------------------------------------------------------- reading ----
def longest_run(flags, max_gap):
    best, start, last = (0, 0), None, None
    for i, f in enumerate(flags):
        if not f:
            continue
        if start is None or i - last > max_gap:
            start = i
        last = i
        if last - start > best[1] - best[0]:
            best = (start, last + 1)
    return best


def find_board(a):
    sat = (a.max(2) - a.min(2) > 80) & (a.max(2) > 110)
    gap = max(4, a.shape[1] // 50)
    y0, y1 = longest_run(sat.mean(1) > 0.45, gap)
    if y0 == y1:
        raise SystemExit("ERROR: could not find a square board (no coloured rows)")
    x0, x1 = longest_run(sat[y0:y1].mean(0) > 0.45, gap)
    if x1 - x0 < a.shape[1] * 0.4 or not 0.93 < (x1 - x0) / max(1, y1 - y0) < 1.07:
        raise SystemExit(f"ERROR: could not find a square board (got x={x0}-{x1}, y={y0}-{y1})")
    return x0, y0, x1, y1


def grid_size(b):
    """Largest N whose every internal grid line shows up as a colour edge."""
    size = 840
    g = np.asarray(Image.fromarray(b).resize((size, size)), dtype=np.int16)
    scores = {}
    # share of pixels along each column/row boundary that differ from their neighbour
    px = (np.abs(np.diff(g, axis=1)).sum(2) > 8).mean(0)
    py = (np.abs(np.diff(g, axis=0)).sum(2) > 8).mean(1)
    for n in range(5, 17):
        vals = []
        for p in (px, py):
            for k in range(1, n):
                c = round(k * size / n)
                vals.append(p[c - 7:c + 7].max())
        scores[n] = min(vals)
    top = max(scores.values())
    return max(n for n, s in scores.items() if s >= top * 0.6)


def read_borders(b, n):
    """Regions as groups of cells with no thick dark line between them.

    Unlike cell colour, the lines are not tinted by stars or X marks on the board.
    """
    h, w = b.shape[:2]
    dark = b.max(2) < 80
    cell = w / n
    reach = max(2, int(cell * .06))

    def wall(d, line, lo, hi):
        """Is the boundary at column `line` dark along rows lo..hi?"""
        return d[lo:hi, line - reach:line + reach + 1].any(1).mean() > 0.6

    grid = [[None] * n for _ in range(n)]
    count = 0
    for start in itertools.product(range(n), range(n)):
        if grid[start[0]][start[1]] is not None:
            continue
        todo = [start]
        grid[start[0]][start[1]] = count
        while todo:
            r, c = todo.pop()
            for rr, cc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                if not (0 <= rr < n and 0 <= cc < n) or grid[rr][cc] is not None:
                    continue
                # the middle of the shared edge, clear of the corners
                if rr == r:
                    hit = wall(dark, round(max(c, cc) * w / n),
                               int((r + .25) * h / n), int((r + .75) * h / n))
                else:
                    hit = wall(dark.T, round(max(r, rr) * h / n),
                               int((c + .25) * w / n), int((c + .75) * w / n))
                if not hit:
                    grid[rr][cc] = count
                    todo.append((rr, cc))
        count += 1
    return grid, count


def read_regions(b, n):
    """Regions by cell colour, for boards whose border lines cannot be read."""
    h, w = b.shape[:2]
    centres, grid = [], []
    for r in range(n):
        row = []
        for c in range(n):
            # lower-right part of the cell: clear of the letter and the borders
            patch = b[int((r + .50) * h / n):int((r + .80) * h / n),
                      int((c + .55) * w / n):int((c + .80) * w / n)]
            col = np.median(patch.reshape(-1, 3), axis=0)
            d = [float(np.linalg.norm(col - x)) for x in centres]
            if d and min(d) < 16:
                row.append(d.index(min(d)))
            else:
                row.append(len(centres))
                centres.append(col)
        grid.append(row)
    return grid, len(centres)


# ---------------------------------------------------------------- solving ----
def bits(m):
    while m:
        low = m & -m
        yield low.bit_length() - 1
        m ^= low


def solve(grid, k, limit=2, budget=60.0):
    n = len(grid)
    nb = []
    for i in range(n * n):
        r, c = divmod(i, n)
        m = 0
        for rr in range(max(0, r - 1), min(n, r + 2)):
            for cc in range(max(0, c - 1), min(n, c + 2)):
                if (rr, cc) != (r, c):
                    m |= 1 << (rr * n + cc)
        nb.append(m)

    rows = [sum(1 << (r * n + c) for c in range(n)) for r in range(n)]
    cols = [sum(1 << (r * n + c) for r in range(n)) for c in range(n)]
    regs = [0] * n
    for r in range(n):
        for c in range(n):
            regs[grid[r][c]] |= 1 << (r * n + c)
    units = rows + cols + regs

    def placements(cells):
        out = []

        def rec(start, chosen, blocked, left):
            if not left:
                out.append((chosen, blocked))
                return
            for j in range(start, len(cells) - left + 1):
                i = cells[j]
                if not blocked >> i & 1:
                    rec(j + 1, chosen | 1 << i, blocked | nb[i], left - 1)
        rec(0, 0, 0, k)
        return out

    domains = [placements(list(bits(u))) for u in units]
    if not all(domains):
        return []
    deadline = time.time() + budget

    def bands(empty, stars):
        """m regions locked inside m lines (or m lines inside m regions)."""
        for lines in (rows, cols):
            open_regs = [g & ~empty for g in regs]
            for i in range(n):
                band = 0
                for j in range(i, n):
                    band |= lines[j]
                    size = j - i + 1
                    if size == n:
                        break
                    inside = [g for g in open_regs if not g & ~band]
                    touching = [g for g in open_regs if g & band]
                    if len(inside) > size or len(touching) < size:
                        return None
                    if len(inside) == size:
                        empty |= band & ~sum(inside) & ~stars
                    elif len(touching) == size:
                        empty |= sum(touching) & ~band & ~stars
        return empty

    def propagate(dom, stars, empty):
        while True:
            before = (stars, empty)
            for u, unit in enumerate(units):
                seen_e, seen_s = empty & unit, stars & unit
                d = [p for p in dom[u] if not p[0] & seen_e and p[0] & seen_s == seen_s]
                if not d:
                    return None
                dom[u] = d
                union, inter, blocked = 0, unit, -1
                for p, bl in d:
                    union |= p
                    inter &= p
                    blocked &= bl
                stars |= inter
                empty |= unit & ~union
                empty |= blocked
                for i in bits(inter):
                    empty |= nb[i]
                if stars & empty:
                    return None
            if (stars, empty) == before:
                empty = bands(empty, stars)
                if empty is None or stars & empty:
                    return None
                if (stars, empty) == before:
                    return dom, stars, empty

    found = []

    def search(dom, stars, empty):
        if time.time() > deadline:
            raise TimeoutError
        res = propagate(dom, stars, empty)
        if res is None:
            return
        dom, stars, empty = res
        open_units = [d for d in dom if len(d) > 1]
        if not open_units:
            found.append(stars)
            return
        d = min(open_units, key=len)
        freq = {}
        for p, _ in d:
            for i in bits(p & ~stars):
                freq[i] = freq.get(i, 0) + 1
        i = max(freq, key=freq.get)
        search(list(dom), stars | 1 << i, empty)
        if len(found) < limit:
            search(list(dom), stars, empty | 1 << i)

    try:
        search(domains, 0, 0)
    except TimeoutError:
        pass
    return [sorted(divmod(i, n) for i in bits(s)) for s in found]


def valid(grid, k, sol):
    n = len(grid)
    count = lambda keys: sorted(keys) == sorted(list(range(n)) * k)
    return (count([r for r, _ in sol]) and count([c for _, c in sol])
            and count([grid[r][c] for r, c in sol])
            and all(max(abs(a - c), abs(b - d)) > 1
                    for (a, b), (c, d) in itertools.combinations(sol, 2)))


# ---------------------------------------------------------------- drawing ----
def region_colours(board, grid):
    """Each region's colour, as the median over its cells so star tints drop out."""
    n = len(grid)
    h, w = board.shape[:2]
    samples = [[] for _ in range(n)]
    for r in range(n):
        for c in range(n):
            patch = board[int((r + .50) * h / n):int((r + .80) * h / n),
                          int((c + .55) * w / n):int((c + .80) * w / n)]
            samples[grid[r][c]].append(np.median(patch.reshape(-1, 3), axis=0))
    return [tuple(int(v) for v in np.median(s, axis=0)) for s in samples]


def render(grid, colours, sol):
    """A clean board: region colours, a star or an X in every cell, no letters."""
    n = len(grid)
    s = 1008 * 2                                             # draw at 2x for smooth edges
    img = Image.new("RGB", (s, s))
    d = ImageDraw.Draw(img)
    at = lambda i: round(i * s / n)
    cell = s / n
    for r in range(n):
        for c in range(n):
            d.rectangle([at(c), at(r), at(c + 1), at(r + 1)], fill=colours[grid[r][c]])
    for i in range(1, n):                                    # thin grid inside regions
        for r in range(n):
            d.line([at(i), at(r), at(i), at(r + 1)], fill=(235, 235, 235), width=2)
            d.line([at(r), at(i), at(r + 1), at(i)], fill=(235, 235, 235), width=2)
    for r in range(n):                                       # thick lines between regions
        for c in range(n):
            if c and grid[r][c] != grid[r][c - 1]:
                d.line([at(c), at(r) - 6, at(c), at(r + 1) + 6], fill=(20, 18, 30), width=14)
            if r and grid[r][c] != grid[r - 1][c]:
                d.line([at(c) - 6, at(r), at(c + 1) + 6, at(r)], fill=(20, 18, 30), width=14)
    d.rectangle([0, 0, s - 1, s - 1], outline=(20, 18, 30), width=14)
    stars = set(sol)
    for r in range(n):
        for c in range(n):
            cx, cy = (c + .5) * cell, (r + .5) * cell
            if (r, c) in stars:
                cy += cell * .02
                pts = []
                for i in range(10):
                    rad = cell * (.43 if i % 2 == 0 else .19)
                    a = -math.pi / 2 + i * math.pi / 5
                    pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
                d.polygon(pts, fill=(255, 255, 255))
                d.line(pts + pts[:2], fill=(15, 15, 30), width=max(6, int(cell * .055)),
                       joint="curve")
            else:
                ink = tuple(int(v * .45) for v in colours[grid[r][c]])
                arm, width = cell * .18, max(4, int(cell * .07))
                for dx in (arm, -arm):
                    d.line([cx - dx, cy - arm, cx + dx, cy + arm], fill=ink, width=width)
    return img.resize((s // 2, s // 2), Image.LANCZOS)


def board_from_text(path):
    """Fallback: a typed grid of region letters, one row per line."""
    rows = ["".join(l.split()).upper() for l in open(path, encoding="utf-8") if l.strip()]
    n = len(rows)
    letters = sorted(set("".join(rows)))
    if any(len(r) != n for r in rows) or len(letters) != n:
        raise SystemExit(f"ERROR: need a square grid with one letter per region; got {n} rows, "
                         f"row lengths {[len(r) for r in rows]}, {len(letters)} letters")
    return [[letters.index(ch) for ch in r] for r in rows]


PALETTE = [(210, 73, 73), (211, 117, 47), (209, 172, 51), (167, 180, 47), (76, 173, 77),
           (36, 163, 131), (32, 172, 173), (48, 130, 208), (74, 87, 208), (103, 88, 210),
           (136, 76, 210), (161, 63, 210), (210, 76, 145), (208, 72, 112), (130, 130, 140),
           (150, 110, 80)]


def read_board(a, size=None):
    """RGB screenshot array -> (region grid, region colours, box the cells divide evenly)."""
    x0, y0, x1, y1 = find_board(a.astype(np.int16))
    board = a[y0:y1, x0:x1]
    n = size or grid_size(board)
    grid, regions = read_borders(board, n)
    if regions != n:
        grid, regions = read_regions(board, n)
    if regions != n:
        raise SystemExit(f"ERROR: read {regions} colours on a {n}x{n} grid; rerun with "
                         "--size N, or type the grid into a .txt file")
    rim = round((x1 - x0) / 130)                 # the outer border is part of the edge cells
    return grid, region_colours(board, grid), (x0 - rim, y0 - rim, x1 + rim, y1 + rim)


def read_again(a, seen):
    """What read_board gave before, brought up to date in a fraction of the time, if that board is
    still there. Otherwise None: it moved, changed, dimmed or got covered."""
    grid, _, (x0, y0, x1, y1) = seen
    n, rim = len(grid), round((x1 - x0) / 132)   # the rim read_board added
    board = a[y0 + rim:y1 - rim, x0 + rim:x1 - rim]
    if read_borders(board, n) != (grid, n):
        return None
    colours = region_colours(board, grid)
    vivid = np.array([max(c) - min(c) > 80 and max(c) > 110 for c in colours])[np.array(grid)]
    if min(vivid.mean(0).min(), vivid.mean(1).min()) < .6:   # find_board would not see it either
        return None
    return grid, colours, seen[2]


def solve_board(grid, stars=None, budget=60.0):
    """-> (solutions found, star count); more than one solution means a misread board."""
    n = len(grid)
    order = [stars] if stars else ([1, 2] if n <= 9 else [3, 2] if n >= 14 else [2, 3, 1])
    sols, k = [], None
    for cand in order:
        res = solve(grid, cand, budget=budget)
        if res and (not sols or len(res) < len(sols)):
            sols, k = res, cand
        if len(res) == 1:
            break
    if not sols:
        raise SystemExit(f"ERROR: no solution for {n}x{n} with stars in {order}")
    assert valid(grid, k, sols[0]), "solver produced an invalid solution"
    return sols, k


def run(path, stars=None, size=None, out=None):
    t = time.time()
    if str(path).lower().endswith(".txt"):
        grid = board_from_text(path)
        colours = PALETTE[:len(grid)]
    else:
        grid, colours, _ = read_board(np.asarray(Image.open(path).convert("RGB")), size)
    n = len(grid)
    sols, k = solve_board(grid, stars)
    sol = sols[0]
    dest = Path(out) if out else Path(__file__).resolve().parents[1] / "solved"
    dest.mkdir(parents=True, exist_ok=True)
    png = dest / f"{Path(path).stem.replace('-image', '')}-solved.png"
    render(grid, colours, sol).save(png)
    note = "unique" if len(sols) == 1 else "NOT unique - check the board was read correctly"
    print(f"{n}x{n} {k}-star | {note} | {time.time() - t:.2f}s")
    print(png)
    print("columns per row: " + "  ".join(
        f"{r + 1}:" + ",".join(str(c + 1) for rr, c in sol if rr == r) for r in range(n)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+")
    ap.add_argument("--stars", type=int)
    ap.add_argument("--size", type=int)
    ap.add_argument("--out")
    args = ap.parse_args()
    for p in args.images:
        run(p, args.stars, args.size, args.out)
