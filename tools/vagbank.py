"""Every VAGp clip of a sound bank (VOICE.BIN, SOUND_DY.BIN ...) as WAV in work/audio/<BANK>/<name>.wav,
using the program's file table for the clip positions (tools/imgarc.tables). Clips ending in l/r (stereo
pairs) are joined into one stereo WAV named without the l/r.
  python -X utf8 -I tools/vagbank.py BANK.BIN"""
import array
import os
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import imgarc  # noqa: E402
import vag  # noqa: E402
from game import ROOT, local_path  # noqa: E402


def clips(bank):
    data = open(local_path(bank), "rb").read()
    for i, (sec, cnt, size, w, h) in enumerate(imgarc.tables()[bank][1]):
        o = sec * 2048
        if data[o:o + 4] != b"VAGp":
            continue
        n = struct.unpack_from(">I", data, o + 12)[0]
        rate = struct.unpack_from(">I", data, o + 16)[0]
        name = data[o + 0x20:o + 0x30].split(b"\0")[0].decode("latin-1")
        yield i, name, rate, vag.decode(data[o + 48:o + 48 + n])


def main(bank):
    out = os.path.join(ROOT, "work", "audio", os.path.splitext(bank)[0])
    os.makedirs(out, exist_ok=True)
    items = list(clips(bank))
    names = {n for _, n, _, _ in items}
    done = set()
    for i, name, rate, pcm in items:
        if name in done:
            continue
        pair = None
        if name[-1:] in "lL" and (name[:-1] + "r") in names:
            pair = next(p for _, n, _, p in items if n == name[:-1] + "r")
        if name[-1:] in "rR" and (name[:-1] + "l") in names:
            continue
        if pair is not None:
            k = min(len(pcm), len(pair))
            st = array.array("h", bytes(4 * k))
            st[0::2], st[1::2] = pcm[:k], pair[:k]
            fname, ch, samples = name[:-1], 2, st
        else:
            fname, ch, samples = name, 1, pcm
        with wave.open(os.path.join(out, "%03d_%s.wav" % (i, fname)), "wb") as w:
            w.setnchannels(ch)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(samples.tobytes())
        done.add(name)
        print("%3d %-12s %5d Hz %s %.1f s" % (i, fname, rate, "st" if ch == 2 else "mono", len(pcm) / rate))


if __name__ == "__main__":
    main(sys.argv[1])
