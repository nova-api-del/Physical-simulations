# Ball Escape Auto Shorts

ينشئ المشروع فيديو Short عمودياً (1080×1920) لمحاكاة الكرة والحلقات، ثم ينشر الفيديو نفسه على أربع وجهات:

- YouTube Shorts: نشر مباشر من GitHub Actions باستخدام YouTube Data API وOAuth الخاصين بك.
- Instagram Reels: نشر فوري عبر Buffer.
- TikTok: نشر فوري عبر Buffer.
- X (Twitter): نشر فوري عبر Buffer.

## الجدولة

- يعمل GitHub Actions 12 مرة يومياً، كل ساعتين.
- بتوقيت العراق (UTC+3): 00:30، 02:30، 04:30، 06:30، 08:30، 10:30، 12:30، 14:30، 16:30، 18:30، 20:30، 22:30.
- بعد إنشاء الفيديو، ينفذ خطوة YouTube المباشرة وخطوة Buffer للمنصات الثلاث. خطوة Buffer تستمر حتى لو فشل نشر YouTube، ما دام إنشاء الفيديو نجح.
- Buffer يستخدم وضع shareNow لطلب النشر الفوري، وليس الإضافة إلى جدول المواعيد. قد يستغرق ظهور المنشور وقت معالجة، وقبول الطلب لا يعني اكتمال النشر على المنصة.

## لعبتين بالتناوب

- التشغيلة ذات الرقم الزوجي: لعبة الحلقات (src/simulator.py).
- التشغيلة ذات الرقم الفردي: Saw Race، كرات ومنشار (src/saw_race.py يصوّر saw-race/index.html).
- للتشغيل اليدوي تختار اللعبة من خانة game.

## الأسرار المطلوبة في GitHub

من Settings → Secrets and variables → Actions:

### YouTube المباشر
- YOUTUBE_CLIENT_ID
- YOUTUBE_CLIENT_SECRET
- YOUTUBE_REFRESH_TOKEN

### Buffer (Instagram + TikTok + X)
- BUFFER_API_KEY

لا تضع أي مفتاح داخل ملفات المشروع أو في المحادثات.

## إعداد Buffer

اربط حسابات Instagram وTikTok وX (Twitter) داخل منظمة Buffer نفسها، وتأكد أنها متصلة وغير مقفلة. Instagram يجب أن يكون Creator أو Business للنشر التلقائي، وليس حساباً شخصياً.

## التشغيل اليدوي

Actions → Ball Escape - Generate and Publish → Run workflow.
- اترك publish مفعّلاً للنشر على YouTube مباشرة وعلى القنوات الثلاث عبر Buffer.
- أزل علامة publish إذا أردت إنشاء الفيديو وحفظه دون نشر.

## الملفات

- src/simulator.py — إنشاء الفيديو.
- src/publish_youtube.py — النشر المباشر إلى YouTube.
- src/publish_all_buffer.py — النشر الفوري إلى Instagram وTikTok وX عبر Buffer.
- .github/workflows/auto_publish.yml — الجدولة 12 مرة يومياً.
- src/notify_telegram.py — إشعارات نتيجة التشغيل.

يُحفظ الفيديو كـ Artifact لمدة 7 أيام.
