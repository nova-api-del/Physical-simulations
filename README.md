# Ball Escape Auto Shorts

يصنع فيديو Short عمودي (1080×1920) لكرة تكسر حلقات حلزونية، بصوت مولّد، وينشره على يوتيوب وانستقرام.

- كل تشغيل مختلف: كرة واحدة أو سباق كرتين، عدد الحلقات، الوقت، ألوان مولدة عشوائياً، وشكل الحلزون.
- النشر التلقائي: 1:30 ظهراً و8:30 مساءً بتوقيت العراق (GitHub ممكن يتأخر بالمواعيد).
- بدون مفاتيح: يصنع الفيديو فقط ويحفظه 7 أيام ضمن التشغيل.

## الإعداد من الموبايل (مرة واحدة)

1. بموقع console.cloud.google.com اختر مشروعك وفعّل **YouTube Data API v3**.
2. بصفحة OAuth consent خلّي حالة التطبيق **In production** (بوضع Testing ينتهي التوكن بعد 7 أيام).
3. من Credentials أنشئ **OAuth client ID** نوعه **Web application**، وأضف Redirect URI:
   `https://developers.google.com/oauthplayground`
4. افتح developers.google.com/oauthplayground ثم ⚙️ وفعّل **Use your own OAuth credentials** وضع الـID والـSecret.
5. بخانة النطاق اكتب `https://www.googleapis.com/auth/youtube.upload` ثم **Authorize APIs**،
   واختر **قناة الألعاب** (وليس قناة أخرى).
6. اضغط **Exchange authorization code for tokens** وانسخ **Refresh token**.
7. بالمستودع: Settings → Secrets and variables → Actions، وأضف:
   `YOUTUBE_CLIENT_ID` و `YOUTUBE_CLIENT_SECRET` و `YOUTUBE_REFRESH_TOKEN`

**لا تضع المفاتيح داخل أي ملف ولا ترسلها بمحادثة.**

## إعداد انستقرام (مرة واحدة)

1. حوّل الحساب إلى **احترافي** (Creator أو Business) واربطه بصفحة فيسبوك.
2. في developers.facebook.com أنشئ تطبيقاً وأضف **Facebook Login for Business**.
3. استخرج **Page access token** طويل الأمد بصلاحيات:
   `instagram_basic` و `instagram_content_publish` و `pages_read_engagement`
4. استخرج رقم حساب انستقرام (Instagram User ID) المرتبط بالصفحة.
5. أضف السرّين: `INSTAGRAM_USER_ID` و `INSTAGRAM_ACCESS_TOKEN`

## تيك توك
غير مدعوم. النشر المباشر عبر واجهة تيك توك للتطبيقات غير المدققة يكون خاصاً فقط،
وإرشاداتهم لا تقبل أداة مخصصة لحساباتك الشخصية. نزّل الفيديو من Artifacts وارفعه يدوياً.

## التجربة
Actions ← Ball Escape - Generate and Publish ← Run workflow، واختر `private` لأول مرة.

> إذا كان مشروع Google جديداً وغير مدقَّق، قد يقفل يوتيوب الفيديوهات المرفوعة عبر الـAPI على «خاص»
> حتى لو اخترت عام. وقتها يلزم تقديم طلب تدقيق API إلى يوتيوب.

## الملفات
- `src/simulator.py` — المحاكاة والصوت والعنوان
- `src/background.py` — خلفيات المثلثات الملونة (تتغير بكل مقطع)
- `src/publish_youtube.py` — الرفع على يوتيوب
- `src/publish_instagram.py` — النشر على انستقرام
- `src/publish_metricool.py` — قديم، لم يعد مستخدماً بسير العمل

## إشعارات تلگرام (اختياري)

يوصلك إشعار بعد كل تشغيلة: انتشر مع الرابط، أو فشل مع اسم الخطوة والسبب وطريقة الإصلاح ونص الخطأ.
لتجربة إشعار الخطأ: Run workflow وفعّل `test_error` (يفشل بالعمد وما ينشر شي).

1. بتلگرام افتح `@BotFather` وأرسل `/newbot` وانسخ التوكن.
2. افتح البوت الجديد واضغط **Start** وأرسله أي رسالة.
3. افتح بالمتصفح `https://api.telegram.org/bot<TOKEN>/getUpdates` (بدل `<TOKEN>` بالتوكن) وانسخ الرقم الموجود بعد `"chat":{"id":`.
4. بـ GitHub: Settings ← Secrets and variables ← Actions ضيف `TELEGRAM_BOT_TOKEN` و `TELEGRAM_CHAT_ID`.
5. للتجربة: Actions ← Run workflow وشيل علامة publish، فيوصلك إشعار "مقطع بدون نشر".

ملف الكود: `src/notify_telegram.py`.

