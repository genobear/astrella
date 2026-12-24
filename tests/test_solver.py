"""Draws boards, reads them back off a pretend phone screen, and solves them. Also checks that the
engine starts stopped, remembers its options, and ends when the window goes away.

Importing the whole app here also catches a missing package before it goes into the exe."""
import json, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import engine, watch, words                                  # noqa: E401,F401
from pretend_phone import install
from solve import PALETTE, read_board, render, solve_board, valid
from tournament import LOST, Tournament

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
        self.assertEqual((e.auto, e.tournament), (None, None))
        e.do({"do": "set", "on_top": False, "mode": "fast", "rounds": 7})
        e.do({"do": "set", "queue": True})       # turns auto-solve on too

        e = self.open()
        self.assertEqual((e.auto, e.tournament.limit), ("fast", 7))
        self.assertFalse(e.options["on_top"])
        self.assertIsNone(e.stop)
        self.phone.assert_not_called()

    def test_no_queue_without_solving(self):
        e = self.open()
        e.do({"do": "set", "queue": True})
        e.do({"do": "set", "auto": False})
        self.assertFalse(e.options["queue"])
        self.assertIsNone(e.tournament)

    def test_reads_settings_of_the_old_app(self):
        self.settings.parent.mkdir()
        self.settings.write_text('{"on_top": false, "auto": true, "mode": "fast", '
                                 '"queue": false, "rounds": "2"}')
        options = self.open().options
        self.assertEqual((options["on_top"], options["auto"], options["mode"], options["rounds"]),
                         (False, True, "fast", 2))
        for broken in ("", "[1]", '{"rounds": "many", "mode": 3, "address": null}'):
            self.settings.write_text(broken)
            self.assertEqual(self.open().options, engine.OPTIONS)

    def test_ended_queue_says_why(self):
        e = self.open()
        e.do({"do": "set", "queue": True})
        e.tournament.end("Finished - played 5 tournaments")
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
        """Fast places every star in one long move, so this also needs the reading during it."""
        self.tell(do="set", auto=True, mode="fast", view="live")
        self.tell(do="start")
        board = self.until(lambda n: n["type"] == "board")
        stars = lambda n: {(r, c) for r, row in enumerate(n.get("marks", ()))
                           for c, mark in enumerate(row) if mark == 2}
        self.assertFalse(stars(self.until(lambda n: n["type"] == "marks")))
        answer, seen = {tuple(s) for s in board["stars"]}, []
        while not seen or seen[-1] != answer:
            seen.append(stars(self.until(stars)))
        self.assertGreater(len(seen), 1)
        self.assertTrue(all(some <= answer for some in seen))
        self.engine.stdin.close()
        self.engine.wait(5)

    def test_ends_when_the_window_dies_while_stopped(self):
        self.tell(do="hello")
        self.until(lambda n: n["type"] == "state")
        self.engine.stdin.close()
        self.assertEqual(self.engine.wait(5), 0)


class StopTest(unittest.TestCase):
    def test_no_tap_after_stop(self):
        stop, phone = threading.Event(), mock.Mock()

        def play(watcher, marks, player, touch, mode):
            stop.set()                           # Stop is pressed while it is thinking
            touch([[(1, 1)]], [0])
        watcher = mock.Mock(on_screen=True, status="Solved")
        with mock.patch.object(watch, "play", play), \
                mock.patch.object(watch, "Watcher", return_value=watcher):
            watch.loop(phone, mock.Mock(), stop, lambda: "fast")
        phone.touch.assert_not_called()

    def test_time_stopped_is_not_time_lost(self):
        now = [0]
        queue = Tournament(5, lambda: now[0])
        now[0] = LOST * 10
        queue.resume()
        queue.step([])
        self.assertIsNone(queue.done)


if __name__ == "__main__":
    unittest.main()
