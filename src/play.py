"""Plays a solved board on the phone, either straight away or the way a person would.

Everything works from the board as it is on screen right now, one move per frame, so missed
taps, taps made by the user and marks the game adds by itself all sort themselves out.
"""
import math, random

import numpy as np

EMPTY, CROSS, STAR = 0, 1, 2
OBVIOUS = .05                    # steps up to this hard are seen at once, without thinking
STUCK = 12                       # moves in a row that change nothing before giving up
SETTLE = 0.2                    # let the game draw a tap before the screen is read again


# where the four arms of an X fall in a 50x50 cell, for each place its centre may be
_ARM = np.arange(2, 8)
_SPOTS = [[(cy + dy * _ARM, cx + dx * _ARM) for dy in (-1, 1) for dx in (-1, 1)]
          for cy in range(20, 32) for cx in range(20, 32)]
_ROWS = np.array([[arm[0] for arm in spot] for spot in _SPOTS])
_COLS = np.array([[arm[1] for arm in spot] for spot in _SPOTS])


def cross_score(cell, colour):
    """0 to 1: how much of the weakest arm of an X is there. Zone letters lack some arm."""
    at = (np.arange(50) + .5) / 50
    small = cell[(at * cell.shape[0]).astype(int)][:, (at * cell.shape[1]).astype(int)]
    dark = small.astype(int).sum(2) < sum(colour) * .75
    return dark[_ROWS, _COLS].mean(2).min(1).max()


def read_marks(board, grid, colours):
    """What is in each cell: EMPTY, CROSS or STAR."""
    n = len(grid)
    h, w = board.shape[:2]
    marks = []
    for r in range(n):
        row = []
        for c in range(n):
            cell = board[int(r * h / n):int((r + 1) * h / n), int(c * w / n):int((c + 1) * w / n)]
            y, x = cell.shape[:2]
            p = cell[int(.32 * y):int(.72 * y), int(.28 * x):int(.72 * x)].reshape(-1, 3)
            gold = ((p[:, 0] > 215) & (p[:, 1] > 140)).mean()
            row.append(STAR if gold > .1 else
                       CROSS if cross_score(cell, colours[grid[r][c]]) > .75 else EMPTY)
        marks.append(row)
    return marks


# -------------------------------------------------------------- reasoning ----
def neighbours(cell, n):
    r, c = cell
    return {(rr, cc) for rr in range(max(0, r - 1), min(n, r + 2))
            for cc in range(max(0, c - 1), min(n, c + 2))} - {cell}


class Reasoner:
    """Finds the next thing a person would spot on a board."""

    def __init__(self, grid, k, solution):
        self.n, self.k, self.solution = len(grid), k, set(solution)
        n = range(self.n)
        self.regions = [{(r, c) for r in n for c in n if grid[r][c] == g} for g in n]
        self.rows = [{(r, c) for c in n} for r in n]
        self.cols = [{(r, c) for r in n} for c in n]
        self.near = {(r, c): neighbours((r, c), self.n) for r in n for c in n}
        self.every = set(self.near)
        only = [self.ways(g, k, 1) for g in sorted(self.regions, key=lambda g: (len(g), min(g)))]
        self.obvious = [set(w[0]) for w in only if w]

    def ways(self, cells, need, limit=400):
        """Every way to put `need` non-touching stars in `cells`, or None if there are lots."""
        cells, out = sorted(cells), []

        def rec(start, chosen):
            if len(chosen) == need:
                out.append(chosen)
                return len(out) <= limit
            for i in range(start, len(cells)):
                if not any(cells[i] in self.near[s] for s in chosen):
                    if not rec(i + 1, chosen + [cells[i]]):
                        return False
            return True
        return out if rec(0, []) else None

    def next(self, stars, crosses):
        """-> (cells, STAR or CROSS, how hard it was to see from 0 to 1)"""
        free = self.every - stars - crosses
        units = self.regions + self.rows + self.cols

        # colours whose shape alone only fits one set of stars: these come before anything else
        for stars_here in self.obvious:
            if stars_here - stars:
                return stars_here - stars, STAR, 0.05

        # X out what the stars already placed rule out, one star at a time
        ruled_out = set()
        for s in stars:
            ruled_out |= self.near[s] & free
        for u in units:
            if len(u & stars) == self.k:
                ruled_out |= u & free
        nearly_done = len(self.solution - stars) <= 1 + self.n * self.k // 8
        if ruled_out and not nearly_done:
            return ruled_out, CROSS, 0.0
        free -= ruled_out

        # rows, columns and colours with just enough empty cells left, and colours with only one way
        need = [(u, self.k - len(u & stars)) for u in units]
        need = [(u & free, left, i < self.n) for i, (u, left) in enumerate(need) if left]
        for cells, left, colour in need:
            ways = [cells] if len(cells) == left else colour and self.ways(cells, left, 1)
            if ways:
                return set(ways[0]), STAR, 0.05
        if ruled_out:
            return ruled_out, CROSS, 0.0

        # a colour left with one row or column claims it, and the other way round
        colours = [(cells, left) for cells, left, colour in need if colour]
        for lines in (self.rows, self.cols):
            for line in lines:
                left = self.k - len(line & stars)
                for cells, wanted in colours:
                    if left and wanted == left:
                        extra = (line & free) - cells if cells <= line else (
                            cells - line if line & free <= cells else None)
                        if extra:
                            return extra, CROSS, 0.1

        # the row, column or colour with the fewest ways left to fill it
        best = None
        for cells, left, _ in need:
            ways = self.ways(cells, left)
            if not ways:
                continue
            certain = set.intersection(*map(set, ways))
            blocked = set.intersection(
                *({x for s in w for x in self.near[s]} | (cells - set(w)) for w in ways)) & free
            if (certain or blocked) and (best is None or len(ways) < best[0]):
                best = (len(ways), certain, blocked)
        if best and best[0] <= 12:
            return self.answer(best[1], best[2], .1 + best[0] / 24)

        # a few colours together fill a few rows or columns, and the other way round
        for size in range(2, self.n // 2 + 1):
            for lines in (self.rows, self.cols):
                for i in range(self.n - size + 1):
                    band = set().union(*lines[i:i + size])
                    left = size * self.k - len(band & stars)
                    inside = [c for c in colours if c[0] <= band]
                    if inside and sum(w for _, w in inside) == left:
                        extra = (band & free).difference(*(c for c, _ in inside))
                        if extra:
                            return extra, CROSS, min(1, .4 + size * .1)
                    touching = [c for c in colours if c[0] & band]
                    if sum(w for _, w in touching) == left:
                        extra = set().union(*(c for c, _ in touching)) - band
                        if extra:
                            return extra, CROSS, min(1, .5 + size * .1)
        if best:
            return self.answer(best[1], best[2], .9)

        # "if a star went here, that one could not be filled"
        for cell in sorted(free - self.solution, key=lambda x: (abs(x[0] - self.n / 2), x)):
            left = free - self.near[cell] - {cell}
            for u in units:
                need = self.k - len(u & stars) - (cell in u)
                if need > 0 and self.ways(u & left, need, limit=0) == []:
                    return {cell}, CROSS, 1.0

        # out of simple arguments: take the best-looking star
        rest = self.solution - stars
        star = min(rest, key=lambda s: (min(len(u & free) for u in units if s in u), s))
        return {star}, STAR, 1.0

    def plan(self, stars, crosses, most):
        """The next thing to spot plus whatever simply follows from it, up to `most` cells."""
        stars, crosses, moves, count = set(stars), set(crosses), [], 0
        while stars != self.solution and count < most:
            cells, kind, hard = self.next(stars, crosses)
            if moves and hard > OBVIOUS:
                break
            assert all((x in self.solution) == (kind == STAR) for x in cells), "bad deduction"
            (stars if kind == STAR else crosses).update(cells)
            moves.append((cells, kind, hard))
            count += len(cells)
        return moves

    def weigh(self, stars, crosses, most):
        """How much there is left to work out: the weights of all the steps from here together."""
        stars, crosses, total = set(stars), set(crosses), 0
        while stars != self.solution:
            moves = self.plan(stars, crosses, most)
            total += weight(moves[0][2])
            for cells, kind, _ in moves:
                (stars if kind == STAR else crosses).update(cells)
        return total

    @staticmethod
    def answer(certain, blocked, hard):
        return (certain, STAR, hard) if certain else (blocked, CROSS, hard)


# ---------------------------------------------------------------- playing ----
# For each number of stars: about how many seconds a natural game thinks when no move is obvious, and
# the most it thinks in a whole game, for boards that need a lot of small steps
THINK = {1: (1.2, 12), 2: (4, 35), 3: (6, 100)}

# Seconds a finger usually takes from one touch to the next, and how many more to cross the board
REACH, ACROSS = (.1, .3), .15


def weight(hard):
    """How long to think about a step this hard, where 1 is usual: nothing for an obvious one."""
    return .8 + 1.2 * hard if hard > OBVIOUS else 0


def strokes(cells, at, drags):
    """Split cells into the finger movements a person would make: lines first, then taps."""
    left, out = set(cells), []
    far = lambda a, b: (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2
    while left:
        best = []
        for r, c in sorted(left) if drags else ():
            for dr, dc in ((0, 1), (1, 0)):
                run = [(r, c)]
                while (run[-1][0] + dr, run[-1][1] + dc) in left:
                    run.append((run[-1][0] + dr, run[-1][1] + dc))
                if len(run) > max(2, len(best)):
                    best = run
        at = at or min(left)
        if best:
            if far(at, best[-1]) < far(at, best[0]):
                best.reverse()
        else:
            best = [min(left, key=lambda x: (far(x, at), x))]
        out.append(best)
        left -= set(best)
        at = best[-1]
    return out


class Player:
    """One step() per frame. `touch(strokes, pauses)` gets lists of (x, y) board fractions, each
    followed by a pause: one point is a tap, several are a drag. In the game a tap makes an X
    (or clears one), a double tap a star, and a drag a line of X's.
    `wait(seconds)` is true if it was cut short. `thinking()` is how long a natural game thinks
    when no move is obvious, where 1 is as long as THINK says. `finger()` is how long the finger
    takes from one touch to the next, where 1 is as long as REACH says and 0 is no time at all."""

    def __init__(self, touch, wait, thinking=lambda: 1, finger=lambda: 1):
        self.touch, self.wait, self.drags = touch, wait, True
        self.thinking, self.finger = thinking, finger
        self.new_game(None, None, ())

    def new_game(self, grid, k, solution):
        self.grid, self.solution = grid, set(solution)
        self.mind = Reasoner(grid, k, solution) if grid else None
        self.before, self.stuck, self.at, self.moves, self.makes = None, 0, None, [], []
        self.crossed, self.dragged, self.assumed = set(), set(), set()
        self.starred, self.failed, self.checked = set(), {}, False
        self.usual = None                        # seconds to think about a step of weight 1

    def step(self, grid, k, solution, marks, mode):
        """Make one move. -> status text, or None when there is nothing to do."""
        if grid != self.grid:
            self.new_game(grid, k, solution)
        n = len(grid)
        empty, crosses, stars = ({(r, c) for r in range(n) for c in range(n) if marks[r][c] == s}
                                 for s in (EMPTY, CROSS, STAR))
        self.moves = []
        if stars == self.solution:
            return None
        if self.before is not None:
            if self.starred - stars and not self.checked:
                self.checked = True              # maybe just not drawn yet: look once more
                self.wait(.2)
                return "Solving..."
            self.stuck = self.stuck + 1 if marks == self.before else 0
            if self.stuck > STUCK:
                return "Taps are not reaching the game - turn Auto-solve off and on to retry"
        self.checked = False

        # A double tap that left no star may be sitting on an X that cannot be seen, so retries
        # go: a single tap to clear it, then two more double taps, and round again
        for x in self.starred - stars:
            self.failed[x] = self.failed.get(x, 0) + 1

        # An X that was made but cannot be seen is taken as done: a second tap would clear it
        if self.dragged and self.dragged <= empty:
            self.drags = False                   # dragging does nothing here: tap instead
            self.crossed -= self.dragged
        self.assumed |= self.crossed
        crosses |= self.assumed - stars - self.solution

        # a wrong mark gets a single tap, then the next frame decides again
        wrong = (stars - self.solution) | (crosses & self.solution)
        if mode == "fast":
            plan = [(self.solution - stars - wrong, STAR, 0)]
        elif wrong:
            plan = []
        else:
            most = 8 if k > 1 else 6 + n
            if self.usual is None:
                each, game = THINK.get(k, THINK[3])
                self.usual = min(each, game / max(1, self.mind.weigh(stars, crosses, most)))
            plan = self.mind.plan(stars, crosses, most)
            if self.think(plan[0][2], k, not stars and not crosses):
                return "Solving..."              # stopped or switched while thinking

        moves = [[x] for x in sorted(wrong)]
        makes = [EMPTY] * len(wrong)             # what each touch leaves there, or None if unsure
        self.crossed, self.dragged, self.starred = set(), set(), set()
        for cells, kind, _ in plan:
            for m in strokes(cells, self.at, self.drags and kind == CROSS):
                self.at = m[-1]
                double = kind == STAR and self.failed.get(m[0], 0) % 3 != 1
                moves += [m] * (2 if double else 1)
                makes += [None, STAR] if double else [CROSS if kind == CROSS else None]
                if len(m) > 1:
                    self.dragged |= set(m)
            if kind == STAR:
                self.starred |= cells
            else:
                self.crossed |= cells
        # nothing inside a double tap, and always a little after clearing a wrong mark
        pauses = [0 if one == two else max(.1 if i < len(wrong) else 0, self.reach(one[-1], two[0]))
                  for i, (one, two) in enumerate(zip(moves, moves[1:]))] + [0]
        self.moves, self.makes, self.before = moves, makes, marks
        self.touch([[((c + .5) / n, (r + .5) / n) for r, c in m] for m in moves], pauses)
        self.wait(SETTLE)
        return "Solving..."

    def reach(self, here, there):
        """Seconds to move the finger from one cell to another: a bit longer when it is further."""
        far = math.dist(here, there) / len(self.grid)
        return self.finger() * (random.uniform(*REACH) + ACROSS * far)

    def think(self, hard, k, opening):
        """Pause before a step: a moment for an obvious one, longer when there is something to work
        out, and never the same twice. -> true if cut short"""
        pause = random.uniform(.7, 1.2) if opening else random.uniform(.2, .5 * k)
        return self.wait(pause + self.usual * self.thinking() * weight(hard)
                         * random.uniform(.4, 1.6))
