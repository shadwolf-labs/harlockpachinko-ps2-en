r"""Sound of every movie as WAV in work/audio/movies: \MOVIE\*.PSS and the 47 Dai Yamato streams packed in
DYMOV.BIN (each starts with a pack + system header at a sector boundary; named DYMOV_NN by order).
Prints each movie's sound format and length."""
import os
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "ps2"))
sys.path.insert(0, HERE)
import pss  # noqa: E402
from game import ROOT, local_path  # noqa: E402

OUT = os.path.join(ROOT, "work", "audio", "movies")


def dymov_streams(d):
    starts = [i for i in range(0, len(d), 2048)
              if d[i:i + 4] == b"\x00\x00\x01\xba" and d[i + 14:i + 18] == b"\x00\x00\x01\xbb"]
    return list(zip(starts, starts[1:] + [len(d)]))


def movies():
    for n in ("OPMOV", "OP2MOV", "ENMOV", "FP01_B"):
        yield n, open(local_path("MOVIE/%s.PSS" % n), "rb").read()
    d = open(local_path("DYMOV.BIN"), "rb").read()
    for k, (a, b) in enumerate(dymov_streams(d)):
        yield "DYMOV_%02d" % k, d[a:b]


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, data in movies():
        video, sound, n = pss.split(data)
        try:
            info, pos = pss.parse_sound_header(sound)
        except ValueError as e:
            print(name, "no sound:", e)
            continue
        if info["type"] != 1:
            print(name, "sound type", info["type"], "(not PCM) skipped", info)
            continue
        pcm = pss.deinterleave_pcm16(sound[pos:pos + info["data_size"]], info["channels"], info["interleave"])
        with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
            w.setnchannels(info["channels"])
            w.setsampwidth(2)
            w.setframerate(info["rate"])
            w.writeframes(pcm.tobytes())
        print("%-9s %6.1f s  %d Hz x%d  start sector %s" % (
            name, len(pcm) / info["channels"] / info["rate"], info["rate"], info["channels"], ""))


if __name__ == "__main__":
    main()
