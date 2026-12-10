"""Voiced tour: python assemble.py <audio_dir> <out_mp4>
audio_dir holds 0..7 (.wav/.mp3), one narration line per file (see narration-ru.json).
Screen 1 carries lines 0 and 1; screens 2..7 carry lines 2..7.
Needs frontend/node_modules (playwright) and imageio-ffmpeg; set CHROME to a Chrome path if playwright has no browser."""
import json
import pathlib
import re
import subprocess
import sys

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
VOICE = pathlib.Path(__file__).parent
REC = str(pathlib.Path(__file__).with_name("record-paced.mjs"))
LEAD, GAP, TAIL = 0.5, 0.45, 0.9  # silence before a screen's first line, between lines 0 and 1, after a screen's last line

audio_dir, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
files = [next(audio_dir.glob(f"{i}.*")) for i in range(8)]

def duration(p):
    err = subprocess.run([FF, "-i", str(p)], capture_output=True, text=True, check=False).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)

d = [duration(f) for f in files]
holds = [LEAD + d[0] + GAP + d[1] + TAIL] + [LEAD + x + TAIL for x in d[2:]]
holds[-1] += 1.5  # let the final screen breathe
work = out.parent
cache = work / "marks.json"
if "--reuse" in sys.argv and cache.exists():
    marks = json.loads(cache.read_text())
else:
    rec = subprocess.run(["node", REC, str(work), "ru", ",".join(f"{h:.2f}" for h in holds)], capture_output=True, text=True, check=True)
    marks = json.loads(rec.stdout.strip().splitlines()[-1])["marks"]
    cache.write_text(json.dumps(marks))
starts = [marks[0] + LEAD, marks[0] + LEAD + d[0] + GAP] + [marks[k - 1] + LEAD for k in range(2, 8)]
end = marks[-1] + holds[-1]

kk = json.loads((VOICE / "subtitles-kk.json").read_text(encoding="utf8"))
def ts(t):
    ms = round(t * 1000); return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
srt = work / "tour-kk.srt"
srt.write_text("".join(f"{i + 1}\n{ts(s)} --> {ts(s + d[i] + 0.3)}\n{kk[i]}\n\n" for i, s in enumerate(starts)), encoding="utf8")

cmd = [FF, "-y", "-i", str(work / "tour-ru-raw.webm")]
for f in files: cmd += ["-i", str(f)]
mix = "".join(f"[{i + 1}:a]aresample=44100,adelay={int(s * 1000)}|{int(s * 1000)}[a{i}];" for i, s in enumerate(starts))
mix += "".join(f"[a{i}]" for i in range(8)) + "amix=inputs=8:normalize=0,apad[aout]"
style = "FontName=Arial,FontSize=10,PrimaryColour=&H00FFFFFF,BorderStyle=1,Outline=0,Shadow=0,Alignment=2,MarginV=11,MarginL=18,MarginR=18"
sub = str(srt).replace("\\", "/").replace(":", "\\:")
cmd += ["-filter_complex", mix + f";[0:v]scale=1066:600,pad=1280:720:107:0:color=0xF5F5FA,drawbox=x=0:y=600:w=1280:h=120:color=0x0B3D2E@1:t=fill,subtitles='{sub}':force_style='{style}'[vout]",
        "-map", "[vout]", "-map", "[aout]", "-ss", f"{marks[0]:.2f}", "-to", f"{end:.2f}",  # drop the page-load screen
        "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)]
subprocess.run(cmd, check=True, capture_output=True)
print(json.dumps({"durations": [round(x, 2) for x in d], "length": round(end - marks[0], 1), "out": str(out)}))
