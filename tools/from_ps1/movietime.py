"""Make script/movies.json (timed movie subtitles) from script/movies_en.json + the transcript timings
(work/audio/movies/NAME.ja.srt).   python -X utf8 -I tools/movietime.py
Each subtitle starts 0.15 s before the speech, stays at least 1.3 s and 0.5 s after it, never into the next one.
'|' in the English splits a line into consecutive subtitles (time shared by length)."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import moviesubs

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
EN = os.path.join(ROOT, "script", "movies_en.json")
CREDITS = os.path.join(ROOT, "script", "credits_en.json")   # ending staff credits: timed already, drawn in a box


def srt(name):
    if name == "STAR" or name.startswith("ALL"):
        f = os.path.join(ROOT, "work", "audio", "xa", ("STAR_ch0" if name == "STAR" else "ALL_ch" + name[3:]) + ".ja.srt")
    else:
        f = os.path.join(ROOT, "work", "audio", "movies", name + ".ja.srt")
    t = open(f, encoding="utf-8").read()
    out = []
    for a, b in re.findall(r"(\d+:\d+:\d+,\d+) --> (\d+:\d+:\d+,\d+)", t):
        f = lambda s: (lambda h, m, x: int(h) * 3600 + int(m) * 60 + float(x.replace(",", ".")))(*s.split(":"))
        out.append((f(a), f(b)))
    return out


def main():
    en = json.load(open(EN, encoding="utf-8"))
    out, bad = {}, []
    for name, lines in en.items():
        if name.startswith("_"):
            continue
        times = srt(name)
        assert len(times) == len(lines), (name, len(times), len(lines))
        subs = []
        for (s, e), text in zip(times, lines):
            if not text:
                continue
            if isinstance(text, list):          # explicitly timed parts: [[start seconds, text], ...] (countdowns)
                for k, (t, part) in enumerate(text):
                    end = text[k + 1][0] - 0.05 if k + 1 < len(text) else max(e, t + 1.3)
                    subs.append([t, end, part])
                continue
            parts = text.split("|")
            total = sum(len(p) for p in parts)
            t = s
            for p in parts:
                d = (e - s) * len(p) / total
                subs.append([t, t + d, p.strip()])
                t += d
        res = []
        for k, (s, e, p) in enumerate(subs):
            start = max(0.0, s - 0.15)
            end = max(e + 0.5, start + 1.3)
            if k + 1 < len(subs):
                end = min(end, subs[k + 1][0] - 0.2)
            end = max(end, start + 0.6)
            try:
                moviesubs.wrap(p, moviesubs.TITLE_WIDTH if name == "STAR" or name.startswith("ALL") else moviesubs.WIDTH)
            except ValueError:
                print("TOO LONG", name, repr(p))
                bad.append(p)
            res.append(["%.2f" % start, "%.2f" % end, p])
        out[name] = res
    for name, lines in json.load(open(CREDITS, encoding="utf-8")).items():
        if name.startswith("_"):
            continue
        out[name] = []
        for s, e, text in (x[:3] for x in lines):
            try:
                moviesubs.wrap(text)
            except ValueError:
                print("TOO LONG", name, repr(text))
                bad.append(text)
            out[name].append(["%.2f" % s, "%.2f" % e, moviesubs.BOX + text])
    if bad:
        sys.exit(1)
    json.dump(out, open(moviesubs.SUBS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(sum(len(v) for v in out.values()), "subtitles in", len(out), "movies")


if __name__ == "__main__":
    main()
