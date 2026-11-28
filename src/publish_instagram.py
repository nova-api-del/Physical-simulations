"""Publish output.mp4 as an Instagram Reel (official Graph API, resumable upload).

Needs an Instagram professional account linked to a Facebook Page. Secrets come
from the environment and are never printed; if missing, publishing is skipped.
"""
import json, os, sys, time
from pathlib import Path
import requests
from report import report, scrub

VERSION = "v26.0"
GRAPH = f"https://graph.facebook.com/{VERSION}"
NAMES = ("INSTAGRAM_USER_ID", "INSTAGRAM_ACCESS_TOKEN")


def call(stage, method, url, **kwargs):
    try:
        r = requests.request(method, url, **kwargs)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise SystemExit(scrub(f"Instagram {stage} failed: {type(e).__name__}: {e}"))
    if not r.ok or "error" in data:
        err = data.get("error") or data.get("debug_info") or {}
        detail = " | ".join(f"{k} {err[k]}" for k in
                            ("type", "code", "error_subcode", "error_user_msg") if err.get(k))
        raise SystemExit(scrub(
            f"Instagram {stage} failed: HTTP {r.status_code}: {err.get('message')} {detail}"))
    return data


def main():
    creds = {n: os.getenv(n, "").strip() for n in NAMES}
    missing = [n for n, v in creds.items() if not v]
    if missing:
        print("Instagram publishing skipped. Missing secrets: " + ", ".join(missing))
        return
    user, token = creds[NAMES[0]], creds[NAMES[1]]
    auth = {"Authorization": f"OAuth {token}"}
    video = Path("output.mp4")
    meta = json.loads(Path("metadata.json").read_text(encoding="utf-8"))
    caption = meta["title"].replace(" #shorts", "") + "\n\n" + \
        meta["description"].replace("#shorts", "#reels")

    box = call("create", "POST", f"{GRAPH}/{user}/media", headers=auth, timeout=60,
               data={"media_type": "REELS", "upload_type": "resumable", "caption": caption})
    container = box["id"]
    upload_url = box.get("uri") or \
        f"https://rupload.facebook.com/ig-api-upload/{VERSION}/{container}"
    with video.open("rb") as f:
        call("upload", "POST", upload_url, data=f, timeout=900,
             headers={**auth, "offset": "0", "file_size": str(video.stat().st_size)})

    for _ in range(40):  # up to 10 minutes of processing
        state = call("status", "GET", f"{GRAPH}/{container}", headers=auth, timeout=60,
                     params={"fields": "status_code,status"})
        status = state.get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise SystemExit(scrub(f"Instagram processing ended with status {status}: "
                                   f"{state.get('status')}"))
        time.sleep(15)
    else:
        raise SystemExit("Instagram processing timed out")

    # One attempt only: retrying a publish can create duplicate posts.
    result = call("publish", "POST", f"{GRAPH}/{user}/media_publish", headers=auth,
                  timeout=120, data={"creation_id": container})
    print(f"Instagram Reel published, media id {result['id']}")
    report(media_id=result["id"])
    try:  # the link is only for the notice; the Reel is already published
        link = call("link", "GET", f"{GRAPH}/{result['id']}", headers=auth, timeout=60,
                    params={"fields": "permalink"}).get("permalink")
        if link:
            report(url=link)
    except SystemExit as e:
        print(e)


if __name__ == "__main__":
    sys.exit(main())
