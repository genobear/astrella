"""Draws boards, reads them back off a pretend phone screen, and solves them.

Importing the whole app here also catches a missing package before it goes into the exe."""
import sys, unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import app, words                                            # noqa: E401,F401
from solve import PALETTE, read_board, render, solve_board, valid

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


if __name__ == "__main__":
    unittest.main()
