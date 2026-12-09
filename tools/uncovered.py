"""Opaque areas of a picture that no piece rectangle of the program's tables covers (drawn by the program with
direct coordinates, or unused): their boxes, to translate as well.

  python -X utf8 tools/uncovered.py TXD00004.DAT 11
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import picedit  # noqa: E402
import pieces  # noqa: E402


def runs(v, gap):
    """(start, end) of True runs in v, joining runs separated by fewer than gap False."""
    out, start, last = [], None, None
    for i, x in enumerate(v):
        if x:
            if start is None:
                start = i
            elif i - last > gap + 1:
                out.append((start, last + 1))
                start = i
            last = i
    if start is not None:
        out.append((start, last + 1))
    return out


def boxes(name, tex, gap=3):
    p = picedit.Picture(name, tex)
    a = p.prgba[p.px][..., 3] > 0
    for r, *_ in pieces.skeleton(name, tex):
        x, y, w, h = r
        a[y:y + h, x:x + w] = False
    out = []
    for y0, y1 in runs(a.any(1), 0):
        for x0, x1 in runs(a[y0:y1].any(0), gap):
            if a[y0:y1, x0:x1].sum() >= 12:
                ys = np.nonzero(a[y0:y1, x0:x1].any(1))[0]
                out.append([int(x0), int(y0 + ys[0]), int(x1 - x0), int(ys[-1] - ys[0] + 1)])
    return out


if __name__ == "__main__":
    for b in boxes(sys.argv[1], int(sys.argv[2])):
        print(b)
