"""Publish output.mp4 as an Instagram Reel through Buffer immediately."""
import base64, json, os
from pathlib import Path
import requests

API_URL = "https://api.buffer.com"
UPLOAD_URL = "https://uploads.buffer.com/uploads"

def gql(session, query, variables=None):
    response = session.post(API_URL, json={"query": query, "variables": variables or {}}, timeout=90)
    if not response.ok:
        raise SystemExit(f"Buffer API HTTP {response.status_code}: {response.text[:800]}")
    data = response.json()
    if data.get("errors"):
        raise SystemExit("Buffer GraphQL error: " + "; ".join(e.get("message", "Unknown error") for e in data["errors"]))
    return data.get("data") or {}

def main():
    key = os.getenv("BUFFER_API_KEY", "").strip()
    if not key:
        print("Instagram via Buffer skipped: BUFFER_API_KEY secret is not configured.")
        return
    video, metadata_path = Path("output.mp4"), Path("metadata.json")
    if not video.is_file() or not metadata_path.is_file():
        raise SystemExit("Instagram via Buffer failed: output.mp4 or metadata.json is missing.")
    meta = json.loads(metadata_path.read_text(encoding="utf-8"))
    title = (meta.get("title") or "Ball Escape").replace(" #shorts", "").strip()
    desc = (meta.get("description") or "").replace("#shorts", "#reels").strip()
    caption = title + ("\n\n" + desc if desc else "")
    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    account = gql(session, "query { account { organizations { id name } } }")
    orgs = (account.get("account") or {}).get("organizations") or []
    if not orgs:
        raise SystemExit("Buffer API returned no organizations.")
    org_id = orgs[0]["id"]
    data = gql(session, """query Channels($orgId: OrganizationId!) {
      channels(input: { organizationId: $orgId }) { id name service type }
    }""", {"orgId": org_id})
    channels = data.get("channels") or []
    matches = [c for c in channels if (c.get("service") or "").lower() == "instagram"]
    if len(matches) != 1:
        raise SystemExit(f"Expected exactly one Instagram channel in first Buffer organization; found {len(matches)}.")
    channel = matches[0]
    if (channel.get("type") or "").lower() == "profile":
        raise SystemExit("Instagram is connected as a personal profile. Buffer requires a Creator or Business account for automatic publishing; personal profiles only support reminders.")
    meta_header = "filename " + base64.b64encode(video.name.encode()).decode() + ",organizationId " + base64.b64encode(str(org_id).encode()).decode()
    with video.open("rb") as fh:
        upload = requests.post(UPLOAD_URL, headers={
            "Authorization": f"Bearer {key}", "Tus-Resumable": "1.0.0",
            "Content-Type": "application/offset+octet-stream",
            "Upload-Length": str(video.stat().st_size), "Upload-Metadata": meta_header,
        }, data=fh, timeout=900)
    if upload.status_code not in (200, 201):
        raise SystemExit(f"Buffer media upload failed: HTTP {upload.status_code}: {upload.text[:800]}")
    asset = upload.json()
    if asset.get("status") != "ready" or not asset.get("id"):
        raise SystemExit("Buffer media asset is not ready: " + json.dumps(asset, ensure_ascii=False)[:800])
    mutation = """mutation CreateInstagramPost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess { post { id text dueAt status shareMode } }
        ... on MutationError { message }
      }
    }"""
    result = gql(session, mutation, {"input": {
        "text": caption[:2200], "channelId": channel["id"],
        "schedulingType": "automatic", "mode": "shareNow",
        "assets": [{"video": {"id": asset["id"], "metadata": {"thumbnailOffset": 1000}}}],
        "metadata": {"instagram": {"type": "reel", "shouldShareToFeed": True}},
    }})
    action = result.get("createPost") or {}
    post = action.get("post")
    if not post:
        raise SystemExit("Buffer did not confirm Instagram Reel creation: " + json.dumps(action, ensure_ascii=False)[:1000])
    print(f"Instagram immediate Reel publish request accepted by Buffer: post_id={post.get('id')} channel={channel.get('name')} status={post.get('status')} dueAt={post.get('dueAt')}")

if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as exc:
        raise SystemExit(f"Buffer network error: {exc}")
