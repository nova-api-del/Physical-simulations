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
    "youtube": "النشر المباشر على YouTube",
    "buffer_publish": "النشر الفوري عبر Buffer على المنصات الثلاث",
}

# (steps it applies to, text to look for in the log, cause and fix)
HINTS = (
    ("youtube", r"invalid_grant|HTTP 401",
     "رمز YouTube منتهي أو ملغي. طلّع YOUTUBE_REFRESH_TOKEN جديد وحدّثه في GitHub Secrets."),
    ("youtube", r"quotaExceeded|uploadLimitExceeded",
     "وصلت حد الرفع اليومي بيوتيوب. انتظر لباچر."),
    ("buffer_publish", r"HTTP 401|Unauthorized|invalid token",
     "مفتاح Buffer غير صحيح أو انتهت صلاحيته. أنشئ API key جديداً وحدّث BUFFER_API_KEY في GitHub Secrets."),
    ("buffer_publish", r"HTTP 429|rate limit|usage limit",
     "وصلت إلى حد طلبات Buffer. راجع حدود API وانتظر تجددها قبل إعادة المحاولة."),
    ("buffer_publish", r"personal profile|Creator or Business",
     "حساب Instagram شخصي؛ حوّله إلى Creator أو Business حتى يسمح Buffer بالنشر التلقائي."),
    ("buffer_publish", r"disconnected|locked|not connected",
     "إحدى القنوات مفصولة أو مقفلة في Buffer. أعد ربطها أو تحقق من حالة الاشتراك."),
    ("buffer_publish", r"processing|asset is not ready",
     "Buffer لم يجهّز ملف الفيديو بعد. راجع سجل الرفع ثم أعد المحاولة بحذر لتجنب التكرار."),
    ("*", r"No space left", "امتلأت مساحة بيئة التشغيل."),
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


def message():
    try:
        steps = json.loads(env("STEPS") or "{}")
    except ValueError:
        steps = {}

    made = steps.get("generate", {}).get("outcome") == "success"
    youtube = steps.get("youtube", {})
    youtube_state = youtube.get("outcome")
    youtube_url = youtube.get("outputs", {}).get("url")
    buffer_state = steps.get("buffer_publish", {}).get("outcome")
    cancelled = env("JOB_STATUS") == "cancelled"
    earlier = [
        name for name in ("checkout", "python", "ffmpeg", "packages", "generate", "artifact")
        if steps.get(name, {}).get("outcome") == "failure"
    ]
    failed = [name for name, state in (("youtube", youtube_state), ("buffer_publish", buffer_state))
              if state == "failure"]

    if cancelled:
        parts = ["⏱️ انلغت التشغيلة أو تجاوزت 30 دقيقة"]
    elif not made:
        parts = ["❌ فشل إنشاء الفيديو"]
    elif youtube_state in (None, "skipped") and buffer_state in (None, "skipped"):
        parts = ["🎬 أُنشئ الفيديو وحُفظ كـ Artifact دون نشر."]
    else:
        parts = ["⚠️ أُنشئ الفيديو لكن النشر ما اكتمل." if failed else "🚀 أُنشئ الفيديو."]
        if youtube_state == "success":
            parts.append(f"✅ YouTube: {youtube_url}" if youtube_url
                         else "⏭️ YouTube: ما انتشر، أسرار YouTube ناقصة.")
        elif youtube_state == "failure":
            parts.append("❌ YouTube: فشل النشر")
        if buffer_state == "success":
            parts.append("✅ Instagram • TikTok • X: قَبِل Buffer الطلب (مو تأكيد إنه ظهر بعد).")
        elif buffer_state == "failure":
            parts.append("❌ Instagram • TikTok • X: فشل النشر عبر Buffer")
        for name in failed:
            parts.append(failure(name, 2200 // len(failed)))

    if made:
        try:
            title = json.loads(Path("metadata.json").read_text(encoding="utf-8")).get("title")
            if title:
                parts.insert(1, title)
        except (OSError, ValueError):
            pass

    for step in earlier:
        parts.append(failure(step, max(500, 2200 // max(1, len(earlier)))))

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
