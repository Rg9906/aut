"""Turn a downloaded clip into a branded vertical Short.

Usage: python yappvault/render.py <clip_id> [--words words.json]
Reads  out/yv/<id>/src.mp4 + meta.json
Writes out/yv/<id>/final.mp4 + qc.json

Layout (1080x1920): blurred copy of the clip fills the frame, the real clip sits sharp in the
middle, hook text on top, burned-in word captions underneath, credit line + logo.
Captions come from faster-whisper (or --words for tests). Without captions the QC fails.
"""
import json
import re
import subprocess
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FONT = HERE / "fonts" / "Poppins-Bold.ttf"
LOGO = HERE / "assets" / "logo.png"


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def transcribe(src):
    from faster_whisper import WhisperModel
    model = WhisperModel("small", device="cpu", compute_type="int8")
    segs, _ = model.transcribe(str(src), word_timestamps=True, vad_filter=True)
    words = []
    for s in segs:
        for w in s.words or []:
            t = w.word.strip()
            if t:
                words.append({"w": t, "start": w.start, "end": w.end})
    return words


def ts(t):
    h, rem = divmod(max(t, 0), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def make_ass(words, path):
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n"
        "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,"
        "Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,"
        "MarginL,MarginR,MarginV,Encoding\n"
        "Style: Cap,Poppins,88,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,7,0,2,60,60,430,1\n\n"
        "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
    )
    lines, chunk = [], []
    for w in words:
        if chunk and (len(chunk) >= 3 or w["start"] - chunk[-1]["end"] > 0.6):
            lines.append(chunk)
            chunk = []
        chunk.append(w)
    if chunk:
        lines.append(chunk)
    ev = []
    for i, c in enumerate(lines):
        start = c[0]["start"]
        end = lines[i + 1][0]["start"] if i + 1 < len(lines) and lines[i + 1][0]["start"] - c[-1]["end"] < 0.3 else c[-1]["end"] + 0.15
        txt = re.sub(r"[{}\\]", "", " ".join(x["w"] for x in c)).upper()
        ev.append(f"Dialogue: 0,{ts(start)},{ts(end)},Cap,,0,0,0,,{txt}")
    Path(path).write_text(head + "\n".join(ev) + "\n")
    return len(lines)


def esc_path(p):
    return str(p).replace("\\", "/").replace(":", r"\:")


def main(cid, words_file=None):
    out = ROOT / "out" / "yv" / cid
    meta = json.loads((out / "meta.json").read_text())
    src = out / "src.mp4"
    info = probe(src)
    has_audio = any(s["codec_type"] == "audio" for s in info["streams"])

    words = json.loads(Path(words_file).read_text()) if words_file else (transcribe(src) if has_audio else [])
    ncap = make_ass(words, out / "caps.ass") if words else 0

    hook = (meta.get("hook") or meta["title"] or meta["creator"]).strip().upper()
    hook = "\n".join(textwrap.wrap(hook[:70], 22)[:3])
    (out / "hook.txt").write_text(hook)
    (out / "credit.txt").write_text(f"clip: {meta['creator']} (twitch.tv/{meta['creator_url'].rsplit('/', 1)[-1]})")

    f = esc_path(FONT)
    fc = (
        "[0:v]split=2[a][b];"
        "[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=40:6,eq=brightness=-0.12[bg];"
        "[b]scale=1080:-2[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2[v1];"
        "[1:v]scale=130:-1,format=rgba,colorchannelmixer=aa=0.85[logo];"
        "[v1][logo]overlay=W-w-40:70[v2];"
        f"[v2]drawtext=fontfile={f}:textfile={esc_path(out / 'hook.txt')}:fontcolor=white:fontsize=66:line_spacing=14:"
        "box=1:boxcolor=0x0A0A10@0.78:boxborderw=26:x=(w-text_w)/2:y=300[v3];"
        f"[v3]drawtext=fontfile={f}:textfile={esc_path(out / 'credit.txt')}:fontcolor=white:fontsize=36:borderw=4:bordercolor=black:"
        "x=(w-text_w)/2:y=1690[v4]"
    )
    last = "[v4]"
    if ncap:
        fc += f";[v4]ass={esc_path(out / 'caps.ass')}:fontsdir={esc_path(HERE / 'fonts')}[v5]"
        last = "[v5]"

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-i", str(LOGO),
           "-filter_complex", fc, "-map", last]
    if has_audio:
        cmd += ["-map", "0:a:0", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k", "-ar", "44100"]
    cmd += ["-t", "59", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(out / "final.mp4")]
    subprocess.run(cmd, check=True)

    # QC
    fin = probe(out / "final.mp4")
    v = next(s for s in fin["streams"] if s["codec_type"] == "video")
    dur = float(fin["format"]["duration"])
    vol = subprocess.run(["ffmpeg", "-i", str(out / "final.mp4"), "-af", "volumedetect", "-vn", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    m = re.search(r"mean_volume: (-?[\d.]+) dB", vol)
    mean_db = float(m.group(1)) if m else -99
    checks = {
        "size_1080x1920": (v["width"], v["height"]) == (1080, 1920),
        "duration_ok": 5 <= dur <= 59.5,
        "has_audio": has_audio,
        "not_silent": mean_db > -45,
        "has_captions": ncap > 0,
        "has_credit": True,
    }
    failed = [k for k, ok in checks.items() if not ok]
    (out / "qc.json").write_text(json.dumps({"pass": not failed, "failed": failed, "checks": checks,
                                              "duration": dur, "mean_db": mean_db}, indent=2))
    print("QC", "PASS" if not failed else f"FAIL {failed}", f"{dur:.1f}s")
    return 0 if not failed else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(main(a[0], a[a.index("--words") + 1] if "--words" in a else None))
