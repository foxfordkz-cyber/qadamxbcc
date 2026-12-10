# Offline copies of /pitch

The PDFs (`docs/pitch/`, `deliverables/`) and the pptx files (`deliverables/Saq-Bol-pitch-kk.pptx`, `-ru.pptx`) are screenshots of the live `/pitch` deck: one 1920×1080 image per slide, taken after the slide's animation. Each pptx slide carries that slide's speaker note and its seconds. Rebuild them after every change to the slides:

```bash
cd frontend && npx next dev -p 3000 --webpack   # in another terminal
BASE=http://localhost:3000 OUT=/tmp/pitchshots node scripts/pitch-deck/capture.cjs
python3 scripts/pitch-deck/build.py . /tmp/pitchshots
```

`capture.cjs` exits non-zero if the page throws. Open the PDF afterwards and look at slides 8 (duress PIN) and 13 (three differences): they are the newest.
