"""Contact sheet of PNGs: contact.py OUT.png W COLS FILE... (thumbnails W px wide, file number under each)."""
import sys, os
from PIL import Image, ImageDraw
out, W, cols, files = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:]
ims = []
for f in files:
    im = Image.open(f).convert("RGBA"); bg = Image.new("RGBA", im.size, (60, 60, 60, 255)); bg.alpha_composite(im)
    ims.append((os.path.basename(f), bg.convert("RGB")))
H = max(int(W * im.height / im.width) for _, im in ims) + 14
sheet = Image.new("RGB", (W * cols, H * ((len(ims) + cols - 1) // cols)), (0, 0, 0))
d = ImageDraw.Draw(sheet)
for i, (n, im) in enumerate(ims):
    x, y = (i % cols) * W, (i // cols) * H
    t = im.resize((W, int(W * im.height / im.width)))
    sheet.paste(t, (x, y)); d.text((x + 2, y + t.height), n.split("_")[-1].split(".")[0], fill=(255, 255, 0))
sheet.save(out)
