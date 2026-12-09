"""Contact sheet of screenshots: python -I tools/sheet.py OUT.png IMG... (labels = file names)."""
import os, sys
from PIL import Image, ImageDraw
files = sys.argv[2:]
ims = [Image.open(f).convert("RGB").resize((320, 240)) for f in files]
cols = min(4, len(ims)); rows = (len(ims) + cols - 1) // cols
sheet = Image.new("RGB", (cols * 330, rows * 262), "white")
d = ImageDraw.Draw(sheet)
for i, (f, im) in enumerate(zip(files, ims)):
    x, y = (i % cols) * 330, (i // cols) * 262
    sheet.paste(im, (x, y + 18)); d.text((x + 2, y + 2), os.path.basename(f), fill="black")
sheet.save(sys.argv[1])
