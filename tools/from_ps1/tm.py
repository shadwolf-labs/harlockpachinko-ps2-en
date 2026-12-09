"""Translation helper (translation memory).

  python -X utf8 -I tools/tm.py show PREFIX...   untranslated messages of the files starting with PREFIX
                                                (e.g. scn_b0), identical Japanese shown once
  python -X utf8 -I tools/tm.py fill             copy English to every untranslated message whose Japanese
                                                is identical to an already translated one
  python -X utf8 -I tools/tm.py add BATCH.json  merge {\"scn_b01:8e0c\": \"English\"} into script/en
  python -X utf8 -I tools/tm.py stats            translated / total per chapter letter
Japanese shown with "/" = line break, "|" = wait for button; (w36) = wide box.
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import CAT, EN, load_en


def cat():
    return json.load(open(CAT, encoding="utf-8"))


def save(piece, updates):
    p = os.path.join(EN, piece + ".json")
    d = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    d.update(updates)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write("\n")


def main():
    cmd = sys.argv[1]
    c = cat()
    en = load_en()
    if cmd == "show":
        pre = sys.argv[2:]
        seen = set()
        for m in c:
            name = m["piece"].rsplit(".", 1)[0]
            if not any(name.startswith(p) for p in pre) or m["id"] in en:
                continue
            key = m["text"]
            dup = key in seen
            seen.add(key)
            print("%s%s %s%s" % (m["id"], "" if m["width"] == 14 else " (w36)", "=DUP " if dup else "", m["text"]))
    elif cmd == "fill":
        by_text = {}
        for m in c:
            if m["id"] in en:
                by_text.setdefault(m["text"], en[m["id"]])
        upd = collections.defaultdict(dict)
        for m in c:
            if m["id"] not in en and m["text"] in by_text and m["ptr"] is not None:
                upd[m["piece"].rsplit(".", 1)[0]][m["id"].split(":")[1]] = by_text[m["text"]]
        for piece, u in upd.items():
            save(piece, u)
        print(sum(len(u) for u in upd.values()), "messages filled in", len(upd), "files")
    elif cmd == "add":   # merge a JSON file {"scn_b01:8e0c": "English", ...} into script/en
        new = json.load(open(sys.argv[2], encoding="utf-8"))
        ids = {m["id"] for m in c}
        upd = collections.defaultdict(dict)
        for k, v in new.items():
            if k not in ids:
                print("unknown id", k)
                continue
            piece, off = k.split(":")
            upd[piece][off] = v
        for piece, u in upd.items():
            save(piece, u)
        print(sum(len(u) for u in upd.values()), "added")
    elif cmd == "stats":
        tot, done = collections.Counter(), collections.Counter()
        for m in c:
            k = m["piece"][:5] if m["piece"].startswith("scn_") else "other"
            tot[k] += 1
            done[k] += m["id"] in en
        for k in sorted(tot):
            print("%-6s %4d / %4d" % (k, done[k], tot[k]))
        print("total  %4d / %4d" % (sum(done.values()), sum(tot.values())))


if __name__ == "__main__":
    main()
