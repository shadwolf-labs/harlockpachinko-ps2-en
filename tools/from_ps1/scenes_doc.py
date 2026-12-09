"""Write docs/scenes.md: every scene script file with its jump number (for build.py --start / cheat codes),
number of messages and how many are translated.   python -X utf8 -I tools/scenes_doc.py"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import CAT, load_en, scene_list
import exepatch
from refs import ROOT


def main():
    cat = json.load(open(CAT, encoding="utf-8"))
    en = load_en()
    n = collections.Counter(m["piece"].rsplit(".", 1)[0] for m in cat)
    t = collections.Counter(m["piece"].rsplit(".", 1)[0] for m in cat if en.get(m["id"]))
    rows = ["# Scenes", "",
            "Jump number = position in this list. Test discs: `python -X utf8 -I tools/build.py NAME --start scn_xxx`",
            "makes NEW GAME start that scene. Or set the number with a cheat code: `%08X 00NN` (NN in hex)."
            % (0x80000000 | (exepatch.JUMP_ADDR & 0xFFFFFF)), "",
            "| # | File | Messages | Translated |", "|---|---|---|---|"]
    for i, (name, _, _) in enumerate(scene_list(), 1):
        rows.append(f"| {i} | {name} | {n.get(name, 0)} | {t.get(name, 0)} |")
    open(os.path.join(ROOT, "docs", "scenes.md"), "w", encoding="utf-8").write("\n".join(rows) + "\n")
    print(len(rows) - 7, "scenes")


if __name__ == "__main__":
    main()
