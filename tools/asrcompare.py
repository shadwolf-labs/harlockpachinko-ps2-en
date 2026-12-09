"""Speech recognition side by side: for every distinct voice file, what each Whisper model heard
(work/audio/asr2/MODEL/*.json, plus the processor check of the "no text" files in asr2q), with known
hallucinations dropped, and where the file is used (Sound Demo entry, from work/audio/sounddemo.json).

  python -X utf8 -I tools/asrcompare.py            -> work/audio/compare.tsv (one row per file)
"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from game import ROOT  # noqa: E402

A = os.path.join(ROOT, "work", "audio")
MODELS = ("large-v3", "large-v2", "large-v3-turbo", "medium")
# Whisper's usual inventions on silence, music or effects (YouTube outro phrases etc.)
BAD = re.compile(r"ご視聴|チャンネル登録|高評価|最初の文|つ目の文|字幕|お疲れ様でした。$|ありがとうございました")


def heard(path):
    if not os.path.exists(path):
        return None
    segs = json.load(open(path, encoding="utf-8")).get("segments", [])
    return " / ".join(s["text"].strip() for s in segs if s["text"].strip() and not BAD.search(s["text"]))


def main():
    distinct = json.load(open(os.path.join(A, "distinct.json")))["distinct"]   # sound hash -> first file name
    demo = {}                                           # representative file -> Sound Demo labels
    sd = os.path.join(A, "sounddemo.json")
    if os.path.exists(sd):
        for e in json.load(open(sd, encoding="utf-8")):
            w = os.path.join(A, "wav", e["clip"] + ".wav")
            rep = distinct.get(hashlib.md5(open(w, "rb").read()).hexdigest(), e["clip"]) if os.path.exists(w) else e["clip"]
            demo.setdefault(rep, []).append(e["label"])
    rows = []
    for h, name in sorted(distinct.items(), key=lambda kv: kv[1]):
        texts = []
        for m in MODELS:
            t = heard(os.path.join(A, "asr2", m, name + ".json"))
            if t is None:
                t = heard(os.path.join(A, "asr2q", m, name + ".json"))
            texts.append(t if t is not None else "-")
        rows.append([name, "; ".join(demo.get(name, []))] + texts)
    with open(os.path.join(A, "compare.tsv"), "w", encoding="utf-8") as f:
        f.write("\t".join(["file", "sound demo"] + list(MODELS)) + "\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    print(len(rows), "files ->", os.path.join(A, "compare.tsv"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
