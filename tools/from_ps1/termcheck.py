"""Consistency check: for each glossary term (docs/GLOSSARY.md), every message whose Japanese contains it should
use the English name. Prints the messages that don't (Japanese, English) so they can be fixed or accepted.

  python -X utf8 -I tools/termcheck.py [TERM]
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths
from build import load_en

# Japanese (also katakana-voice form) -> accepted English (regex, case-insensitive)
TERMS = {
    "波動砲": r"wave-motion gun",
    "波動エンジン": r"wave-motion engine",
    "煙突ミサイル": r"smokestack missile",
    "艦首魚雷|艦首宇宙魚雷": r"bow torpedo",
    "底部魚雷": r"keel torpedo|port torpedo|stbd torpedo|starboard torpedo",
    "対空機銃": r"AA gun",
    "第一主砲|第二主砲|第三主砲": r"main gun",
    "副砲": r"sub gun",
    "ブラックタイガー": r"black tiger",
    "コスモゼロ": r"cosmo zero",
    "戦闘指揮席": r"combat command seat",
    "操舵席": r"helm",
    "レーダー席": r"radar seat",
    "通信席": r"communications seat",
    "機関部制御席": r"engine control seat",
    "艦内管理席": r"ship management seat",
    "機関室": r"engine room",
    "機械工作室|工作室": r"machine shop",
    "医務室": r"sick bay",
    "居住区": r"living quarters",
    "艦載機射出口": r"fighter launch bay",
    "サブクルー": r"sub-crew",
    "ライネック": r"raineck",
    "アルミナート": r"aluminart",
    "七色星団": r"rainbow star cluster",
    "自動砲撃": r"auto fire",
    "手動砲撃": r"manual fire",
    "クルー移動": r"move crew",
}


def main():
    cat = json.load(open(paths.CATALOG, encoding="utf-8"))
    en = load_en()
    only = sys.argv[1] if len(sys.argv) > 1 else None
    for jp, pat in TERMS.items():
        if only and only not in jp:
            continue
        bad = []
        for m in cat:
            t = m["text"].replace("/", "").replace("|", "")
            e = en.get(m["id"], "")
            if re.search(jp, t) and e and not re.search(pat, e, re.I):
                bad.append((m["id"], t[:40], e.replace("\n", " ")[:90]))
        print("== %s -> %s: %d differ" % (jp, pat, len(bad)))
        for b in bad[:12]:
            print("   %s | %s => %s" % b)


if __name__ == "__main__":
    main()
