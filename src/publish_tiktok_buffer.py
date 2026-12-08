"""Publish the generated Ball Escape video to the connected TikTok channel through Buffer.

Requires BUFFER_API_KEY with assets:write scope. The script discovers the user's
organization and connected TikTok channel, uploads output.mp4 to Buffer, then
adds it to the channel queue. It does not touch YouTube publishing.
"""
import base64
import json
import os
import sys
from pathlib import Path

import requests

API_URL = "https://api.buffer.com"
UPLOAD_URL = "https://uploads.buffer.com/uploads"


def gql(session, query, variables=None):
    response = session.post(
        API_URL,
        json={"query": query, "variables": variables or {}},
        timeout=90,
    )
    if not response.ok:
        raise SystemExit(f"Buffer API HTTP {response.status_code}: {response.text[:800]}")
    data = response.json()
    if data.get("errors"):
        messages = "; ".join(e.get("message", "Unknown GraphQL error") for e in data["errors"])
        raise SystemExit(f"Buffer GraphQL error: {messages}")
    return data.get("data") or {}


def main():
    api_key = os.getenv("BUFFER_API_KEY", "").strip()
    if not api_key:
        print("TikTok via Buffer skipped: BUFFER_API_KEY secret is not configured.")
        return

    video = Path("output.mp4")
    metadata_path = Path("metadata.json")
    if not video.is_file() or not metadata_path.is_file():
        raise SystemExit("TikTok via Buffer failed: output.mp4 or metadata.json is missing.")

    meta = json.loads(metadata_path.read_text(encoding="utf-8"))
    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    })

    account = gql(session, "query { account { organizations { id name } } }")
    organizations = (account.get("account") or {}).get("organizations") or []
    if not organizations:
        raise SystemExit("Buffer API returned no organizations for this account.")
    org = organizations[0]
    org_id = org["id"]

    channel_data = gql(
        session,
        """query Channels($orgId: OrganizationId!) {
          channels(input: { organizationId: $orgId }) {
            id
            name
            service
            type
          }
        }""",
        {"orgId": org_id},
    )
    channels = channel_data.get("channels") or []
    tiktok_channels = [c for c in channels if (c.get("service") or "").lower() == "tiktok"]
    if len(tiktok_channels) != 1:
        found = ", ".join(f'{c.get("name")} ({c.get("service")})' for c in channels)
        raise SystemExit(
            "Expected exactly one connected TikTok channel in the first Buffer organization; "
            f"found {len(tiktok_channels)}. Channels: {found or 'none'}"
        )
    channel = tiktok_channels[0]

    size = video.stat().st_size
    filename = video.name
    metadata_header = (
        "filename " + base64.b64encode(filename.encode()).decode()
        + ",organizationId " + base64.b64encode(org_id.encode()).decode()
    )
    with video.open("rb") as file_handle:
        upload = requests.post(
            UPLOAD_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Tus-Resumable": "1.0.0",
                "Content-Type": "application/offset+octet-stream",
                "Upload-Length": str(size),
                "Upload-Metadata": metadata_header,
            },
            data=file_handle,
            timeout=900,
        )
    if upload.status_code not in (200, 201):
        raise SystemExit(
            f"Buffer media upload failed: HTTP {upload.status_code}: {upload.text[:800]}"
        )
    asset = upload.json()
    if asset.get("status") != "ready" or not asset.get("id"):
        raise SystemExit(
            f"Buffer media asset is not ready: {json.dumps(asset, ensure_ascii=False)[:800]}"
        )

    caption = (meta.get("description") or meta.get("title") or "Ball Escape").strip()
    mutation = """mutation CreateTikTokPost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post { id text dueAt status }
        }
        ... on MutationError { message }
      }
    }"""
    result = gql(
        session,
        mutation,
        {
            "input": {
                "text": caption[:2200],
                "channelId": channel["id"],
                "schedulingType": "automatic",
                "mode": "shareNow",
                "assets": [{"video": {"id": asset["id"], "metadata": {"thumbnailOffset": 1000}}}],
                "metadata": {"tiktok": {"isAiGenerated": False}},
            }
        },
    )
    action = result.get("createPost") or {}
    post = action.get("post")
    if not post:
        raise SystemExit(
            "Buffer did not confirm TikTok post creation: "
            + json.dumps(action, ensure_ascii=False)[:1000]
        )
    print(
        "TikTok immediate publish request accepted by Buffer: "
        f"post_id={post.get('id')} channel={channel.get('name')} dueAt={post.get('dueAt')}"
    )


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as exc:
        raise SystemExit(f"Buffer network error: {exc}")
