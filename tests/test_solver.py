"""Draws boards, reads them back off a pretend phone screen, and solves them. Also checks that the
engine starts stopped, remembers its options, and ends when the window goes away.

Importing the whole app here also catches a missing package before it goes into the exe."""
import json, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import engine, play, watch, words                                  # noqa: E401,F401
from pretend_phone import install
from solve import PALETTE, read_again, read_board, render, solve_board, valid
from queues import LOST, Ranked, Tournament

ONE_STAR = """
BBBEEEEA
BBBEEEEA
BBEEEECA
BBDEEEEA
HDDEEEEE
HFEEEEEE
HHHHGGGE
HHHHHHHH
"""
THREE_STAR = """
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
"""


def regions(grid):
    """The groups of cells, whatever each one is numbered."""
    groups = {}
    for r, row in enumerate(grid):
        for c, g in enumerate(row):
            groups.setdefault(g, set()).add((r, c))
    return sorted(map(sorted, groups.values()))


class ScreenshotTest(unittest.TestCase):
    def check(self, letters, stars):
        grid = [["ABCDEFGHIJKLMN".index(ch) for ch in row] for row in letters.split()]
        solution = solve_board(grid)[0][0]
        screen = Image.new("RGB", (1080, 2400), (18, 18, 40))
        screen.paste(render(grid, PALETTE, solution), (36, 600))

        read = read_board(np.asarray(screen))[0]
        self.assertEqual(regions(read), regions(grid))
        found, k = solve_board(read)
        self.assertEqual((len(found), k), (1, stars))
        self.assertTrue(valid(grid, k, found[0]))
        self.assertEqual(found[0], solution)

    def test_one_star(self):
        self.check(ONE_STAR, 1)

    def test_three_stars(self):
        self.check(THREE_STAR, 3)


class ThinkingTest(unittest.TestCase):
    """How long a natural game waits, on a pretend clock."""

    def play(self, thinking, cut=False, board=THREE_STAR):
        """-> the waits before obvious moves, those before hard ones, and the stars in each move"""
        grid = [["ABCDEFGHIJKLMN".index(ch) for ch in row] for row in board.split()]
        (solution, *_), k = solve_board(grid)
        n = len(grid)
        marks, waits, obvious, hard, stars = [[0] * n for _ in grid], [], [], [], []

        def wait(seconds):
            waits.append(seconds)
            return cut

        def touch(moves, _):
            cells = [[(int(y * n), int(x * n)) for x, y in m] for m in moves]
            stars.append(len({m[0] for m in cells if cells.count(m) == 2}))
            for move in cells:
                for r, c in move:
                    marks[r][c] = 2 if cells.count(move) == 2 else marks[r][c] or 1
        player = play.Player(touch, wait, lambda: thinking)
        think = player.think

        def timed(how_hard, *rest):
            ended = think(how_hard, *rest)
            (hard if how_hard > play.OBVIOUS else obvious).append(waits[-1])
            return ended
        player.think = timed
        for _ in range(100):
            if not player.step(grid, k, solution, [row[:] for row in marks], "natural") or cut:
                return obvious, hard, stars
        self.fail("it never finished")

    def test_thinks_only_when_nothing_is_obvious(self):
        play.random.seed(1)
        mean = lambda waits: sum(waits) / len(waits)
        runs = {share: self.play(share) for share in (0, 1, 2)}
        for obvious, hard, stars in runs.values():
            self.assertEqual(sum(stars), 42)
            self.assertGreater(max(stars), 1)                # obvious stars go together
            self.assertLess(max(obvious), 1.6)
            self.assertEqual(len(set(hard)), len(hard))      # never the same wait twice
        none, usual, double = (mean(runs[share][1]) for share in (0, 1, 2))
        self.assertLess(none, 1.6)
        self.assertGreater(usual, none + 2)
        self.assertTrue(1.6 < (double - none) / (usual - none) < 2.4)        # a real percentage

    def test_thinks_longer_with_more_stars(self):
        play.random.seed(1)
        self.assertLess(max(self.play(1, board=ONE_STAR)[1]), 3)
        self.assertGreater(max(self.play(1)[1]), 5)

    def test_many_small_steps_do_not_drag(self):
        with mock.patch.dict(play.THINK, {3: (6, 10)}):
            play.random.seed(1)
            hard = self.play(1)[1]
        self.assertLess(sum(hard) - 1.6 * len(hard), 16)

    def test_no_move_when_cut_short(self):
        self.assertEqual(self.play(1, cut=True)[2], [])


class LastSpacesTest(unittest.TestCase):
    """A row, column or colour with only as many empty cells as it still needs stars is obvious."""

    def check(self, board, unit):
        grid = [["ABCDEFGHIJKLMN".index(ch) for ch in row] for row in board.split()]
        (solution, *_), k = solve_board(grid)
        mind, solution = play.Reasoner(grid, k, solution), set(solution)
        mind.obvious = []                        # only this rule may find them
        for cells in getattr(mind, unit):
            for placed in range(k):
                stars = set(sorted(cells & solution)[:placed])
                crosses = cells - solution
                for star in stars:               # already crossed out, so only the rule is left
                    crosses |= mind.near[star]
                found, kind, hard = mind.next(stars, crosses)
                with self.subTest(unit=unit, cells=min(cells), placed=placed):
                    self.assertEqual(kind, play.STAR)
                    self.assertLessEqual(hard, play.OBVIOUS)
                    self.assertTrue(found <= solution - stars)

    def test_all(self):
        for board in ONE_STAR, THREE_STAR:
            for unit in "rows", "cols", "regions":
                self.check(board, unit)


class FingerTest(unittest.TestCase):
    """The pauses between touches."""

    def setUp(self):
        play.random.seed(1)
        self.grid = [["ABCDEFGHIJKLMN".index(ch) for ch in row] for row in THREE_STAR.split()]
        self.solution = solve_board(self.grid)[0][0]

    def player(self, finger):
        self.sent = []
        player = play.Player(lambda *sent: self.sent.append(sent), lambda _: False,
                             finger=lambda: finger)
        player.new_game(self.grid, 3, self.solution)
        return player

    def step(self, mode, finger, plan=None):
        """-> the cells of each touch, and the pause after each"""
        player = self.player(finger)
        if plan:
            player.usual = 0                     # or it would play the whole game to find out
            player.mind.plan = lambda *_: plan
        player.step(self.grid, 3, self.solution, [[0] * 14 for _ in self.grid], mode)
        return player.moves, self.sent[0][1]

    def test_single_xs_take_as_long_as_stars(self):
        rest = sorted({(r, c) for r in range(14) for c in range(14)} - set(self.solution))
        apart = {x for x in rest if x[0] % 3 == 0 and x[1] % 3 == 0}
        moves, pauses = self.step("natural", 1, [(apart, play.CROSS, 0)])
        self.assertEqual({len(m) for m in moves}, {1})
        self.assertGreaterEqual(min(pauses[:-1]), play.REACH[0])
        self.assertGreater(len(set(pauses)), len(pauses) // 2)               # random

    def test_fast_follows_it_too(self):
        total = {finger: sum(self.step("fast", finger)[1]) for finger in (0, 1, 2)}
        self.assertEqual(total[0], 0)
        self.assertTrue(1.7 < total[2] / total[1] < 2.3)
        moves, pauses = self.step("fast", 1)
        for one, two, pause in zip(moves, moves[1:], pauses):
            self.assertEqual(pause == 0, one == two)         # never inside a double tap

    def test_further_takes_slightly_longer(self):
        player = self.player(1)
        mean = lambda there: sum(player.reach((0, 0), there) for _ in range(2000)) / 2000
        near, far = mean((0, 1)), mean((13, 13))
        self.assertTrue(1.3 * near < far < 2.5 * near)

    def test_only_straight_lines_are_swiped(self):
        diagonal = {(i, i) for i in range(5)}
        self.assertEqual({len(s) for s in play.strokes(diagonal, None, True)}, {1})
        line = {(2, c) for c in range(5)}
        self.assertEqual(len(play.strokes(line, None, True)), 1)


class EngineTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name) / "Astrella"
        self.settings, self.phone = home / "settings.json", mock.Mock()
        for name, value in (("HOME", home), ("SETTINGS", self.settings),
                            ("Phone", self.phone), ("loop", mock.Mock())):
            patch = mock.patch.object(engine, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def open(self):
        self.sent = []
        return engine.Engine(self.sent.append)

    def test_opens_stopped(self):
        e = self.open()
        self.assertFalse(e.state()["running"])
        e.do({"do": "start"})
        self.assertTrue(e.state()["running"])
        stop = e.stop
        self.assertFalse(stop.is_set())
        e.do({"do": "stop"})
        self.assertTrue(stop.is_set())
        self.assertFalse(e.state()["running"])

    def test_remembers_options(self):
        e = self.open()
        self.assertEqual((e.auto, e.queued), (None, None))
        e.do({"do": "set", "on_top": False, "mode": "fast", "rounds": 7, "think_percent": 140,
              "finger_percent": 200})
        e.do({"do": "set", "queue": True})       # turns auto-solve on too

        e = self.open()
        self.assertEqual((e.auto, e.queued.limit), ("fast", 7))
        self.assertFalse(e.options["on_top"])
        self.assertEqual(e.options["think_percent"], 140)
        e.do({"do": "set", "think_percent": 999})
        self.assertEqual(e.options["think_percent"], engine.MOST_THINKING)
        self.assertEqual(e.finger(), .5)
        e.do({"do": "set", "finger_percent": 999})
        self.assertEqual(e.finger(), 0)
        e.do({"do": "set", "finger_percent": 0})
        self.assertEqual(e.finger(), 2)
        self.assertIsNone(e.stop)
        self.phone.assert_not_called()

    def test_no_queue_without_solving(self):
        e = self.open()
        e.do({"do": "set", "queue": True})
        e.do({"do": "set", "auto": False})
        self.assertFalse(e.options["queue"])
        self.assertIsNone(e.queued)

    def test_queues_for_one_or_the_other(self):
        e = self.open()
        e.do({"do": "set", "rounds": 2, "races": 9, "queue_for": "ranked"})
        self.assertIsNone(e.queued)              # chosen, but not on
        e.do({"do": "set", "queue": True})
        self.assertEqual((type(e.queued), e.queued.limit), (Ranked, 9))
        queued = e.queued
        e.do({"do": "set", "queue_for": "tournament", "races": 3})       # fixed while it is on
        self.assertIs(e.queued, queued)
        self.assertEqual((e.options["queue_for"], e.options["races"]), ("ranked", 9))
        self.assertIs(type(self.open().queued), Ranked)      # remembered
        e.do({"do": "set", "queue": False})
        e.do({"do": "set", "queue_for": "tournament"})
        e.do({"do": "set", "queue": True})
        self.assertEqual((type(e.queued), e.queued.limit), (Tournament, 2))

    def test_reads_settings_of_the_old_app(self):
        self.settings.parent.mkdir()
        self.settings.write_text('{"on_top": false, "auto": true, "mode": "fast", '
                                 '"queue": true, "rounds": "2"}')
        options = self.open().options
        self.assertEqual((options["on_top"], options["auto"], options["mode"], options["rounds"]),
                         (False, True, "fast", 2))
        self.assertEqual((options["queue"], options["queue_for"]), (True, "tournament"))
        for broken in ("", "[1]", '{"rounds": "many", "mode": 3, "queue_for": [], "think_percent": "x", '
                       '"finger_percent": null}'):
            self.settings.write_text(broken)
            self.assertEqual(self.open().options, engine.OPTIONS)

    def test_ended_queue_says_why(self):
        e = self.open()
        e.do({"do": "set", "queue": True})
        e.queued.end("Finished - played 5 tournaments")
        e.update()
        self.assertFalse(self.sent[-1]["options"]["queue"])
        self.assertTrue(self.sent[-1]["note"]["good"])

    def test_news_after_stop_is_dropped(self):
        e = self.open()
        e.do({"do": "start"})
        while not engine.loop.called:
            time.sleep(.01)
        emit = engine.loop.call_args[0][1]
        e.do({"do": "stop"})
        emit(True, "Solved", None, "")
        e.events.get()()
        self.assertEqual(e.status, "Stopped")


class RankedTest(unittest.TestCase):
    """The words are as Windows reads them on a real phone."""
    MENU = ["1357", "Daily puzzle", "Quick game", "Done today", "Play", "2143", "Ranked",
            "Leagues & ranking \u2022 ELO", "SINGULARITY", "Play", "The Mine", "Tournament", "Play"]
    LOBBY = ["Menu", "* RANKED", "SINGULARITY", "2143", "Playing on 14x14 \u2022 3*",
             "LEAGUE REWARDS", "Unlock 14x14", "Find match"]
    SEARCH = ["Finding an opponent...", "Matching by ELO", "Cancel search"]
    RESULT = ["You won!", "FASTER THAN YOUR OPPONENT", "YOU", "ASTRO-3", "vs", "2143 2152", "+9",
              "Level up!", "See more", "Race again", "Back to Ranked"]

    def setUp(self):
        self.now = 0
        self.queue = Ranked(2, lambda: self.now)

    def see(self, screen, after=3):
        """-> the button pressed, if any"""
        self.now += after
        self.status, point = self.queue.step([(t, (0, i, 10, i)) for i, t in enumerate(screen)])
        return point and screen[int(point[1])]

    def test_races_until_the_limit(self):
        self.assertEqual(self.see(self.MENU), "Ranked")
        self.assertEqual(self.see(self.LOBBY), "Find match")
        self.assertIsNone(self.see(self.LOBBY, .5))          # give it time to react
        for _ in range(20):
            self.assertIsNone(self.see(self.SEARCH, 10))     # however long it takes
        self.assertEqual(self.status, "Race 1 of 2 - finding an opponent")
        self.queue.playing()
        self.assertEqual(self.see(self.RESULT), "Race again")
        self.assertEqual(self.see(self.RESULT), "Race again")            # the first press missed
        self.assertEqual(self.queue.finished, 1)             # but it is still one race
        self.see(self.SEARCH)
        self.queue.playing()
        self.assertIsNone(self.see(self.RESULT))
        self.assertEqual(self.queue.done, "Finished - played 2 races")

    def test_starting_on_an_old_result(self):
        self.assertEqual(self.see(self.RESULT), "Race again")
        self.assertEqual(self.queue.finished, 0)

    def test_unknown_screen(self):
        self.assertIsNone(self.see(["Something new", "OK"], LOST - 1))
        self.assertIsNone(self.queue.done)
        self.see(["Something new", "OK"], 2)
        self.assertTrue(self.queue.done.startswith("Stopped"))

    def test_never_enters_a_tournament(self):
        for screen in (["Enter the tournament for 8", "Enter"], ["Another tournament"]):
            self.assertIsNone(self.see(screen))


class ProcessTest(unittest.TestCase):
    """The real engine, as the window runs it, playing on the pretend phone."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.engine = subprocess.Popen(
            [sys.executable, engine.__file__], env=install(folder.name),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(self.engine.stdout.close)
        self.addCleanup(self.engine.kill)
        limit = threading.Timer(30, self.engine.kill)        # never wait for news for ever
        limit.start()
        self.addCleanup(limit.cancel)

    def tell(self, **command):
        self.engine.stdin.write(json.dumps(command).encode() + b"\n")
        self.engine.stdin.flush()

    def until(self, found):
        for line in self.engine.stdout:
            news = json.loads(line)
            if found(news):
                return news
        self.fail("the engine ended")

    def taps(self):
        return (self.folder / "taps.log").read_text()

    def test_plays_and_ends_with_the_window(self):
        self.tell(do="hello")
        self.assertFalse(self.until(lambda n: n["type"] == "state")["running"])
        self.tell(do="set", auto=True, mode="natural")
        self.tell(do="start")
        board = self.until(lambda n: n["type"] == "board")
        self.assertEqual((len(board["grid"]), board["level"], len(board["stars"])), (14, 3, 42))
        end = time.time() + 20
        while not self.taps() and time.time() < end:
            time.sleep(.05)
        self.assertTrue(self.taps())

        self.engine.stdin.close()                # what happens when the window closes or crashes
        self.engine.wait(5)
        time.sleep(2.5)                          # a move already sent to the phone still lands
        before = self.taps()
        time.sleep(2)
        self.assertEqual(self.taps(), before)

    def test_live_board_follows_the_phone(self):
        """At full speed every star is in one long move, and each has to show as it is placed."""
        self.tell(do="set", auto=True, mode="fast", view="live", finger_percent=300)
        self.tell(do="start")
        started = time.time()
        board = self.until(lambda n: n["type"] == "board")
        self.assertTrue(started - 1 < board["began"] < time.time())
        stars = lambda n: {(r, c) for r, row in enumerate(n.get("marks", ()))
                           for c, mark in enumerate(row) if mark == 2}
        self.assertFalse(stars(self.until(lambda n: n["type"] == "marks")))
        answer, seen = {tuple(s) for s in board["stars"]}, []
        while not seen or seen[-1] != answer:
            seen.append(stars(self.until(stars)))
        self.assertEqual([len(some) for some in seen], list(range(1, 43)))
        self.assertTrue(all(some <= answer for some in seen))
        self.engine.stdin.close()
        self.engine.wait(5)

    def test_ends_when_the_window_dies_while_stopped(self):
        self.tell(do="hello")
        self.until(lambda n: n["type"] == "state")
        self.engine.stdin.close()
        self.assertEqual(self.engine.wait(5), 0)


def pretend_watcher():
    return mock.Mock(on_screen=True, status="Solved", **{"marks.return_value": None})


class ReadAgainTest(unittest.TestCase):
    """The quick look at a board already read must never mistake something else for it."""

    def setUp(self):
        self.grid = [["ABCDEFGHIJKLMN".index(ch) for ch in row] for row in THREE_STAR.split()]
        self.solution = solve_board(self.grid)[0][0]
        self.seen = read_board(self.screen(self.solution))

    def screen(self, stars, grid=None, at=(36, 600)):
        screen = Image.new("RGB", (1080, 2400), (18, 18, 40))
        screen.paste(render(grid or self.grid, PALETTE, stars), at)
        return np.asarray(screen)

    def test_same_board_with_other_marks(self):
        now = self.screen(self.solution[:9])
        self.assertEqual(read_again(now, self.seen), read_board(now))

    def test_anything_else(self):
        board = self.screen(self.solution)
        covered = board.copy()
        covered[1000:1300, 200:880] = 240
        other = [row[::-1] for row in self.grid]
        for name, now in (("dimmed", (board * .4).astype(np.uint8)), ("covered", covered),
                          ("moved", self.screen(self.solution, at=(36, 700))),
                          ("other board", self.screen([], other)),
                          ("gone", np.zeros_like(board))):
            with self.subTest(name):
                self.assertIsNone(read_again(now, self.seen))


    def test_agrees_with_a_full_read_while_fading(self):
        board = self.screen(self.solution)
        for light in np.arange(.2, 1, .05):
            now = (board * light).astype(np.uint8)
            again = read_again(now, self.seen)
            with self.subTest(light=light):
                if again:
                    self.assertEqual(again, read_board(now))


class ShownTest(unittest.TestCase):
    """Auto-solve's marks show at once, and the screen corrects them."""

    def setUp(self):
        self.told, self.now = [], 10
        clock = mock.patch.object(watch.time, "time", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.shown = watch.Shown(self.told.append)
        self.shown.read([[0, 0, 0]], 9)
        self.shown.make([(0, 1)], 2)             # at 10

    def test_shows_at_once(self):
        self.assertEqual(self.told, [[[0, 0, 0]], [[0, 2, 0]]])

    def test_picture_from_before_the_tap(self):
        for taken in (9.5, 9.8, 9.9):            # however many: only the player's X is news
            self.shown.read([[1, 0, 0]], taken)
        self.assertEqual(self.told[-1], [[1, 2, 0]])

    def test_missed_tap_goes_after_two_reads(self):
        self.shown.read([[0, 0, 0]], 11)
        self.assertEqual(self.told[-1], [[0, 2, 0]])
        self.shown.read([[0, 0, 0]], 12)
        self.assertEqual(self.told[-1], [[0, 0, 0]])

    def test_once_seen_the_screen_decides(self):
        self.shown.read([[0, 2, 0]], 11)
        self.shown.read([[0, 0, 0]], 10.5)       # an older picture that took longer to arrive
        self.assertEqual(self.told[-1], [[0, 2, 0]])
        self.shown.read([[0, 1, 0]], 12)         # changed by the player
        self.assertEqual(self.told[-1], [[0, 1, 0]])

    def test_nothing_is_left_of_the_last_board(self):
        self.shown.new_board(11)
        self.shown.make([(0, 0)], 1)             # not read yet: there is nothing to add it to
        self.shown.read([[0, 0, 0]], 11)
        self.assertEqual(self.told[-1], [[0, 0, 0]])

    def test_reads_on_while_thinking(self):
        stop, seen = threading.Event(), []

        def play(watcher, marks, player, touch, _):
            player.wait(1.2)
            stop.set()
        watcher = pretend_watcher()
        watcher.glance.return_value = [[1]]
        with mock.patch.object(watch.time, "time", time.monotonic), \
                mock.patch.object(watch, "play", play), \
                mock.patch.object(watch, "Watcher", return_value=watcher):
            watch.loop(mock.Mock(), mock.Mock(), stop, lambda: "natural", seen=seen.append,
                       live=lambda: True)
        self.assertIn([[1]], seen)


class TouchTest(unittest.TestCase):
    def phone(self, script):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        phone = watch.Phone.__new__(watch.Phone)
        phone.adb, phone.serial = str(Path(folder.name) / "adb.bat"), "pretend"
        Path(phone.adb).write_text("@echo off\n" + script)
        return phone

    def test_says_which_are_done(self):
        done = []
        self.phone("echo touched 0\necho touched 2\n").touch([[(1, 1)]] * 3, [0] * 3, done.append)
        self.assertEqual(done, [0, 2])

    def test_problems(self):
        for script, problem in (("echo java.lang.SecurityException: no 1>&2\nexit 255", "blocks"),
                                ("exit 1", "Lost the phone")):
            with self.subTest(problem), self.assertRaisesRegex(watch.PhoneError, problem):
                self.phone(script).touch([[(1, 1)]], [0])


class StopTest(unittest.TestCase):
    def test_no_tap_after_stop(self):
        stop, phone = threading.Event(), mock.Mock()

        def play(watcher, marks, player, touch, mode):
            stop.set()                           # Stop is pressed while it is thinking
            touch([[(1, 1)]], [0])
        watcher = pretend_watcher()
        with mock.patch.object(watch, "play", play), \
                mock.patch.object(watch, "Watcher", return_value=watcher):
            watch.loop(phone, mock.Mock(), stop, lambda: "fast")
        phone.touch.assert_not_called()

    def test_no_tap_if_the_board_went_while_thinking(self):
        for still_there in (True, False):
            stop, phone = threading.Event(), mock.Mock()

            def play(watcher, marks, player, touch, mode):
                player.wait(1.1)
                touch([[(1, 1)]], [0])
                stop.set()
            watcher = pretend_watcher()
            watcher.glance.return_value = [[0]] if still_there else None
            with mock.patch.object(watch, "play", play), \
                    mock.patch.object(watch, "Watcher", return_value=watcher):
                watch.loop(phone, mock.Mock(), stop, lambda: "natural")
            self.assertEqual(phone.touch.called, still_there)

    def test_no_tap_if_the_board_went_during_a_long_move(self):
        now, stop, phone = [0], threading.Event(), mock.Mock()

        def tapped(moves, pauses, _):
            now[0] += sum(pauses)

        def play(watcher, marks, player, touch, mode):
            touch([[(1, 1)]] * 20, [1] * 20)
            stop.set()
        phone.touch.side_effect = tapped
        watcher = pretend_watcher()
        watcher.glance.return_value = None
        with mock.patch.object(watch.time, "time", lambda: now[0]), \
                mock.patch.object(watch, "play", play), \
                mock.patch.object(watch, "Watcher", return_value=watcher):
            watch.loop(phone, mock.Mock(), stop, lambda: "fast")
        self.assertEqual(phone.touch.call_count, 4)          # looks again once 3 seconds are over

    def test_thinking_is_not_time_lost_in_the_queue(self):
        now, stop = [0], threading.Event()
        queue = Tournament(5, lambda: now[0])

        def play(*_):
            now[0] += LOST * 2
            stop.set()
        watcher = pretend_watcher()
        with mock.patch.object(watch, "play", play), \
                mock.patch.object(watch, "Watcher", return_value=watcher):
            watch.loop(mock.Mock(), mock.Mock(), stop, lambda: "natural", lambda: queue)
        queue.step([])                           # the race ended meanwhile: nothing known yet
        self.assertIsNone(queue.done)

    def test_stops_during_a_long_move(self):
        stars = [[(i // 2, 0)] for i in range(18)]           # nine double taps
        pauses = [0, .3] * 9
        sent = list(watch.pieces(stars, pauses))
        self.assertEqual(sum((moves for moves, _ in sent), []), stars)
        self.assertTrue(all(len(moves) % 2 == 0 for moves, _ in sent))       # none cut in half
        self.assertGreater(len(sent), 2)
        self.assertEqual(len(list(watch.pieces(stars, [0] * 18))), 1)        # fast: all at once

        stop, phone = threading.Event(), mock.Mock()
        phone.touch.side_effect = lambda *_: stop.set()      # Stop is pressed during the first
        watcher = pretend_watcher()
        with mock.patch.object(watch, "play", lambda w, m, p, touch, mode: touch(stars, pauses)), \
                mock.patch.object(watch, "Watcher", return_value=watcher):
            watch.loop(phone, mock.Mock(), stop, lambda: "natural")
        phone.touch.assert_called_once()

    def test_switching_off_cuts_the_thinking(self):
        """Also when it was switched just before."""
        stop, mode, cut = threading.Event(), ["natural"], []

        def play(watcher, marks, player, touch, _):
            mode[0] = None
            cut.append(player.wait(5))
            stop.set()
        watcher = pretend_watcher()
        began = time.time()
        with mock.patch.object(watch, "play", play), \
                mock.patch.object(watch, "Watcher", return_value=watcher):
            watch.loop(mock.Mock(), mock.Mock(), stop, lambda: mode[0])
        self.assertEqual(cut, [True])
        self.assertLess(time.time() - began, 2)

    def test_time_stopped_is_not_time_lost(self):
        now = [0]
        queue = Tournament(5, lambda: now[0])
        now[0] = LOST * 10
        queue.resume()
        queue.step([])
        self.assertIsNone(queue.done)


if __name__ == "__main__":
    unittest.main()
