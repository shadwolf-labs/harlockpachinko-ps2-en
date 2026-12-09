"""Profile cards inside the long gallery jackpot-round movie (GALLERY0002, 4,740 pictures at 640x480: too big to
hold in memory whole). The clip is decoded and re-encoded as a stream; each card's stretch of pictures
(script/longcards.json: from, to, ref = the picture where the card has settled) is edited with tools/cardfix.py
using that card's English from script/cards.json. The new video is poured into the original packets as
tools/moviefix.py does, so the file keeps its size.

  python -X utf8 tools/longfix.py preview OUTDIR     a few edited pictures of each card
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cardfix  # noqa: E402
import moviefix  # noqa: E402
from game import ROOT  # noqa: E402

SPEC = os.path.join(ROOT, "script", "longcards.json")


def stream(clip, segs, cards, kbps, tmp, preview=None):
    """decode -> edit card stretches -> encode; returns the new elementary stream (and preview pictures)."""
    sfd = moviefix.original(clip)
    w, h, rate, vbv = moviefix.limits(sfd)
    src = os.path.join(tmp, "in.sfd")
    open(src, "wb").write(sfd)
    dst = os.path.join(tmp, "out.m2v")
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-f", "mpeg", "-i", src, "-fps_mode", "passthrough", "-f", "rawvideo",
                            "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = None
    if preview is None:
        kbps = min(kbps, rate // 1000 - 50)
        enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h),
                                "-r", "30", "-i", "-", "-c:v", "mpeg2video", "-b:v", "%dk" % kbps, "-maxrate", str(rate),
                                "-bufsize", str(vbv), "-rc_init_occupancy", str(vbv * 3 // 4), "-g", "15", "-bf", "2",
                                "-flags", "+cgop", "-sc_threshold", "1000000000", "-pix_fmt", "yuv420p",
                                "-color_primaries", "smpte170m", "-color_trc", "smpte170m", "-colorspace", "smpte170m",
                                "-f", "mpeg2video", dst], stdin=subprocess.PIPE)
    size = w * h * 3
    i, k, buf, n = 0, 0, [], 0
    shots = []
    while True:
        raw = dec.stdout.read(size)
        if len(raw) < size:
            break
        f = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
        if k < len(segs) and segs[k]["from"] <= i <= segs[k]["to"]:
            buf.append(f)
            if i == segs[k]["to"]:
                s = segs[k]
                ed = cardfix.edit(np.stack(buf), cards[s["card"]], ref=s["ref"] - s["from"])
                if preview is not None:
                    r = s["ref"] - s["from"]
                    shots += [ed[j] for j in (max(0, r - 100), max(0, r - 105), r, len(ed) - 1)]
                elif enc:
                    enc.stdin.write(ed.tobytes())
                buf = []
                k += 1
        elif enc:
            enc.stdin.write(f.tobytes())
        i += 1
    if buf:                                            # clip ended inside a stretch
        s = segs[k]
        ed = cardfix.edit(np.stack(buf), cards[s["card"]], ref=min(s["ref"] - s["from"], len(buf) - 1))
        if enc:
            enc.stdin.write(ed.tobytes())
    dec.wait()
    if enc:
        enc.stdin.close()
        enc.wait()
        return open(dst, "rb").read(), i
    return shots, i


def new_clip(clip, spec, cards, log=print):
    sfd = moviefix.original(clip)
    room = sum(b - a for a, b in moviefix.video_packets(sfd))
    with tempfile.TemporaryDirectory() as tmp:
        n = len(sfd)                                   # first guess of the length from the probe below
        probe = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-show_entries", "stream=nb_read_packets",
                                "-of", "csv=p=0", "-f", "mpeg", "-i", "pipe:0"], input=sfd, capture_output=True)
        n = int(probe.stdout.decode().strip().split()[0].strip(","))
        kbps = int(room * 8 / (n / 30) / 1000 * 0.92)
        for _ in range(5):
            es, count = stream(clip, spec["segments"], cards, kbps, tmp)
            if len(es) <= room:
                break
            log("long: %s at %d kbit/s too big (%d > %d), again" % (clip, kbps, len(es), room))
            kbps = int(kbps * 0.92)
        new = moviefix.rebuild(sfd, es)
        check = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=nb_read_frames",
                                "-of", "csv=p=0", "-f", "mpeg", "-i", "pipe:0"], input=new, capture_output=True)
        got = int(check.stdout.decode().strip().split()[0].strip(","))
        if got != count:
            raise AssertionError("%s: %d pictures after re-encoding, %d before" % (clip, got, count))
    return new, kbps


def files(log=print):
    if not os.path.exists(SPEC):
        return {}
    cards = json.load(open(cardfix.SPEC, encoding="utf-8"))
    os.makedirs(moviefix.CACHE, exist_ok=True)
    me = b"".join(open(p, "rb").read() for p in (__file__, cardfix.__file__, moviefix.__file__))
    out = {}
    for clip, spec in json.load(open(SPEC, encoding="utf-8")).items():
        if clip.startswith("_"):
            continue
        used = {s["card"]: cards[s["card"]] for s in spec["segments"]}
        key = hashlib.sha1(me + json.dumps([spec, used], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
        path = os.path.join(moviefix.CACHE, "%s_%s.SFD" % (clip, key))
        if not os.path.exists(path):
            for old in os.listdir(moviefix.CACHE):
                if old.startswith(clip + "_"):
                    os.remove(os.path.join(moviefix.CACHE, old))
            new, kbps = new_clip(clip, spec, cards, log)
            open(path, "wb").write(new)
            log("long: %s re-encoded at %d kbit/s" % (clip, kbps))
        out[clip + ".SFD"] = open(path, "rb").read()
    return out


def main(argv):
    if argv and argv[0] == "preview":
        from PIL import Image
        out = argv[1]
        os.makedirs(out, exist_ok=True)
        cards = json.load(open(cardfix.SPEC, encoding="utf-8"))
        for clip, spec in json.load(open(SPEC, encoding="utf-8")).items():
            if clip.startswith("_"):
                continue
            with tempfile.TemporaryDirectory() as tmp:
                shots, n = stream(clip, spec["segments"], cards, 0, tmp, preview=True)
            w, h = shots[0].shape[1], shots[0].shape[0]
            sheet = Image.new("RGB", (4 * w // 2, (len(shots) // 4) * h // 2))
            for j, im in enumerate(shots):
                sheet.paste(Image.fromarray(im).resize((w // 2, h // 2)), ((j % 4) * w // 2, (j // 4) * h // 2))
            sheet.save(os.path.join(out, clip + ".png"))
            print(clip, n, "pictures ->", out)
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
