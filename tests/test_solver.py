"""Draws boards, reads them back off a pretend phone screen, and solves them. Also opens the window
to check that it starts stopped and remembers its options.

Importing the whole app here also catches a missing package before it goes into the exe."""
import sys, tempfile, threading, tkinter, unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import app, watch, words                                     # noqa: E401,F401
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


class WindowTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "Astrella"
        self.phone = mock.Mock()
        for name, value in (("HOME", self.home), ("SETTINGS", self.home / "settings.json"),
                            ("Phone", self.phone), ("loop", mock.Mock())):
            patch = mock.patch.object(app, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def open(self):
        root = tkinter.Tk()
        root.withdraw()
        return app.App(root)

    def test_opens_stopped(self):
        window = self.open()
        self.assertIsNone(window.stop)
        self.assertEqual(window.connect_button["text"], "Start")
        window.toggle()
        self.assertFalse(window.stop.is_set())
        self.assertEqual(window.connect_button["text"], "Stop")
        stop = window.stop
        window.toggle()
        self.assertTrue(stop.is_set())
        self.assertEqual(window.connect_button["text"], "Start")
        window.close()

    def test_remembers_options(self):
        window = self.open()
        self.assertEqual((window.auto, window.tournament), (None, None))
        window.on_top.set(False)
        window.auto_mode.set("fast")
        window.rounds.delete(0, "end")
        window.rounds.insert(0, "7")
        window.queue_on.set(True)
        window.set_queue()                       # turns auto-solve on too
        window.close()

        window = self.open()
        self.assertEqual((window.auto, window.tournament.limit), ("fast", 7))
        self.assertFalse(window.on_top.get())
        self.assertIsNone(window.stop)
        self.phone.assert_not_called()
        window.close()


class StopTest(unittest.TestCase):
    def test_no_tap_after_stop(self):
        stop, phone = threading.Event(), mock.Mock()

        def play(watcher, player, touch, mode):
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
