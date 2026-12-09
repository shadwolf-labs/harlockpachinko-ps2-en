#!/usr/bin/env python3
"""Decode raw PS2 ADPCM ("VAG" frames: 16 bytes -> 28 samples, mono) to WAV.
The VOICE/*.STR files are headerless runs of such frames (first sector zero).
  python -X utf8 -I tools/vag.py IN.STR OUT.wav RATE [--interleave N --channels C]"""
import array
import sys
import wave

COEF = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]


def decode(data):
    out = array.array("h")
    s1 = s2 = 0
    for p in range(0, len(data) - 15, 16):
        sf = data[p]
        shift, filt = sf & 15, (sf >> 4) & 15
        if filt > 4:
            filt = 0
        flags = data[p + 1]
        if flags == 7:  # end marker frame
            out.extend([0] * 28)
            continue
        c1, c2 = COEF[filt]
        for i in range(28):
            b = data[p + 2 + i // 2]
            n = (b >> 4) if i & 1 else (b & 15)
            if n >= 8:
                n -= 16
            s = (n << 12) >> shift
            s += (s1 * c1 + s2 * c2 + 32) >> 6
            s = max(-32768, min(32767, s))
            out.append(s)
            s2, s1 = s1, s
    return out


def main(argv):
    src, dst, rate = argv[0], argv[1], int(argv[2])
    data = open(src, "rb").read()
    pcm = decode(data)
    with wave.open(dst, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    print(dst, len(pcm) / rate, "s")


if __name__ == "__main__":
    main(sys.argv[1:])
