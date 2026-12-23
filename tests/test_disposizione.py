"""python3 -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "overlay/usr/local/lib/byssos"))
from disposizione import disponi  # noqa: E402

AREA = (252, 80, 1176, 808)
SPAZIO = 12


class Disposizione(unittest.TestCase):
    def test_mai_sovrapposte_e_sempre_dentro(self):
        ax, ay, aw, ah = AREA
        for modo in ("principale", "colonne"):
            for n in range(1, 9):
                r = disponi(modo, n, AREA, SPAZIO)
                self.assertEqual(len(r), n)
                for x, y, w, h in r:
                    self.assertGreater(min(w, h), 0)
                    self.assertTrue(ax <= x and ay <= y and x + w <= ax + aw and y + h <= ay + ah)
                for i, a in enumerate(r):
                    for b in r[i + 1:]:
                        separate = (a[0] + a[2] + SPAZIO <= b[0] or b[0] + b[2] + SPAZIO <= a[0]
                                    or a[1] + a[3] + SPAZIO <= b[1] or b[1] + b[3] + SPAZIO <= a[1])
                        self.assertTrue(separate, (modo, n, a, b))

    def test_riempie_tutta_l_area(self):
        for modo in ("principale", "colonne"):
            for n in range(1, 9):
                r = disponi(modo, n, AREA, SPAZIO)
                self.assertEqual(max(x + w for x, _, w, _ in r), AREA[0] + AREA[2])
                self.assertEqual(max(y + h for _, y, _, h in r), AREA[1] + AREA[3])

    def test_la_prima_e_la_piu_grande(self):
        r = disponi("principale", 3, AREA, SPAZIO)
        self.assertEqual(max(r, key=lambda q: q[2] * q[3]), r[0])

    def test_una_sola_e_libera(self):
        self.assertEqual(disponi("una", 3, AREA, SPAZIO), [AREA] * 3)
        self.assertEqual(disponi("libera", 3, AREA, SPAZIO), [])
        self.assertEqual(disponi("colonne", 0, AREA, SPAZIO), [])


if __name__ == "__main__":
    unittest.main()
