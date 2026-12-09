"""Pick the next clip for Yappvault and download it.

Only creators with approved=true in yappvault/creators.json are ever touched.
Runs in GitHub Actions (needs internet + yt-dlp). Prints the chosen clip id on stdout,
or prints nothing and exits 0 when there is nothing eligible.

Output: out/yv/<id>/src.mp4 and out/yv/<id>/meta.json
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((Path(__file__).parent / "creators.json").read_text())
USED_FILE = ROOT / "state" / "yv_used.json"


def ytdlp(*args):
    r = subprocess.run(["yt-dlp", *args], capture_output=True, text=True)
    if r.returncode != 0:
        print("yt-dlp failed:", r.stderr.strip()[-300:], file=sys.stderr)
        return None
    return r.stdout


def list_candidates(creator, rng, n):
    url = f"https://www.twitch.tv/{creator['twitch']}/clips?filter=clips&range={rng}"
    out = ytdlp("-J", "--flat-playlist", "--playlist-end", str(n), url)
    if not out:
        return []
    return [e.get("url") or e.get("webpage_url") for e in json.loads(out).get("entries", []) if e]


def clip_info(url):
    out = ytdlp("-J", "--no-playlist", url)
    return json.loads(out) if out else None


def main():
    if (ROOT / "state" / "PAUSE").exists() or (ROOT / "state" / "YV_PAUSE").exists():
        print("paused", file=sys.stderr)
        return 0
    d = CFG["defaults"]
    used = set(json.loads(USED_FILE.read_text())) if USED_FILE.exists() else set()
    approved = [c for c in CFG["creators"] if c.get("approved")]
    if not approved:
        print("no approved creators in creators.json, nothing to do", file=sys.stderr)
        return 0

    best = None
    for c in approved:
        for url in list_candidates(c, d["range"], d["candidates_per_creator"]):
            info = clip_info(url)
            if not info:
                continue
            cid = info.get("id")
            dur = info.get("duration") or 0
            views = info.get("view_count") or 0
            if not cid or cid in used:
                continue
            if not (d["min_seconds"] <= dur <= d["max_seconds"]) or views < d["min_views"]:
                continue
            if best is None or views > best["views"]:
                best = {
                    "id": cid, "title": (info.get("title") or "").strip(), "creator": c["name"],
                    "creator_url": f"https://www.twitch.tv/{c['twitch']}", "clip_url": info.get("webpage_url") or url,
                    "views": views, "duration": dur, "proof_url": c.get("proof_url", ""),
                }
    if not best:
        print("no eligible clip found", file=sys.stderr)
        return 0

    out = ROOT / "out" / "yv" / best["id"]
    out.mkdir(parents=True, exist_ok=True)
    if ytdlp("-f", "best[height<=1080]/best", "--no-playlist", "-o", str(out / "src.%(ext)s"), best["clip_url"]) is None:
        return 1
    src = next(out.glob("src.*"))
    if src.suffix != ".mp4":
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c", "copy", str(out / "src.mp4")], check=True)
    (out / "meta.json").write_text(json.dumps(best, indent=2))
    print(best["id"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
