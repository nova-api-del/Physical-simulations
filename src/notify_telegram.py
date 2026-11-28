"""Send one Telegram message saying what happened in this run.

Uses only the standard library, so it still works when package installation failed.
The bot token is never printed.
"""
import json, os, sys, urllib.error, urllib.request
from pathlib import Path

NAMES = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")


def env(name):
    return os.getenv(name, "").strip()


def platform(label, prefix, link):
    outcome, error = env(f"{prefix}_OUTCOME"), env(f"{prefix}_ERROR")
    if outcome == "failure":
        return f"❌ {label}: فشل النشر\n{error or 'شوف سجل التشغيلة'}", "failed"
    if outcome == "success" and link:
        return f"✅ {label}: انتشر\n{link}", "published"
    if outcome == "success":
        return f"⚪ {label}: مو مربوط (المفاتيح ما مضافة)", "off"
    return f"⚪ {label}: ما انطلب النشر", "off"


def message():
    youtube = env("YT_URL")
    if youtube and env("YT_PRIVACY") not in ("", "public"):
        youtube += f"\n(الظهور: {env('YT_PRIVACY')})"
    instagram = env("IG_URL") or ("رقم المنشور " + env("IG_ID") if env("IG_ID") else "")
    lines = [platform("يوتيوب", "YT", youtube), platform("انستقرام", "IG", instagram)]
    states = {state for _, state in lines}

    if env("GENERATE_OUTCOME") != "success":
        parts = ["❌ التشغيلة فشلت وما انصنع المقطع"]
    else:
        if "failed" in states:
            head = "⚠️ انصنع المقطع بس النشر بيه مشكلة"
        elif "published" in states:
            head = "🎉 انتشر مقطع جديد"
        else:
            head = "🎬 انصنع مقطع بدون نشر"
        parts = [head]
        try:
            parts.append(json.loads(Path("metadata.json").read_text(encoding="utf-8"))["title"])
        except (OSError, ValueError, KeyError):
            pass
        parts += [text for text, _ in lines]
    if env("RUN_URL"):
        parts.append("التفاصيل: " + env("RUN_URL"))
    return "\n\n".join(parts)


def main():
    missing = [n for n in NAMES if not env(n)]
    if missing:
        print("Telegram notice skipped. Missing secrets: " + ", ".join(missing))
        return
    api = env("TELEGRAM_API") or "https://api.telegram.org"
    request = urllib.request.Request(
        f"{api}/bot{env(NAMES[0])}/sendMessage",
        data=json.dumps({"chat_id": env(NAMES[1]), "text": message()}).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            ok = json.load(r).get("ok")
    except urllib.error.HTTPError as e:
        try:
            detail = json.load(e).get("description")
        except ValueError:
            detail = ""
        raise SystemExit(f"Telegram notice failed: HTTP {e.code}: {detail}")
    except Exception as e:  # the exception text may contain the URL, which holds the token
        raise SystemExit(f"Telegram notice failed: {type(e).__name__}")
    if not ok:
        raise SystemExit("Telegram notice failed: not accepted")
    print("Telegram notice sent")


if __name__ == "__main__":
    sys.exit(main())
