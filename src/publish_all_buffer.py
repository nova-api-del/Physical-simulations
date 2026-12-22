"""Publish each generated Ball Escape video immediately to YouTube, TikTok and Instagram via Buffer."""
import base64
import json
import os
import sys
from pathlib import Path

import requests

API_URL = "https://api.buffer.com"
UPLOAD_URL = "https://uploads.buffer.com/uploads"
TARGET_SERVICES = ("youtube", "tiktok", "instagram")


def gql(session, query, variables=None):
    response = session.post(
        API_URL,
        json={"query": query, "variables": variables or {}},
        timeout=90,
    )
    if not response.ok:
        raise RuntimeError(f"Buffer API HTTP {response.status_code}: {response.text[:800]}")
    data = response.json()
    if data.get("errors"):
        messages = "; ".join(
            error.get("message", "Unknown GraphQL error")
            for error in data["errors"]
        )
        raise RuntimeError(f"Buffer GraphQL error: {messages}")
    return data.get("data") or {}


def upload_video(session, organization_id, video):
    metadata = (
        "filename " + base64.b64encode(video.name.encode()).decode()
        + ",organizationId " + base64.b64encode(organization_id.encode()).decode()
    )
    with video.open("rb") as handle:
        response = requests.post(
            UPLOAD_URL,
            headers={
                "Authorization": session.headers["Authorization"],
                "Tus-Resumable": "1.0.0",
                "Content-Type": "application/offset+octet-stream",
                "Upload-Length": str(video.stat().st_size),
                "Upload-Metadata": metadata,
            },
            data=handle,
            timeout=900,
        )
    if response.status_code not in (200, 201):
        raise RuntimeError(
            f"Buffer video upload failed: HTTP {response.status_code}: {response.text[:800]}"
        )
    asset = response.json()
    if asset.get("status") != "ready" or not asset.get("id"):
        raise RuntimeError(
            "Buffer video asset is not ready: "
            + json.dumps(asset, ensure_ascii=False)[:800]
        )
    return asset["id"]


def channel_post(session, channel, asset_id, meta, privacy):
    service = (channel.get("service") or "").lower()
    title = (meta.get("title") or "Ball Escape").replace("#shorts", "").strip()[:100]
    description = (meta.get("description") or title).strip()

    metadata = {}
    text = description[:2200]

    if service == "youtube":
        metadata = {
            "youtube": {
                "title": title,
                "categoryId": "24",
                "type": "short",
                "privacy": privacy,
                "madeForKids": False,
                "notifySubscribers": True,
                "isAiGenerated": False,
            }
        }
    elif service == "instagram":
        caption = title + ("\n\n" + description if description else "")
        text = caption[:2200]
        metadata = {
            "instagram": {
                "type": "reel",
                "shouldShareToFeed": True,
            }
        }
    elif service == "tiktok":
        text = description[:2200]
        metadata = {"tiktok": {"isAiGenerated": False}}

    mutation = """mutation CreateImmediateVideoPost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post { id text dueAt status sharedNow shareMode }
        }
        ... on MutationError { message }
      }
    }"""
    result = gql(
        session,
        mutation,
        {
            "input": {
                "text": text,
                "channelId": channel["id"],
                "schedulingType": "automatic",
                "mode": "shareNow",
                "assets": [{"video": {"id": asset_id, "metadata": {"thumbnailOffset": 1000}}}],
                "metadata": metadata,
            }
        },
    )
    action = result.get("createPost") or {}
    post = action.get("post")
    if not post:
        raise RuntimeError(
            f"Buffer did not confirm {service} post creation: "
            + json.dumps(action, ensure_ascii=False)[:1000]
        )
    print(
        f"{service}: Buffer accepted immediate publish request; "
        f"post_id={post.get('id')} status={post.get('status')} "
        f"sharedNow={post.get('sharedNow')} dueAt={post.get('dueAt')}"
    )


def main():
    api_key = os.getenv("BUFFER_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("BUFFER_API_KEY is missing; no platforms were published.")

    video = Path("output.mp4")
    metadata_path = Path("metadata.json")
    if not video.is_file() or not metadata_path.is_file():
        raise SystemExit("output.mp4 or metadata.json is missing.")

    meta = json.loads(metadata_path.read_text(encoding="utf-8"))
    privacy = os.getenv("YOUTUBE_PRIVACY", "public").strip().lower()
    if privacy not in ("public", "unlisted", "private"):
        privacy = "public"

    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    })

    account = gql(session, "query { account { organizations { id name } } }")
    organizations = (account.get("account") or {}).get("organizations") or []
    if not organizations:
        raise SystemExit("Buffer account has no organizations.")

    organization = organizations[0]
    organization_id = organization["id"]
    data = gql(
        session,
        """query Channels($orgId: OrganizationId!) {
          channels(input: { organizationId: $orgId }) {
            id name service type isDisconnected isLocked
          }
        }""",
        {"orgId": organization_id},
    )
    channels = data.get("channels") or []
    targets = {
        service: [
            channel for channel in channels
            if (channel.get("service") or "").lower() == service
        ]
        for service in TARGET_SERVICES
    }

    missing = [service for service, matches in targets.items() if len(matches) == 0]
    duplicates = [service for service, matches in targets.items() if len(matches) > 1]
    if missing or duplicates:
        raise SystemExit(
            "Expected exactly one connected YouTube, TikTok and Instagram channel "
            f"in Buffer organization '{organization.get('name', '')}'. "
            f"Missing: {missing or 'none'}. Duplicates: {duplicates or 'none'}. "
            "No posts were sent."
        )

    selected = [targets[service][0] for service in TARGET_SERVICES]
    unavailable = [
        f"{channel.get('service')} ({channel.get('name')})"
        for channel in selected
        if channel.get("isDisconnected") or channel.get("isLocked")
    ]
    personal_instagram = [
        channel for channel in selected
        if (channel.get("service") or "").lower() == "instagram"
        and (channel.get("type") or "").lower() == "profile"
    ]
    if unavailable:
        raise SystemExit(
            "Buffer channels are disconnected or locked; no posts were sent: "
            + ", ".join(unavailable)
        )
    if personal_instagram:
        raise SystemExit(
            "Instagram is connected as a personal profile. Buffer cannot auto-publish "
            "to it; connect a Creator or Business account. No posts were sent."
        )

    asset_id = upload_video(session, organization_id, video)

    failures = []
    for channel in selected:
        service = (channel.get("service") or "").lower()
        try:
            channel_post(session, channel, asset_id, meta, privacy)
        except Exception as exc:
            failures.append(f"{service}: {exc}")
            print(f"{service} FAILED: {exc}")

    if failures:
        raise SystemExit("One or more Buffer destinations failed: " + " | ".join(failures))
    print("Buffer immediate publishing requests accepted for all three channels.")


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as exc:
        raise SystemExit(f"Buffer network error: {exc}")
