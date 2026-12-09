"""Write script/Yamato_script.xlsx: every message with its Japanese, English and where it is used.
(Contains the game's Japanese text, so the .xlsx is not in git; the English lives in script/en/*.json.)

  python -X utf8 tools/export_script.py          (needs openpyxl, so no -I)

Sheet "Script": one row per message in disc order. "Same text" lists the other messages with identical
Japanese. In the text, "|" = the game waits for a button before the next line.
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import CAT, EN, load_en
from refs import ROOT
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

OUT = os.path.join(ROOT, "script", "Yamato_script.xlsx")


def main():
    cat = json.load(open(CAT, encoding="utf-8"))
    en = load_en()
    notes = {}
    for f in os.listdir(EN):
        if f.endswith(".json"):
            notes[f[:-5]] = json.load(open(os.path.join(EN, f), encoding="utf-8")).get("_scene", "")
    same = collections.defaultdict(list)
    for m in cat:
        same[m["text"]].append(m["id"])
    wb = Workbook()
    ws = wb.active
    ws.title = "Script"
    head = ["#", "ID", "File", "Japanese", "English", "Letters/line", "Same text elsewhere", "Scene note"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDDDDD")
    done = 0
    for i, m in enumerate(cat, 1):
        e = en.get(m["id"], "")
        done += bool(e)
        others = [x for x in same[m["text"]] if x != m["id"]]
        ws.append([i, m["id"], m["piece"], m["text"].replace("/", "\n").replace("|", "\n▼ "), e,
                   36 if m["width"] > 14 else 28, ", ".join(others[:6]) + (" ..." if len(others) > 6 else ""),
                   notes.get(m["piece"].rsplit(".", 1)[0], "")])
    for col, w in zip("ABCDEFGH", (7, 16, 14, 40, 48, 8, 30, 30)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    # battle / bridge screens (font0 lists, tools/battleui.py): one row per distinct piece of text
    import battleui
    b = wb.create_sheet("Battle screens")
    b.append(["Japanese", "English", "Where"])
    for c in b[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDDDDD")
    for jp, e in battleui.load().items():
        b.append([jp, e, "battle / bridge screens"])
    for col, w in zip("ABC", (30, 30, 24)):
        b.column_dimensions[col].width = w
    b.freeze_panes = "A2"
    s = wb.create_sheet("Summary")
    s.append(["Messages", len(cat)])
    s.append(["Translated", done])
    s.append(["Different Japanese texts", len(same)])
    wb.save(OUT)
    print(f"{OUT}: {len(cat)} messages, {done} translated")


if __name__ == "__main__":
    main()
