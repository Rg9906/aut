# Yappvault (clip channel)

Daily Shorts of streamer moments, built in GitHub Actions (`.github/workflows/yappvault.yml`, 18:00 IST).

Flow: `fetch.py` (top recent Twitch clip from an **approved** creator) -> `render.py` (vertical layout, whisper captions, hook, credit, logo, loudness, QC) -> `upload.py` (YouTube, private by default).

## Safety rails
- `creators.json`: a creator is ignored unless `approved` is `true`. All start `false`. Flip one only after you have written permission or an official clipping program that covers what you post, and put the link in `proof_url`.
- Videos go up **private** until you put `unlisted` or `public` in `state/yv_privacy`.
- `state/YV_PAUSE` (Yappvault only) or `state/PAUSE` (everything) stops posting.
- Every Short credits the streamer on screen and in the description, with the original clip link.
- Reminder: YouTube's reused-content policy applies even with permission. Add real value per Short (hook, captions, commentary); plain re-uploads lose reach.

## One-time setup (needs your login, tokens never go in chat)
1. In the Google Cloud project from the Code&Quills setup, make sure the OAuth consent screen is "In production".
2. On your laptop: `python pipeline/auth.py`, and in Google's account chooser pick the **Yappvault** channel (not Code&Quills). Copy the printed refresh token.
3. Repo Settings > Secrets > Actions: add `YV_REFRESH_TOKEN`. (`YT_CLIENT_ID` and `YT_CLIENT_SECRET` are already there.)
4. Approve at least one creator in `creators.json`, then run the workflow once from the Actions tab (Run workflow) and check the private upload.

## Test the look without network
`python yappvault/render.py <id> --words words.json` with `out/yv/<id>/src.mp4` + `meta.json` in place.
