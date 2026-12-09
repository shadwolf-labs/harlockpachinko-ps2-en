"""Fill a words file from a list typed in piece order (as numbered on work/pieces/*.png).

  python -X utf8 tools/wordfill.py FILE.json "TXD00001.DAT/2" LIST.txt
LIST.txt: one line per piece number: "N<TAB>Japanese<TAB>English" (English "-" = leave as is).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pieces  # noqa: E402
from game import ROOT  # noqa: E402


def main(argv):
    path = os.path.join(ROOT, "script", "words", argv[0])
    key = argv[1]
    name, k = key.split("/")
    sk = pieces.skeleton(name, int(k))
    data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    for line in open(argv[2], encoding="utf-8"):
        if not line.strip() or line.startswith("#"):
            continue
        n, ja, en = line.rstrip("\n").split("\t")[:3]
        sk[int(n)][1] = ja
        sk[int(n)][2] = None if en == "-" else en
    missing = [i for i, p in enumerate(sk) if p[1] == ""]
    if missing:
        print("not filled:", missing)
    data[key] = [p for p in sk if p[1] != ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join('"%s": [\n %s]' % (kk, ",\n ".join(json.dumps(p, ensure_ascii=False) for p in v))
                                    for kk, v in data.items()) + "\n}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
