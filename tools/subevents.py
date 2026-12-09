"""Full-rate subtitle events (tools/moviefix.events) for clips, with one crop per event, to write script/movies.json.

  python -X utf8 tools/subevents.py OUTDIR CLIP...   -> OUTDIR/events.json {clip: [[a, b], ...]}, OUTDIR/sheets/*.png
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import moviefix  # noqa: E402


def main(argv):
    from PIL import Image, ImageDraw
    out, clips = argv[0], argv[1:]
    os.makedirs(os.path.join(out, "crops"), exist_ok=True)
    jp = os.path.join(out, "events.json")
    res = json.load(open(jp)) if os.path.exists(jp) else {}
    for clip in clips:
        if clip in res:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            fr = moviefix.decode(moviefix.original(clip), tmp)
        ev, _ = moviefix.events(fr)
        res[clip] = ev
        for k, (a, b) in enumerate(ev):
            Image.fromarray(fr[(a + b) // 2, moviefix.SY0 - 4:moviefix.SY1 + 2]).save(
                os.path.join(out, "crops", "%s_%02d.png" % (clip, k)))
        del fr
        print(clip, ev, flush=True)
        json.dump(res, open(jp, "w"))
    crops = sorted(os.listdir(os.path.join(out, "crops")))
    os.makedirs(os.path.join(out, "sheets"), exist_ok=True)
    for s in range(0, len(crops), 14):
        part = crops[s:s + 14]
        sheet = Image.new("RGB", (864, 42 * len(part)), (30, 30, 30))
        d = ImageDraw.Draw(sheet)
        for k, f in enumerate(part):
            im = Image.open(os.path.join(out, "crops", f)).convert("RGB")
            sheet.paste(im.resize((im.width * 3 // 2, im.height * 3 // 2)), (180, k * 42 + 6))
            d.text((2, k * 42 + 14), f[:-4], fill=(255, 255, 0))
        sheet.save(os.path.join(out, "sheets", "%03d.png" % (s // 14)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
