"""Messages that don't fit in their Japanese space, in the given (archive, sector) pieces or whole archives.
   python -X utf8 -I tools/fitcheck.py 0:493 0:561 12:7 ...   ("0" alone = the whole archive)"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build
want = [a.split(":") for a in sys.argv[1:]]
cat = json.load(open(build.CAT, encoding="utf-8"))
en = build.load_en()
for m in cat:
    if not any(int(w[0]) == m["arc"] and (len(w) == 1 or int(w[1]) == m["sector"]) for w in want) or m["id"] not in en:
        continue
    rec, _ = build.records(m, en[m["id"]])
    n = (len(rec) - 4) // 16
    if n > m["nrec"]:
        print("%-16s fit %3d  now %3d  %s" % (m["id"], m["nrec"], n, en[m["id"]].replace("\n", "/")))
