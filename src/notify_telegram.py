"""Send one Telegram message saying what happened in this run, and why if it failed.

Uses only the standard library, so it still works when package installation failed.
The bot token is never printed.
"""
import json, os, re, sys, urllib.error, urllib.request
from pathlib import Path
from report import scrub

NAMES = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
LIMIT = 4000  # Telegram rejects messages longer than 4096 characters

STEP_NAMES = {
    "checkout": "سحب الكود من GitHub",
    "python": "تجهيز بايثون",
    "ffmpeg": "تنصيب FFmpeg والخطوط",
    "packages": "تنصيب مكتبات بايثون",
    "generate": "صناعة المقطع",
    "artifact": "حفظ المقطع بـ GitHub",
    "youtube": "النشر على يوتيوب",
    "instagram": "النشر على انستقرام",
}

# (steps it applies to, text to look for in the log, cause and fix)
HINTS = (
    ("youtube", r"has not been used in project|accessNotConfigured|SERVICE_DISABLED",
     "YouTube Data API مو مفعّلة بمشروع Google. افتح الرابط الموجود بنص الخطأ واضغط Enable."),
    ("youtube", r"invalid_grant",
     "توكن يوتيوب انتهى أو انلغى. طلّع Refresh token جديد من OAuth Playground وحدّث السر "
     "YOUTUBE_REFRESH_TOKEN، وتأكد إن التطبيق In production."),
    ("youtube", r"invalid_client|unauthorized_client",
     "YOUTUBE_CLIENT_ID أو YOUTUBE_CLIENT_SECRET غلط، أو مو لنفس العميل الي طلع منه التوكن."),
    ("youtube", r"quotaExceeded|uploadLimitExceeded|rateLimitExceeded",
     "وصلت حد الرفع المسموح. انتظر 24 ساعة."),
    ("youtube", r"youtubeSignupRequired",
     "حساب Google الي طلع منه التوكن ما بيه قناة يوتيوب."),
    ("youtube", r"insufficientPermissions|insufficient authentication scopes",
     "التوكن ما بيه صلاحية الرفع. طلّعه من جديد بنطاق youtube.upload."),
    ("youtube", r"invalidTitle|invalidDescription|invalidTags",
     "يوتيوب رفض عنوان المقطع أو وصفه أو الوسوم."),
    ("instagram", r"(?i)access token|session has expired|code 190",
     "توكن انستقرام انتهى أو غلط. حدّث السر INSTAGRAM_ACCESS_TOKEN."),
    ("instagram", r"(?i)permission",
     "توكن انستقرام ما بيه صلاحية النشر (instagram_content_publish)."),
    ("instagram", r"processing ended|processing timed out",
     "انستقرام ما كدر يعالج الفيديو."),
    ("youtube instagram", r"ConnectionError|Timeout|timed out|HTTP 5\d\d",
     "انقطاع اتصال أو خلل مؤقت. تأكد من القناة قبل ما تعيد التشغيل حتى لا يتكرر المقطع."),
    ("*", r"No space left", "امتلأت مساحة السيرفر."),
    ("*", r"ModuleNotFoundError|No matching distribution",
     "مكتبة بايثون ما تنصبت أو ناقصة من requirements.txt."),
    ("ffmpeg packages python", r".",
     "فشل تنصيب الأدوات، غالباً خلل مؤقت. التشغيلة الجاية تعيد المحاولة."),
    ("generate", r"Traceback|Error", "خطأ بكود صناعة المقطع أو بـ FFmpeg."),
)


def env(name):
    return os.getenv(name, "").strip()


def log_lines(step):
    try:
        text = Path(env("LOG_DIR") or "logs", f"{step}.log").read_text(
            encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [line.rstrip() for line in scrub(text).splitlines() if line.strip()][-30:]


def explain(step, text):
    for steps, pattern, hint in HINTS:
        if (steps == "*" or step in steps.split()) and re.search(pattern, text):
            return hint
    return "سبب ما معروف مسبقاً. دز هذي الرسالة لـ Claude حتى يحللها."


def failure(step, room):
    lines = log_lines(step)
    text = "\n".join(lines)
    block = f"🔴 الخطوة الفاشلة: {STEP_NAMES.get(step, step)}"
    if not text:
        return block + "\nما أكو نص خطأ محفوظ لهاي الخطوة. افتح رابط التفاصيل."
    if len(text) > room:  # the end of a log is where the error is
        text = "…" + text[-room:]
    return f"{block}\n\nالسبب: {explain(step, chr(10).join(lines))}\n\nنص الخطأ:\n{text}"


def platform(label, step, blocked):
    outcome, link = step.get("outcome"), step.get("outputs", {}).get("url", "")
    if outcome == "failure":
        return f"❌ {label}: فشل النشر", "failed"
    if outcome == "success":
        outputs = step.get("outputs", {})
        if outputs.get("media_id") and not link:
            link = "رقم المنشور " + outputs["media_id"]
        if not link:
            return f"⚪ {label}: مو مربوط (المفاتيح ما مضافة)", "off"
        if outputs.get("privacy", "public") != "public":
            link += f"\n(الظهور: {outputs['privacy']})"
        return f"✅ {label}: انتشر\n{link}", "published"
    if blocked:
        return f"⚪ {label}: ما وصلنا للنشر", "off"
    return f"⚪ {label}: ما انطلب النشر", "off"


def message():
    try:
        steps = json.loads(env("STEPS") or "{}")
    except ValueError:
        steps = {}
    failed = [s for s in STEP_NAMES if steps.get(s, {}).get("outcome") == "failure"]
    cancelled = env("JOB_STATUS") == "cancelled"
    made = steps.get("generate", {}).get("outcome") == "success"
    early = any(s not in ("youtube", "instagram") for s in failed)
    lines = [platform(label, steps.get(step, {}), early or cancelled)
             for label, step in (("يوتيوب", "youtube"), ("انستقرام", "instagram"))]
    states = {state for _, state in lines}

    if cancelled:
        parts = ["⏱️ انلغت التشغيلة، أو تجاوزت 30 دقيقة"]
    elif not made:
        parts = ["❌ التشغيلة فشلت وما انصنع المقطع"]
    elif failed or env("JOB_STATUS") == "failure":
        parts = ["⚠️ انصنع المقطع بس صارت مشكلة"]
    elif "published" in states:
        parts = ["🎉 انتشر مقطع جديد"]
    else:
        parts = ["🎬 انصنع مقطع بدون نشر"]
    if made:
        try:
            parts.append(json.loads(Path("metadata.json").read_text(encoding="utf-8"))["title"])
        except (OSError, ValueError, KeyError):
            pass
        parts += [text for text, _ in lines]
    parts += [failure(step, 2200 // len(failed)) for step in failed]

    body = "\n\n".join(parts)
    tail = "\n\nالتفاصيل: " + env("RUN_URL") if env("RUN_URL") else ""
    if len(body) + len(tail) > LIMIT:
        body = body[:LIMIT - len(tail) - 1] + "…"
    return body + tail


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
