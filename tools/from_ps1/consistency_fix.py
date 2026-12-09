"""One-off: make the dialogue use the glossary names (docs/GLOSSARY.md). Run once; kept for the record."""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EN = os.path.join(ROOT, "script", "en")

# (file or None = every file, old regex, new)
FIX = [
    (None, r"\bWave motion gun\b", "Wave-Motion Gun"), (None, r"\bwave motion gun\b", "Wave-Motion Gun"),
    (None, r"\bWAVE MOTION GUN\b", "WAVE-MOTION GUN"),
    (None, r"\bWave motion engine\b", "Wave-Motion Engine"), (None, r"\bwave motion engine\b", "Wave-Motion Engine"),
    (None, r"\bSecondary gun (\d)", r"Sub gun \1"),
    (None, r"\bBow space torpedo", "Bow torpedo"),
    (None, r"\bsecondary gun", "sub gun"), (None, r"\bSecondary gun", "Sub gun"), (None, r"\bSECONDARY GUN", "SUB GUN"),
    ("scn_e01f", r"Main and secondary gun power UP!", "Main and sub gun power UP!"),
    ("air", r"battle command seat", "combat command seat"),
    ("scn_b08", r"in the combat seat", "in the combat command seat"),
    ("scn_b08b", r"in the combat seat", "in the combat command seat"),
    ("pro_comp", r"^Torpedo production complete\.", "Port & stbd torpedo production complete."),
    (None, r'"Steer Yamato"', '"Steer Ship"'),
    (None, r'"No\. 1 Main Gun"', '"Main Gun 1"'), (None, r"the No\. 1 Main Gun", "Main Gun 1"),
    (None, r'"Force Output UP"', '"Boost Output"'),
    (None, r'"Warp Drive"', '"Warp"'),
    (None, r'"Set Destination"', '"Destination"'),
    (None, r'"Fire Wave-Motion Gun"', '"Wave-Motion"'),
    (None, r"\bVera\b", "Vela"), (None, r"\bVERA\b", "VELA"),
    (None, r"\bRynec\b", "Raineck"), (None, r"\bRYNEC\b", "RAINECK"),
    (None, r"\bAlminate\b", "Aluminart"), (None, r"\bALMINATE\b", "ALUMINART"),
]
# whole messages (the centred upgrade notices must stay within 36 letters a line)
SET = {
    ("scn_d24", "ac68"): "\n* Bow and keel torpedoes, smokestack\n  missiles: capacity UP! *",
    ("scn_d25", "c3e0"): "\n* Bow and keel torpedoes, smokestack\n  missiles: attack power UP! *",
    ("scn_f64", "b168"): "\n* Bow and keel torpedoes, smokestack\n  missiles: capacity UP! *",
}


def main():
    changed = 0
    for f in sorted(os.listdir(EN)):
        if not f.endswith(".json"):
            continue
        p, name = os.path.join(EN, f), f[:-5]
        raw = open(p, encoding="utf-8").read()
        d = json.loads(raw)
        new = {}
        for k, v in d.items():
            w = v
            if isinstance(v, str):
                for fn, a, b in FIX:
                    if fn in (None, name):
                        w = re.sub(a, b, w)
                w = SET.get((name, k), w)
            if w != v:
                changed += 1
                print("%s:%s\n   %r\n-> %r" % (name, k, v[:120], w[:120]))
            new[k] = w
        if new != d:
            ind = 2 if '\n  "' in raw else None
            open(p, "w", encoding="utf-8").write(json.dumps(new, ensure_ascii=False, indent=ind) + ("\n" if raw.endswith("\n") else ""))
    print(changed, "messages changed")


if __name__ == "__main__":
    main()
