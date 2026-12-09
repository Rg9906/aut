"""Upload a QC-passed Yappvault Short.

Usage: python yappvault/upload.py <clip_id>
Env:   YT_CLIENT_ID, YT_CLIENT_SECRET   (shared with the Code&Quills pipeline)
       YV_REFRESH_TOKEN                 (token created while logged in as the Yappvault channel)
       YV_PRIVACY = private | unlisted | public   (default private)
Refuses to run if state/PAUSE or state/YV_PAUSE exists, or QC did not pass.
"""
import json
import os
import sys
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT = Path(__file__).resolve().parent.parent
TOKEN_URI = "https://oauth2.googleapis.com/token"


def description(meta):
    lines = [
        meta["title"],
        "",
        f"🎥 Clip from {meta['creator']}'s stream. All credit to them, go watch and follow: {meta['creator_url']}",
        f"Original clip: {meta['clip_url']}",
        "",
        "Subscribe to Yappvault for the best stream moments, locked & loaded. 🔐",
        "Streamer or rights holder and want a clip removed? Tell us in a comment or via the channel's contact email and we'll take it down right away.",
        "",
        "#shorts #streamer #clips #yappvault",
    ]
    return "\n".join(lines)


def main(cid):
    if (ROOT / "state" / "PAUSE").exists() or (ROOT / "state" / "YV_PAUSE").exists():
        print("PAUSE file present, not publishing")
        return 0
    out = ROOT / "out" / "yv" / cid
    meta = json.loads((out / "meta.json").read_text())
    qc = json.loads((out / "qc.json").read_text())
    if not qc["pass"]:
        print("QC failed, not publishing:", qc["failed"])
        return 1

    creds = Credentials(None, refresh_token=os.environ["YV_REFRESH_TOKEN"], token_uri=TOKEN_URI,
                        client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"])
    yt = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": f"{meta['title']} 😭 | {meta['creator']}"[:100],
            "description": description(meta),
            "tags": ["shorts", "streamer", "clips", meta["creator"], "yappvault"],
            "categoryId": "24",  # Entertainment
        },
        "status": {
            "privacyStatus": os.environ.get("YV_PRIVACY", "private") or "private",
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": False,
        },
    }
    media = MediaFileUpload(str(out / "final.mp4"), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"uploaded {int(status.progress() * 100)}%")
    print("video id:", resp["id"], "privacy:", body["status"]["privacyStatus"])

    used_file = ROOT / "state" / "yv_used.json"
    used = json.loads(used_file.read_text()) if used_file.exists() else []
    used.append(cid)
    used_file.parent.mkdir(exist_ok=True)
    used_file.write_text(json.dumps(used, indent=2))
    (ROOT / "state" / f"yv_video_{cid}.json").write_text(json.dumps({"youtube_id": resp["id"], "creator": meta["creator"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
