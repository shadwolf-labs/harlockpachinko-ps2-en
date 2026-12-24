"""Finds on which pictures the burned-in Japanese shows in every movie of the translation, for tools/overlay.py ->
script/overlay.json (picture numbers and rows only). Needs the original .iso and ffmpeg; about a minute.

  subs    {clip: [[first, last picture, top row, bottom row of the bar], ...]}
  cards   {clip: [pictures, picture where the card has settled or null]}
  banners {clip: [first, last, [x0, y0, x1, y1]]}   (kept as they are when already in the file: set by eye)
  long    {clip: [[settled, last picture before the wipe], ...]}

  python -X utf8 tools/overlay_scan.py
"""
import json
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "ps2"))
import moviefix  # noqa: E402
from game import ROOT  # noqa: E402

OUT = os.path.join(ROOT, "script", "overlay.json")
BAR = (288, 316)                     # covers the game's own subtitle letters (rows 290-313 in every clip)


def decode(clip):
    with tempfile.TemporaryDirectory() as t:
        return moviefix.decode(moviefix.original(clip), t)


def subs(clip):
    fr = decode(clip)
    ev, ms = moviefix.events(fr)
    out = []
    b0 = [(-1, -1)] + ev + [(len(fr), len(fr))]
    for k, (a, b) in enumerate(ev):
        y0, y1, m = moviefix.strip_rows(fr, a, b, ms)
        a, b = moviefix.fades(fr, a, b, m, b0[k][1] + 1, b0[k + 2][0] - 1)
        if out and a <= out[-1][1]:                # the fade search ran into the line before: cut at the change
            a = max(a, ev[k][0])
            out[-1][1] = min(out[-1][1], int(a) - 1)
        out.append([int(a), int(b), *BAR])
    return clip, out


def card(clip):
    import cardfix
    spec = json.load(open(cardfix.SPEC, encoding="utf-8"))[clip]
    fr = decode(clip)
    cardfix.H, cardfix.W = fr.shape[1:3]
    box = cardfix.REGIONS[spec.get("kind", "char")]["text"]
    if "rows" in spec:
        box = (box[0], spec["rows"][0], box[2], spec["rows"][1])
    x0, y0, x1, y1 = box
    m = cardfix.area_mask(fr[-1], box)[y0:y1, x0:x1]
    sh = [((np.abs(f[y0:y1, x0:x1].astype(int) - fr[-1][y0:y1, x0:x1]).max(2) < 50) & m).sum() / m.sum() for f in fr]
    land = next(i for i, v in enumerate(sh) if v > 0.55)
    return clip, [len(fr), land or None]


# GALLERY0002: every card is swept away by the same ship; measured once (last picture before the sweep).
# Characters settle 200 pictures earlier, ships 184.
LONG = {"GALLERY0002": [260, 566, 872, 1178, 1484, 1790, 2096, 2402, 2708, 2998, 3284, 3586, 3876, 4178]}


def main():
    j = lambda n: {k: v for k, v in json.load(open(os.path.join(ROOT, "script", n), encoding="utf-8")).items() if k[0] != "_"}
    old = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    movies, cards, banners, longs = j("movies.json"), j("cards.json"), j("banners.json"), j("longcards.json")
    with ProcessPoolExecutor(6) as ex:
        s = dict(ex.map(subs, movies))
        c = dict(ex.map(card, cards))
    ban = {}                             # boxes a little larger than the old re-encoded plates (kanji edges)
    for k, v in banners.items():
        ban[k] = old.get("banners", {}).get(k) or [v.get("from", 0), v.get("to", 9999), v["box"]]
    lg = {k: [[w - (184 if cards[g["card"]]["kind"].endswith("ship") else 200), w] for g, w in zip(v["segments"], LONG[k])]
          for k, v in longs.items()}
    data = {"_about": "Pictures with burned-in Japanese (tools/overlay_scan.py), for tools/overlay.py", "subs": s, "cards": c,
            "banners": ban, "long": lg}
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("{\n" + ",\n".join('"%s": %s' % (a, json.dumps(b, ensure_ascii=False) if isinstance(b, str) else
                "{\n" + ",\n".join(' "%s": %s' % (k, json.dumps(v)) for k, v in b.items()) + "\n}") for a, b in data.items()) + "\n}\n")
    print(len(s), "clips with subtitles,", sum(map(len, s.values())), "subtitles;", len(c), "cards")


if __name__ == "__main__":
    main()
