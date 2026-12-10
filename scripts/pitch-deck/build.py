"""Builds docs/pitch/*.pdf, deliverables/*.pdf and deliverables/*.pptx from the /pitch screenshots.

Usage: python3 scripts/pitch-deck/build.py <repo root> <screenshot dir>. Speaker notes come from SLIDES in
frontend/src/components/pitch-show.tsx; the script stops if there are not 16 slides adding up to 300 seconds.
Needs Pillow and python-pptx.
"""
import re, io, sys
from PIL import Image
from pptx import Presentation
from pptx.util import Emu
wt, shots = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "pitchshots")
src = open(f"{wt}/frontend/src/components/pitch-show.tsx", encoding="utf8").read()
notes = re.findall(r'\{ id: "([a-z-]+)", tone: "\w+", seconds: (\d+), note: \["((?:[^"\\]|\\.)*)", "((?:[^"\\]|\\.)*)"\] \}', src)
assert len(notes) == 16 and sum(int(n[1]) for n in notes) == 300, (len(notes), sum(int(n[1]) for n in notes))
for lang, li in (("kk", 2), ("ru", 3)):
    imgs = [Image.open(f"{shots}/{lang}-{i:02d}.png").convert("RGB") for i in range(1, 17)]
    for out in (f"{wt}/docs/pitch/Saq-Bol-pitch-{lang}.pdf", f"{wt}/deliverables/Saq-Bol-pitch-{lang}.pdf"):
        imgs[0].save(out, save_all=True, append_images=imgs[1:], resolution=144, quality=88)
    prs = Presentation(); prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
    blank = prs.slide_layouts[6]
    for i, (im, n) in enumerate(zip(imgs, notes)):
        s = prs.slides.add_slide(blank)
        buf = io.BytesIO(); im.save(buf, "JPEG", quality=88); buf.seek(0)
        s.shapes.add_picture(buf, 0, 0, prs.slide_width, prs.slide_height)
        s.notes_slide.notes_text_frame.text = f"{i+1:02d} · ~{n[1]} s\n{n[li]}"
    prs.save(f"{wt}/deliverables/Saq-Bol-pitch-{lang}.pptx")
print("ok")
