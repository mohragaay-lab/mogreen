// The Mo Green website (Arabic). Served by the worker; images live in public/img.
export const SITE = (download) => `<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mo Green · روبوت تداول بالذكاء الاصطناعي</title>
<meta name="description" content="قول فكرتك، والذكاء الاصطناعي يبنيلك روبوت تداول للبورصة المصرية. مجاني.">
<meta property="og:title" content="Mo Green · روبوت تداول بالذكاء الاصطناعي">
<meta property="og:description" content="قول فكرتك، والذكاء الاصطناعي يبنيلك روبوت تداول للبورصة المصرية.">
<meta property="og:image" content="/img/home.jpg">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
body{margin:0}
a{color:#00733A;text-decoration:none}a:hover{color:#005A2D}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:54px;padding:0 28px;border-radius:28px;background:#00C805;color:#0B1215;font-weight:700;font-size:17px}
.btn:hover{background:#00B004;color:#0B1215}
.btn2{display:inline-flex;align-items:center;justify-content:center;min-height:54px;padding:0 26px;border-radius:28px;border:1.5px solid #CBD5D0;color:#0B1215;font-weight:600;font-size:17px;box-sizing:border-box}
.btn2:hover{border-color:#0B1215;color:#0B1215}
summary::marker{color:#00733A}
</style>
</head>
<body>
<div dir="rtl" lang="ar" style="font-family:'IBM Plex Sans Arabic',Tahoma,sans-serif;color:#0B1215;background:#FFFFFF;">
<header style="border-bottom:1px solid #E3E9E6"><div style="max-width:1180px;margin:0 auto;padding:0 32px;min-height:76px;box-sizing:border-box;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap">
<div style="display:flex;align-items:center;gap:10px"><svg width="34" height="34" viewBox="0 0 30 30" aria-hidden="true"><circle cx="15" cy="15" r="15" fill="#00C805"></circle><path d="M8 19 L13 13 L17 16 L22 10" stroke="#0B1215" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"></path></svg><span dir="ltr" style="font-weight:700;font-size:21px">Mo Green</span></div>
<nav aria-label="القائمة" style="display:flex;align-items:center;gap:22px;flex-wrap:wrap;font-size:16px"><a href="#how">إزاي بيشتغل</a><a href="#safety">الأمان</a><a href="#faq">أسئلة شائعة</a><a href="/en" lang="en" dir="ltr" style="color:#3D4A45">English</a><a class="btn" href="${download}" style="min-height:44px;padding:0 20px;font-size:15px">حمّل مجاناً</a></nav></div></header>

<section style="max-width:1180px;margin:0 auto;padding:80px 32px;box-sizing:border-box;padding-top:64px;display:flex;flex-wrap:wrap;gap:48px;align-items:center">
<div style="flex:1 1 420px;display:flex;flex-direction:column;gap:22px">
<span style="align-self:flex-start;background:#E2F9E3;color:#00582C;font-weight:600;font-size:15px;padding:7px 14px;border-radius:16px">بالذكاء الاصطناعي · للبورصة المصرية</span>
<h1 style="margin:0;font-size:clamp(38px,4.6vw,60px);line-height:1.2;font-weight:700">قول فكرتك، والذكاء الاصطناعي يبنيلك روبوت تداول</h1>
<p style="margin:0;font-size:19px;line-height:1.8;color:#3D4A45">اكتب طريقتك في التداول بكلامك العادي. الذكاء الاصطناعي في Mo Green يحوّلها لقواعد دقيقة ويجرّبها على أسعار البورصة اللي فاتت، وروبوتك ينفّذها لك أوتوماتيك من حسابك عند شركة السمسرة.</p>
<div style="display:flex;gap:12px;flex-wrap:wrap"><a class="btn" href="${download}">ابني روبوتك مجاناً</a><a class="btn2" href="#try">جرّب بفلوس وهمية</a></div>
<p style="margin:0;font-size:14px;color:#5B6963">ويندوز 10 أو 11 · التجهيز حوالي 10 دقايق</p></div>
<div style="flex:1 1 520px;min-width:0;background:#0B1215;border-radius:28px;padding:28px;box-sizing:border-box;display:flex;flex-direction:column;gap:16px;box-shadow:0 30px 70px rgba(11,18,21,0.18)">
<div style="display:flex;justify-content:space-between;align-items:center"><span style="display:flex;align-items:center;gap:8px;color:#fff;font-weight:600;font-size:15px"><span style="width:10px;height:10px;border-radius:5px;background:#00C805"></span>منشئ الأنظمة بالذكاء الاصطناعي</span><span style="font-size:12px;color:#A9B7B1;border:1px solid #2C3A35;border-radius:10px;padding:3px 9px">مثال</span></div>
<div style="align-self:flex-start;max-width:85%;background:#00C805;color:#0B1215;border-radius:18px 18px 4px 18px;padding:14px 18px;font-size:16px;line-height:1.75;font-weight:500">عايز أشتري الأسهم القوية لما تكسر أعلى سعر في 20 يوم بحجم تداول عالي، وأبيع لو نزلت 8%.</div>
<div style="align-self:flex-end;max-width:90%;background:#16211D;color:#E6EEEA;border-radius:18px 18px 18px 4px;padding:16px 18px;font-size:15px;line-height:1.75;display:flex;flex-direction:column;gap:10px">
<span>تمام، ده نظامك بالظبط:</span>
<div style="display:flex;flex-direction:column;gap:8px">
<div style="display:grid;grid-template-columns:86px 1fr;gap:10px"><b style="color:#7CF27F">بيشتري لما</b><span>السعر يقفل على أعلى سعر في 20 يوم، وحجم التداول مرة ونص المعتاد</span></div>
<div style="display:grid;grid-template-columns:86px 1fr;gap:10px"><b style="color:#7CF27F">بيبيع لما</b><span>السعر ينزل 8% تحت سعر الشراء</span></div>
<div style="display:grid;grid-template-columns:86px 1fr;gap:10px"><b style="color:#7CF27F">بكام</b><span>لحد 5 أسهم، 20% من مبلغك لكل سهم</span></div>
</div>
<span style="color:#A9B7B1">تحب تجرّبه على أسعار البورصة من 2018؟</span></div>
<div style="display:flex;gap:10px;flex-wrap:wrap"><span style="border:1px solid #2C3A35;color:#E6EEEA;border-radius:20px;padding:8px 14px;font-size:14px">جرّبه على اللي فات</span><span style="border:1px solid #2C3A35;color:#E6EEEA;border-radius:20px;padding:8px 14px;font-size:14px">غيّر وقف الخسارة</span><span style="border:1px solid #2C3A35;color:#E6EEEA;border-radius:20px;padding:8px 14px;font-size:14px">ساعدني أختار</span></div>
</div>
</section>

<section style="max-width:1180px;margin:0 auto;padding:80px 32px;box-sizing:border-box;padding-top:0;display:flex;flex-wrap:wrap;gap:16px">
<div style="flex:1 1 260px;display:flex;flex-direction:column;gap:8px;padding:26px;border-radius:20px;background:#F5F8F6"><strong style="font-size:20px">ذكاء اصطناعي بيفهم كلامك</strong><span style="font-size:16px;line-height:1.7;color:#3D4A45">اكتب بالعربي أو بالإنجليزي. مش محتاج تبرمج ولا تحفظ مؤشرات.</span></div>
<div style="flex:1 1 260px;display:flex;flex-direction:column;gap:8px;padding:26px;border-radius:20px;background:#F5F8F6"><strong style="font-size:20px">فلوسك في حسابك</strong><span style="font-size:16px;line-height:1.7;color:#3D4A45">الفلوس بتفضل عند شركة السمسرة بتاعتك، والسحب بيروح لحسابك البنكي بس.</span></div>
<div style="flex:1 1 260px;display:flex;flex-direction:column;gap:8px;padding:26px;border-radius:20px;background:#F5F8F6"><strong style="font-size:20px">قواعدك إنت، وإنت المتحكم</strong><span style="font-size:16px;line-height:1.7;color:#3D4A45">الروبوت بيمشي على قواعدك بالظبط. حدد المبلغ، زوّده، أو وقّفه بزرار واحد.</span></div>
</section>

<section id="how" style="background:#F5F8F6"><div style="max-width:1180px;margin:0 auto;padding:80px 32px;box-sizing:border-box;display:flex;flex-wrap:wrap;gap:48px;align-items:center">
<div style="flex:1 1 400px;display:flex;flex-direction:column;gap:28px">
<h2 style="margin:0;font-size:clamp(30px,3.4vw,42px);line-height:1.25;font-weight:700">بيشتغل إزاي؟</h2>
<ol style="list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:24px">
<li style="display:flex;gap:16px;align-items:flex-start"><span style="flex:none;width:44px;height:44px;border-radius:22px;background:#0B1215;color:#fff;font-weight:700;font-size:18px;display:flex;align-items:center;justify-content:center">1</span><div style="display:flex;flex-direction:column;gap:4px"><strong style="font-size:19px">حمّل واعمل حسابك</strong><span style="font-size:16px;line-height:1.7;color:#3D4A45">نزّل البرنامج على الكمبيوتر وسجّل في دقيقة.</span></div></li>
<li style="display:flex;gap:16px;align-items:flex-start"><span style="flex:none;width:44px;height:44px;border-radius:22px;background:#0B1215;color:#fff;font-weight:700;font-size:18px;display:flex;align-items:center;justify-content:center">2</span><div style="display:flex;flex-direction:column;gap:4px"><strong style="font-size:19px">اربط حساب السمسرة</strong><span style="font-size:16px;line-height:1.7;color:#3D4A45">الصق مفتاح الـ API بتاعك. بيفضل على جهازك وبس.</span></div></li>
<li style="display:flex;gap:16px;align-items:flex-start"><span style="flex:none;width:44px;height:44px;border-radius:22px;background:#0B1215;color:#fff;font-weight:700;font-size:18px;display:flex;align-items:center;justify-content:center">3</span><div style="display:flex;flex-direction:column;gap:4px"><strong style="font-size:19px">اوصف فكرتك للذكاء الاصطناعي</strong><span style="font-size:16px;line-height:1.7;color:#3D4A45">يبنيلك النظام في دقايق. أو اختار نظام جاهز لو عايز تبدأ على طول.</span></div></li>
<li style="display:flex;gap:16px;align-items:flex-start"><span style="flex:none;width:44px;height:44px;border-radius:22px;background:#0B1215;color:#fff;font-weight:700;font-size:18px;display:flex;align-items:center;justify-content:center">4</span><div style="display:flex;flex-direction:column;gap:4px"><strong style="font-size:19px">راجع وابدأ</strong><span style="font-size:16px;line-height:1.7;color:#3D4A45">شوف القواعد ونتيجتها على الأسعار اللي فاتت، حدد المبلغ، واضغط تشغيل.</span></div></li>
</ol></div>
<div style="flex:1 1 480px;min-width:0"><figure style="margin:0;display:flex;flex-direction:column;gap:10px"><div style="border-radius:20px;overflow:hidden;border:1px solid #E3E9E6;box-shadow:0 24px 60px rgba(11,18,21,0.12);background:#fff"><img src="/img/home.jpg" alt="الشاشة الرئيسية في Mo Green" style="display:block;width:100%;height:auto"></div><figcaption style="font-size:13px;color:#5B6963">روبوتك شغّال · بيانات تجريبية للتوضيح</figcaption></figure></div>
</div></section>

<section style="max-width:1180px;margin:0 auto;padding:80px 32px;box-sizing:border-box;display:flex;flex-direction:column;gap:32px">
<div style="display:flex;flex-direction:column;gap:12px;max-width:720px"><h2 style="margin:0;font-size:clamp(30px,3.4vw,42px);line-height:1.25;font-weight:700">الذكاء الاصطناعي بيعمل إيه بالظبط؟</h2><p style="margin:0;font-size:18px;line-height:1.8;color:#3D4A45">بيشتغل معاك زي محلل فاهم البورصة: بيسمع فكرتك، ويكمّل الناقص، ويحوّلها لروبوت جاهز.</p></div>
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(250px,100%),1fr));gap:16px">
<div style="border:1px solid #E3E9E6;border-radius:20px;padding:24px;display:flex;flex-direction:column;gap:10px"><span style="width:40px;height:40px;border-radius:20px;background:#E2F9E3;color:#00582C;font-weight:700;display:flex;align-items:center;justify-content:center">1</span><strong style="font-size:19px">بيفهم فكرتك</strong><span style="font-size:15px;line-height:1.75;color:#3D4A45">اكتب زي ما بتتكلم، بالعربي أو بالإنجليزي، حتى لو الفكرة مش كاملة.</span></div>
<div style="border:1px solid #E3E9E6;border-radius:20px;padding:24px;display:flex;flex-direction:column;gap:10px"><span style="width:40px;height:40px;border-radius:20px;background:#E2F9E3;color:#00582C;font-weight:700;display:flex;align-items:center;justify-content:center">2</span><strong style="font-size:19px">بيسألك عن الناقص</strong><span style="font-size:15px;line-height:1.75;color:#3D4A45">تشتري إمتى؟ تبيع إمتى؟ أقصى خسارة كام؟ مش عارف؟ اختار من اقتراحاته.</span></div>
<div style="border:1px solid #E3E9E6;border-radius:20px;padding:24px;display:flex;flex-direction:column;gap:10px"><span style="width:40px;height:40px;border-radius:20px;background:#E2F9E3;color:#00582C;font-weight:700;display:flex;align-items:center;justify-content:center">3</span><strong style="font-size:19px">بيكتبها قواعد دقيقة</strong><span style="font-size:15px;line-height:1.75;color:#3D4A45">بيحوّل كلامك لمؤشرات وأرقام واضحة، وتقدر تقراها كلمة كلمة قبل أي حاجة.</span></div>
<div style="border:1px solid #E3E9E6;border-radius:20px;padding:24px;display:flex;flex-direction:column;gap:10px"><span style="width:40px;height:40px;border-radius:20px;background:#E2F9E3;color:#00582C;font-weight:700;display:flex;align-items:center;justify-content:center">4</span><strong style="font-size:19px">بيجرّبها على اللي فات</strong><span style="font-size:15px;line-height:1.75;color:#3D4A45">تشوف نتيجة قواعدك على أسعار البورصة من 2018: كسبت كام، وأكبر نزول كان قد إيه.</span></div>
</div>
<p style="margin:0;font-size:15px;line-height:1.8;color:#4F5D57;background:#F5F8F6;border-radius:14px;padding:14px 18px">الذكاء الاصطناعي بيساعدك تبني قواعدك وتختبرها. مش بيتوقع السوق، ومش بيختار لك أسهم من دماغه: الروبوت بينفّذ قواعدك إنت بس.</p>
</section>

<section id="try" style="background:#0B1215;color:#fff"><div style="max-width:1180px;margin:0 auto;padding:80px 32px;box-sizing:border-box;display:flex;flex-direction:column;gap:32px">
<div style="display:flex;flex-direction:column;gap:12px;max-width:700px"><h2 style="margin:0;font-size:clamp(30px,3.4vw,42px);line-height:1.25;font-weight:700">جرّب من غير ما تخاطر</h2><p style="margin:0;font-size:18px;line-height:1.8;color:#C4D0CB">فيه طريقتين تشوف بيهم الروبوت شغّال قبل ما تحط جنيه واحد.</p></div>
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:20px">
<div style="background:#16211D;border-radius:20px;padding:28px;display:flex;flex-direction:column;gap:10px"><strong style="font-size:21px">وضع العرض</strong><span style="font-size:16px;line-height:1.8;color:#C4D0CB">اكتب <b dir="ltr" style="color:#fff">demo</b> في خانة Trading ID وشوف كل حاجة بأسهم وأسعار وهمية. من غير حساب سمسرة خالص.</span></div>
<div style="background:#16211D;border-radius:20px;padding:28px;display:flex;flex-direction:column;gap:10px"><strong style="font-size:21px">وضع التجربة</strong><span style="font-size:16px;line-height:1.8;color:#C4D0CB">أسعار حقيقية من البورصة وفلوس وهمية. شغّله أسبوع أو اتنين، وبعدين حوّل لفلوس حقيقية لما تطمن.</span></div>
</div></div></section>

<section style="max-width:1180px;margin:0 auto;padding:80px 32px;box-sizing:border-box;display:flex;flex-wrap:wrap;gap:48px;align-items:center">
<div style="flex:1 1 480px;min-width:0"><figure style="margin:0;display:flex;flex-direction:column;gap:10px"><div style="border-radius:20px;overflow:hidden;border:1px solid #E3E9E6;box-shadow:0 24px 60px rgba(11,18,21,0.12);background:#fff"><img src="/img/addmoney.jpg" alt="شاشة زيادة الفلوس" style="display:block;width:100%;height:auto"></div><figcaption style="font-size:13px;color:#5B6963">زوّد الفلوس بزرار واحد</figcaption></figure></div>
<div style="flex:1 1 380px;display:flex;flex-direction:column;gap:20px">
<h2 style="margin:0;font-size:clamp(30px,3.4vw,42px);line-height:1.25;font-weight:700">ابدأ صغير، وزوّد لما تطمن</h2>
<ul style="list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:16px">
<li style="display:flex;gap:12px"><svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" style="flex:none;margin-top:3px"><circle cx="11" cy="11" r="11" fill="#E2F9E3"></circle><path d="M6.5 11 L9.5 14 L15.5 8" stroke="#00733A" stroke-width="2.2" fill="none" stroke-linecap="round"></path></svg><div style="display:flex;flex-direction:column;gap:2px"><strong style="font-size:17px">حد إنت اللي بتحطه</strong><span style="font-size:15px;line-height:1.7;color:#3D4A45">الروبوت عمره ما يستخدم أكتر من المبلغ اللي حددته، حتى لو حسابك فيه أكتر.</span></div></li>
<li style="display:flex;gap:12px"><svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" style="flex:none;margin-top:3px"><circle cx="11" cy="11" r="11" fill="#E2F9E3"></circle><path d="M6.5 11 L9.5 14 L15.5 8" stroke="#00733A" stroke-width="2.2" fill="none" stroke-linecap="round"></path></svg><div style="display:flex;flex-direction:column;gap:2px"><strong style="font-size:17px">زوّد بزرار واحد</strong><span style="font-size:15px;line-height:1.7;color:#3D4A45">لما تشوف إنه شغّال، زوّد الحد من الشاشة الرئيسية.</span></div></li>
<li style="display:flex;gap:12px"><svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" style="flex:none;margin-top:3px"><circle cx="11" cy="11" r="11" fill="#E2F9E3"></circle><path d="M6.5 11 L9.5 14 L15.5 8" stroke="#00733A" stroke-width="2.2" fill="none" stroke-linecap="round"></path></svg><div style="display:flex;flex-direction:column;gap:2px"><strong style="font-size:17px">مفيش استعجال</strong><span style="font-size:15px;line-height:1.7;color:#3D4A45">الفلوس الجديدة بتتستخدم أول ما قواعدك تقول اشتري، مش فوراً.</span></div></li>
</ul></div></section>

<section id="safety" style="background:#F5F8F6"><div style="max-width:1180px;margin:0 auto;padding:80px 32px;box-sizing:border-box;display:flex;flex-wrap:wrap;gap:48px;align-items:center">
<div style="flex:1 1 400px;display:flex;flex-direction:column;gap:20px">
<h2 style="margin:0;font-size:clamp(30px,3.4vw,42px);line-height:1.25;font-weight:700">هل هو آمن؟</h2>
<ul style="list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:16px">
<li style="display:flex;gap:12px"><svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" style="flex:none;margin-top:3px"><circle cx="11" cy="11" r="11" fill="#E2F9E3"></circle><path d="M6.5 11 L9.5 14 L15.5 8" stroke="#00733A" stroke-width="2.2" fill="none" stroke-linecap="round"></path></svg><div style="display:flex;flex-direction:column;gap:2px"><strong style="font-size:17px">مفتاحك على جهازك</strong><span style="font-size:15px;line-height:1.7;color:#3D4A45">مفتاح الـ API بيتحفظ في ويندوز على الكمبيوتر بتاعك، ومش بيتبعت لأي حد.</span></div></li>
<li style="display:flex;gap:12px"><svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" style="flex:none;margin-top:3px"><circle cx="11" cy="11" r="11" fill="#E2F9E3"></circle><path d="M6.5 11 L9.5 14 L15.5 8" stroke="#00733A" stroke-width="2.2" fill="none" stroke-linecap="round"></path></svg><div style="display:flex;flex-direction:column;gap:2px"><strong style="font-size:17px">فلوسك ما بتخرجش</strong><span style="font-size:15px;line-height:1.7;color:#3D4A45">Mo Green مش بيمسك فلوس. الفلوس في حسابك عند شركة السمسرة.</span></div></li>
<li style="display:flex;gap:12px"><svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" style="flex:none;margin-top:3px"><circle cx="11" cy="11" r="11" fill="#E2F9E3"></circle><path d="M6.5 11 L9.5 14 L15.5 8" stroke="#00733A" stroke-width="2.2" fill="none" stroke-linecap="round"></path></svg><div style="display:flex;flex-direction:column;gap:2px"><strong style="font-size:17px">البيع قبل الشراء</strong><span style="font-size:15px;line-height:1.7;color:#3D4A45">لو في أي شك، الروبوت بيوقف الشراء ويفضل يحاول يبيع.</span></div></li>
<li style="display:flex;gap:12px"><svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" style="flex:none;margin-top:3px"><circle cx="11" cy="11" r="11" fill="#E2F9E3"></circle><path d="M6.5 11 L9.5 14 L15.5 8" stroke="#00733A" stroke-width="2.2" fill="none" stroke-linecap="round"></path></svg><div style="display:flex;flex-direction:column;gap:2px"><strong style="font-size:17px">بيراجع قبل ما يتحرك</strong><span style="font-size:15px;line-height:1.7;color:#3D4A45">بعد أي أمر أو انقطاع، بيراجع أسهمك وفلوسك الحقيقية الأول، علشان عمره ما يشتري مرتين.</span></div></li>
</ul></div>
<div style="flex:1 1 480px;min-width:0"><figure style="margin:0;display:flex;flex-direction:column;gap:10px"><div style="border-radius:20px;overflow:hidden;border:1px solid #E3E9E6;box-shadow:0 24px 60px rgba(11,18,21,0.12);background:#fff"><img src="/img/alert.jpg" alt="تنبيه عند انقطاع الاتصال" style="display:block;width:100%;height:auto"></div><figcaption style="font-size:13px;color:#5B6963">لو مش قادر يوصل للسمسار، بيوقف الشراء ويقولك فوراً</figcaption></figure></div>
</div></section>

<section id="faq" style="max-width:1180px;margin:0 auto;padding:80px 32px;box-sizing:border-box;max-width:860px">
<h2 style="margin:0;font-size:clamp(30px,3.4vw,42px);line-height:1.25;font-weight:700;margin-bottom:16px">أسئلة شائعة</h2>
<details style="border-bottom:1px solid #E3E9E6;padding:18px 0"><summary style="font-size:18px;font-weight:700;cursor:pointer;list-style-position:inside">الذكاء الاصطناعي هيكسّبني فلوس؟</summary><p style="margin:10px 0 0;font-size:16px;line-height:1.8;color:#3D4A45">محدش يقدر يوعدك بكده. الذكاء الاصطناعي بيحوّل فكرتك لقواعد ويجرّبها على الأسعار اللي فاتت علشان تشوف قبل ما تخاطر. القرار والقواعد بتوعك إنت.</p></details>
<details style="border-bottom:1px solid #E3E9E6;padding:18px 0"><summary style="font-size:18px;font-weight:700;cursor:pointer;list-style-position:inside">هل Mo Green بيدّيني نصيحة استثمارية؟</summary><p style="margin:10px 0 0;font-size:16px;line-height:1.8;color:#3D4A45">لا. بينفّذ القواعد اللي إنت بتختارها أو بتكتبها. مش بيختار لك أسهم ومش بيوعدك بأي ربح.</p></details>
<details style="border-bottom:1px solid #E3E9E6;padding:18px 0"><summary style="font-size:18px;font-weight:700;cursor:pointer;list-style-position:inside">ممكن أخسر فلوس؟</summary><p style="margin:10px 0 0;font-size:16px;line-height:1.8;color:#3D4A45">أيوه. تداول الأسهم فيه مخاطرة، ونتايج الأسعار اللي فاتت مش ضمان للنتايج الجاية. علشان كده ابدأ بوضع التجربة وبمبلغ صغير.</p></details>
<details style="border-bottom:1px solid #E3E9E6;padding:18px 0"><summary style="font-size:18px;font-weight:700;cursor:pointer;list-style-position:inside">بيكلّف كام؟</summary><p style="margin:10px 0 0;font-size:16px;line-height:1.8;color:#3D4A45">Mo Green مجاني. بتدفع بس عمولة شركة السمسرة العادية وضريبة الدمغة على كل عملية.</p></details>
<details style="border-bottom:1px solid #E3E9E6;padding:18px 0"><summary style="font-size:18px;font-weight:700;cursor:pointer;list-style-position:inside">محتاج إيه علشان أستخدمه؟</summary><p style="margin:10px 0 0;font-size:16px;line-height:1.8;color:#3D4A45">كمبيوتر ويندوز 10 أو 11، وحساب سمسرة فيه تداول بالـ API، والكمبيوتر يكون شغّال وقت البورصة من 10 الصبح لـ 2:30، من الأحد للخميس.</p></details>
<details style="border-bottom:1px solid #E3E9E6;padding:18px 0"><summary style="font-size:18px;font-weight:700;cursor:pointer;list-style-position:inside">لو الكمبيوتر اتقفل وقت البورصة؟</summary><p style="margin:10px 0 0;font-size:16px;line-height:1.8;color:#3D4A45">الروبوت مش هيقدر يتداول وهو مقفول. أول ما يرجع، بيراجع أسهمك ويكمّل، وبيبيع أي سهم كان المفروض يتباع.</p></details>
<details style="border-bottom:1px solid #E3E9E6;padding:18px 0"><summary style="font-size:18px;font-weight:700;cursor:pointer;list-style-position:inside">ليه لازم أجدد المفتاح كل أسبوع؟</summary><p style="margin:10px 0 0;font-size:16px;line-height:1.8;color:#3D4A45">مفاتيح الـ API صالحة 7 أيام للأمان. Mo Green بيفكّرك قبلها بيومين، والتجديد بياخد دقيقة.</p></details>
<details style="border-bottom:1px solid #E3E9E6;padding:18px 0"><summary style="font-size:18px;font-weight:700;cursor:pointer;list-style-position:inside">أقدر أوقفه في أي وقت؟</summary><p style="margin:10px 0 0;font-size:16px;line-height:1.8;color:#3D4A45">أيوه، بزرار واحد. وتختار: تسيب الأسهم في حسابك، أو الروبوت يبيع كل حاجة ويقف.</p></details>
<details style="border-bottom:1px solid #E3E9E6;padding:18px 0"><summary style="font-size:18px;font-weight:700;cursor:pointer;list-style-position:inside">أقدر أشارك نظامي مع صاحبي؟</summary><p style="margin:10px 0 0;font-size:16px;line-height:1.8;color:#3D4A45">أيوه. احفظه كملف أو انسخ الكود بتاعه، وصاحبك يحمّله في Mo Green.</p></details>
</section>

<section style="background:#0B1215;color:#fff"><div style="max-width:1180px;margin:0 auto;padding:80px 32px;box-sizing:border-box;display:flex;flex-direction:column;align-items:center;text-align:center;gap:20px">
<h2 style="margin:0;font-size:clamp(30px,3.4vw,42px);line-height:1.25;font-weight:700">ابني روبوتك بالذكاء الاصطناعي النهارده</h2>
<p style="margin:0;font-size:18px;line-height:1.8;color:#C4D0CB;max-width:620px">قول فكرتك، شوف نتيجتها على اللي فات، وجرّب الروبوت بفلوس وهمية قبل ما تشغّله بفلوس حقيقية.</p>
<a class="btn" href="${download}" style="min-height:58px;padding:0 34px;font-size:18px">حمّل لويندوز</a>
<p style="margin:0;font-size:14px;color:#A9B7B1">لو ويندوز قال "Windows protected your PC": دوس More info وبعدين Run anyway.</p>
</div></section>

<footer style="max-width:1180px;margin:0 auto;padding:32px;box-sizing:border-box;display:flex;flex-direction:column;gap:12px">
<p style="margin:0;font-size:14px;line-height:1.8;color:#4F5D57">تداول الأسهم فيه مخاطرة، وممكن تخسر فلوس. نتايج الأسعار اللي فاتت مش ضمان للنتايج الجاية. Mo Green أداة بتنفّذ القواعد اللي إنت بتختارها، ومش نصيحة استثمارية.</p>
<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;font-size:14px;color:#4F5D57"><span dir="ltr">© 2026 Mo Green</span><span>صُنع في مصر</span></div>
</footer>
</div>
</body>
</html>`;
