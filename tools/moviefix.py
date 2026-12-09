"""Burned-in Japanese in the Sofdec movies (MVCH*.SFD machine-screen clips): subtitles become English.

Method from the Gatchaman PS2 project (its tools/moviefix.py): the clip (MPEG program stream, MPEG-2 video
432x320 at 30 pictures a second, no sound) is decoded with ffmpeg; in every picture with a subtitle the
Japanese letters on the dark subtitle strip are removed (their pixels refilled from the strip around them) and
the English is drawn in their place; the pictures are encoded again as MPEG-2 (closed GOPs) and the new video
stream is poured back into the payloads of the original video packets in order, the rest filled with zero
bytes. Pack headers, the CRI header packets and the packet sizes are untouched, so the file keeps its size.

script/movies.json: {"MVCH1000": {"subs": ["It's an emergency!", null, ...]}}: one entry per subtitle found
in the clip (tools/subdetect.py finds the same ones), in order; null = leave that one as it is.

  python -X utf8 tools/moviefix.py preview CLIP OUTDIR   edited pictures as PNG (one per subtitle)
  python -X utf8 tools/moviefix.py events CLIP           subtitles found (frames)
Used by build.py: files() -> {"MVCH1000.SFD": bytes}.
"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "ps2"))
import cvm  # noqa: E402
from game import ORIGINAL, ROOT  # noqa: E402

SPEC = os.path.join(ROOT, "script", "movies.json")
SEQ = bytes([0, 0, 1, 0xB3])
FONT = os.path.join(HERE, "from_ps1", "fonts", "DejaVuSans-Bold.ttf")
W, H = 432, 320
SY0, SY1 = 284, 318           # subtitle strip rows searched
MIN_WHITE = 25
_cvm = None


def disc():
    global _cvm
    if _cvm is None:
        _cvm = cvm.Cvm(ORIGINAL)
    return _cvm


def original(clip):
    c = disc()
    for p, lba, size, isdir, _, _ in c.walk():
        if p.strip("/").upper() == clip.upper() + ".SFD":
            return c.read_file(lba, size)
    raise KeyError(clip)


def decode(sfd, tmp):
    p = os.path.join(tmp, "in.sfd")
    open(p, "wb").write(sfd)
    w, h = limits(sfd)[:2]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "mpeg", "-i", p, "-fps_mode", "passthrough", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).copy()


def masks(frames):
    """letter mask per picture in the strip: white pixels with the dark strip next to them."""
    out, dfrac = [], []
    for f in frames:
        band = f[SY0:SY1].mean(2)
        white = band > 215
        dark = band < 90
        near = np.zeros_like(dark)
        for d in (1, 2, 3):
            near[:, d:] |= dark[:, :-d]; near[:, :-d] |= dark[:, d:]
            near[d:] |= dark[:-d]; near[:-d] |= dark[d:]
        out.append(white & near)
        inner = band[8:-6]
        dfrac.append(((inner < 90) | (inner > 215)).mean())
    return out, dfrac


def events(frames):
    """[(first, last picture)] of each subtitle (same grouping as tools/subdetect.py, at full frame rate)."""
    ms, dfrac = masks(frames)
    res, cur = [], None
    for i, m in enumerate(ms):
        on = m.sum() >= MIN_WHITE and dfrac[i] >= 0.8
        if on and cur is not None:
            inter, union = (m & ms[i - 1]).sum(), (m | ms[i - 1]).sum()
            if union and inter / union < 0.35:
                res.append(cur)
                cur = None
        if on:
            cur = [i, i] if cur is None else [cur[0], i]
        elif cur is not None:
            res.append(cur)
            cur = None
    if cur is not None:
        res.append(cur)
    return [tuple(e) for e in res if e[1] - e[0] >= 5], ms     # at least 1/6 s


def strip_rows(frames, a, b, ms):
    """rows (y0, y1) of the dark strip around the letters of pictures a..b."""
    m = np.zeros_like(ms[a])
    for i in range(a, b + 1):
        m |= ms[i]
    ys = np.nonzero(m.any(1))[0]
    return SY0 + ys.min(), SY0 + ys.max() + 1, m


def erase(f, y0, y1, x0, x1):
    """refill the letters (bright pixels and a 1-pixel ring) in f[y0:y1, x0:x1] from the strip around them."""
    reg = f[y0:y1, x0:x1].astype(np.float32)
    lum = reg.mean(2)
    bad = lum > 120
    g = bad.copy()
    g[1:] |= bad[:-1]; g[:-1] |= bad[1:]; g[:, 1:] |= bad[:, :-1]; g[:, :-1] |= bad[:, 1:]
    bad = g
    known = ~bad
    for _ in range(60):
        if known.all():
            break
        acc = np.zeros_like(reg)
        n = np.zeros(bad.shape, np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sk = np.roll(known, (dy, dx), (0, 1))
            acc += np.roll(reg, (dy, dx), (0, 1)) * sk[..., None]
            n += sk
        new = (~known) & (n > 0)
        reg[new] = acc[new] / n[new][:, None]
        known |= new
    f[y0:y1, x0:x1] = reg.clip(0, 255).astype(np.uint8)


def fades(frames, a, b, m, lo, hi):
    """widen a..b (not past lo..hi) over the pictures where the letters are still fading in or out: the
    letter pixels clearly brighter than the strip around them."""
    ring = m.copy()
    for d in (1, 2, 3, 4):
        ring[:, d:] |= m[:, :-d]; ring[:, :-d] |= m[:, d:]
    ring &= ~m

    def lit(i):
        band = frames[i, SY0:SY1].mean(2)
        return band[m].mean() - np.median(band[ring]) > 25

    while a - 1 >= max(lo, a - 20) and lit(a - 1):
        a -= 1
    while b + 1 <= min(hi, b + 20) and lit(b + 1):
        b += 1
    return a, b


def text_layer(text, y0, y1):
    """(rgb, alpha) of the English line, centred, letters as high as the Japanese strip allows."""
    im = Image.new("L", (W * 4, H * 4), 0)
    sh = Image.new("L", (W * 4, H * 4), 0)
    size = 16
    while True:
        font = ImageFont.truetype(FONT, size * 4)
        l, t, r, b = font.getbbox(text)
        if r - l <= (W - 16) * 4 or size <= 10:
            break
        size -= 1
    cx = W * 2 - (r - l) // 2 - l
    cy = (y0 + y1) * 2 - (b - t) // 2 - t
    ImageDraw.Draw(im).text((cx, cy), text, font=font, fill=255)
    ImageDraw.Draw(sh).text((cx, cy), text, font=font, fill=255, stroke_width=6, stroke_fill=255)
    a = np.array(im.resize((W, H), Image.LANCZOS)).astype(np.float32) / 255
    s = np.array(sh.resize((W, H), Image.LANCZOS)).astype(np.float32) / 255
    return a, s


def edit(frames, subs):
    ev, ms = events(frames)
    if len(ev) != len(subs):
        raise ValueError("%d subtitles found, %d in script/movies.json" % (len(ev), len(subs)))
    out = frames.copy()
    bounds = [(-1, -1)] + ev + [(len(frames), len(frames))]
    for k, ((a, b), text) in enumerate(zip(ev, subs)):
        if text is None:
            continue
        y0, y1, m = strip_rows(frames, a, b, ms)
        xs = np.nonzero(m.any(0))[0]
        x0, x1 = max(0, xs.min() - 3), min(W, xs.max() + 4)
        a_txt, a_sh = text_layer(text, y0, y1)
        a, b = fades(frames, a, b, m, bounds[k][1] + 1, bounds[k + 2][0] - 1)
        for i in range(a, b + 1):
            f = out[i]
            erase(f, y0 - 1, y1 + 1, x0, x1)
            g = f.astype(np.float32)
            g = g * (1 - a_sh[..., None] * 0.75)                      # soft dark edge
            g = g * (1 - a_txt[..., None]) + 245 * a_txt[..., None]   # white letters
            out[i] = g.clip(0, 255).astype(np.uint8)
    return out, ev


def limits(sfd):
    """(width, height, max bit rate in bit/s, VBV buffer in bits) from the clip's MPEG sequence header."""
    o = sfd.find(SEQ)
    x = int.from_bytes(sfd[o + 4:o + 12], "big")
    w, h = x >> 52, (x >> 40) & 0xFFF
    rate = ((x >> 14) & 0x3FFFF) * 400
    vbv = ((x >> 3) & 0x3FF) * 16384
    return w, h, rate, vbv


def encode(frames, tmp, kbps, lim=None):
    """MPEG-2, closed GOPs, within the original's own peak rate and decoder buffer (lim from limits())."""
    p = os.path.join(tmp, "out.m2v")
    h, w = frames.shape[1:3]
    rate, vbv = (lim[2], lim[3]) if lim else (3420000, 1048576)
    kbps = min(kbps, rate // 1000 - 50)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h),
                    "-r", "30", "-i", "-", "-c:v", "mpeg2video", "-b:v", "%dk" % kbps, "-maxrate", str(rate),
                    "-bufsize", str(vbv), "-rc_init_occupancy", str(vbv * 3 // 4), "-g", "15", "-bf", "2",
                    "-flags", "+cgop", "-sc_threshold", "1000000000",
                    "-pix_fmt", "yuv420p", "-color_primaries", "smpte170m", "-color_trc", "smpte170m",
                    "-colorspace", "smpte170m", "-f", "mpeg2video", p], input=frames.tobytes(), check=True)
    return open(p, "rb").read()


def video_packets(sfd):
    """(payload start, payload end) of every video (0xE0) packet, in order."""
    out = []
    i = 0
    while True:
        i = sfd.find(b"\x00\x00\x01", i)
        if i < 0 or i + 6 > len(sfd):
            break
        sid = sfd[i + 3]
        if sid == 0xBA:
            i += 12 if (sfd[i + 4] >> 4) == 2 else 14 + (sfd[i + 13] & 7)
            continue
        if sid < 0xBB:
            i += 3
            continue
        ln = int.from_bytes(sfd[i + 4:i + 6], "big")
        if sid == 0xE0:
            j = i + 6
            if sfd[j] >> 6 == 2:                     # MPEG-2 PES header
                j += 3 + sfd[j + 2]
            else:                                     # MPEG-1 packet header
                while sfd[j] == 0xFF:
                    j += 1
                if sfd[j] >> 6 == 1:
                    j += 2
                if sfd[j] >> 4 == 2:
                    j += 5
                elif sfd[j] >> 4 == 3:
                    j += 10
                else:
                    j += 1
            out.append((j, i + 6 + ln))
        i += 6 + ln
    return out


def rebuild(sfd, es):
    packets = video_packets(sfd)
    room = sum(b - a for a, b in packets)
    if len(es) > room:
        raise ValueError("new video %d bytes, room %d" % (len(es), room))
    o = sfd.find(SEQ)
    es = bytearray(es)
    i = es.find(SEQ)
    while i >= 0:                                     # same aspect / frame-rate code as the original
        es[i + 7] = sfd[o + 7]
        i = es.find(SEQ, i + 4)
    es = bytes(es) + bytes(room - len(es))
    out = bytearray(sfd)
    k = 0
    for a, b in packets:
        out[a:b] = es[k:k + b - a]
        k += b - a
    return bytes(out)


def new_clip(clip, subs, log=print):
    sfd = original(clip)
    with tempfile.TemporaryDirectory() as tmp:
        frames = decode(sfd, tmp)
        edited, _ = edit(frames, subs)
        import bannerfix
        bspec = bannerfix.spec_for(clip)
        if bspec:                                     # a banner in the same clip
            edited = bannerfix.edit(edited, bspec)
        room = sum(b - a for a, b in video_packets(sfd))
        kbps = int(room * 8 / (len(frames) / 30) / 1000 * 0.93)
        for _ in range(8):
            es = encode(edited, tmp, kbps, limits(sfd))
            if len(es) <= room:
                break
            kbps = int(kbps * 0.92)
        new = rebuild(sfd, es)
        n = len(decode(new, tmp))
        if n != len(frames):
            raise AssertionError("%s: re-encoded clip has %d pictures, original %d" % (clip, n, len(frames)))
    return new, kbps


CACHE = os.path.join(ROOT, "work", "movcache")


def files(log=print):
    """{name.SFD: bytes} for every clip in script/movies.json; re-encoded clips are kept in work/movcache
    (keyed by the clip's English and this file), so a build only re-encodes what changed."""
    import hashlib
    if not os.path.exists(SPEC):
        return {}
    os.makedirs(CACHE, exist_ok=True)
    me = open(os.path.abspath(__file__), "rb").read()
    out = {}
    for clip, spec in json.load(open(SPEC, encoding="utf-8")).items():
        if clip.startswith("_"):
            continue
        import bannerfix
        key = hashlib.sha1(me + open(bannerfix.__file__, "rb").read()
                           + json.dumps([spec["subs"], bannerfix.spec_for(clip)], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
        path = os.path.join(CACHE, "%s_%s.SFD" % (clip, key))
        if not os.path.exists(path):
            for old in os.listdir(CACHE):
                if old.startswith(clip + "_"):
                    os.remove(os.path.join(CACHE, old))
            new, kbps = new_clip(clip, spec["subs"], log)
            open(path, "wb").write(new)
            log("movie: %s re-encoded at %d kbit/s" % (clip, kbps))
        out[clip + ".SFD"] = open(path, "rb").read()
    return out


def main(argv):
    if argv and argv[0] == "events":
        with tempfile.TemporaryDirectory() as tmp:
            fr = decode(original(argv[1]), tmp)
        ev, _ = events(fr)
        print(len(fr), "pictures; subtitles:", ev)
    elif argv and argv[0] == "preview":
        clip, outdir = argv[1], argv[2]
        os.makedirs(outdir, exist_ok=True)
        subs = json.load(open(SPEC, encoding="utf-8"))[clip]["subs"]
        new, kbps = new_clip(clip, subs)
        with tempfile.TemporaryDirectory() as tmp:
            fr = decode(new, tmp)
            ev, _ = events(decode(original(clip), tmp))
        for k, (a, b) in enumerate(ev):
            Image.fromarray(fr[(a + b) // 2]).save(os.path.join(outdir, "%s_%02d.png" % (clip, k)))
        print(len(fr), "pictures at", kbps, "kbit/s ->", outdir)
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
