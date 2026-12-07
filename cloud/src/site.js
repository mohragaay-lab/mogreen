// The Mo Green website: one page with the download button. Served by the same worker.
export const SITE = (download, exe) => `<!doctype html><html lang="en" dir="ltr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Mo Green · Your own trading robot for the EGX</title>
<style>
body{margin:0;font-family:"Segoe UI",Inter,system-ui,sans-serif;color:#0B1215}a{color:#00733A}
.w{max-width:1120px;margin:0 auto;padding:0 24px}
header{height:76px;display:flex;align-items:center;justify-content:space-between}
.logo{display:flex;gap:10px;align-items:center;font-weight:800;font-size:20px}
.btn{display:inline-flex;align-items:center;gap:8px;min-height:56px;padding:0 28px;border-radius:28px;background:#00C805;color:#0B1215;font-weight:700;font-size:17px;text-decoration:none}
.btn2{display:inline-flex;align-items:center;min-height:56px;padding:0 24px;border-radius:28px;border:1.5px solid #CBD5D0;color:#0B1215;font-weight:600;text-decoration:none}
.lang{height:36px;padding:0 14px;border-radius:18px;border:1px solid #CBD5D0;background:#fff;font:inherit;cursor:pointer}
h1{font-size:clamp(38px,5vw,58px);line-height:1.05;margin:0;letter-spacing:-.02em}h2{font-size:34px;margin:0 0 18px}
.hero{display:flex;flex-wrap:wrap;gap:44px;align-items:center;padding:56px 0}
.hero>div{flex:1 1 440px;display:flex;flex-direction:column;gap:20px}.hero p{font-size:18px;line-height:1.5;color:#3D4A45;margin:0}
.tag{align-self:flex-start;background:#E2F9E3;color:#00582C;font-weight:600;font-size:14px;padding:6px 12px;border-radius:14px}
.box{flex:1 1 360px!important;background:#0B1215;border-radius:24px;padding:28px;color:#fff}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,100%),1fr));gap:16px;list-style:none;padding:0;margin:0}
.card{border:1px solid #E3E9E6;border-radius:18px;padding:22px;display:flex;flex-direction:column;gap:10px}
.n{width:36px;height:36px;border-radius:18px;background:#0B1215;color:#fff;font-weight:700;display:flex;align-items:center;justify-content:center}
section{padding:36px 0}ul.c{list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:12px;font-size:16px;line-height:1.5}
ul.c li::before{content:"✓";color:#00733A;font-weight:800;margin-inline-end:10px}
.small{font-size:13px;color:#4F5D57;line-height:1.5}
[data-ar]{display:none}html[lang=ar] [data-en]{display:none}html[lang=ar] [data-ar]{display:revert}
</style></head><body><div class="w">
<header><div class="logo"><svg width="30" height="30" viewBox="0 0 30 30"><circle cx="15" cy="15" r="15" fill="#00C805"/><path d="M8 19 L13 13 L17 16 L22 10" stroke="#0B1215" stroke-width="2.6" fill="none" stroke-linecap="round"/></svg>Mo Green</div>
<button class="lang" onclick="var h=document.documentElement;var ar=h.lang!=='ar';h.lang=ar?'ar':'en';h.dir=ar?'rtl':'ltr';this.textContent=ar?'English':'العربية'">العربية</button></header>
<div class="hero"><div>
<span class="tag"><span data-en>Free · For the Egyptian Exchange</span><span data-ar>مجاني · للبورصة المصرية</span></span>
<h1><span data-en>Your own trading robot.<br>Your rules. Your account.</span><span data-ar>روبوت تداول خاص بيك.<br>بقواعدك. في حسابك.</span></h1>
<p><span data-en>Pick a ready system or describe your own in plain words. Mo Green tests it on past prices, then buys and sells for you through your own broker account.</span><span data-ar>اختار نظام جاهز أو اوصف نظامك بكلامك. Mo Green بيجرّبه على الأسعار اللي فاتت، وبعدين بيشتري ويبيع لك من حساب السمسرة بتاعك.</span></p>
<div style="display:flex;gap:12px;flex-wrap:wrap"><a class="btn" href="${download}">⬇ <span data-en>Download for Windows</span><span data-ar>حمّل لويندوز</span></a><a class="btn2" href="#how"><span data-en>See how it works</span><span data-ar>شوف بيشتغل إزاي</span></a></div>
<p class="small">${exe ? `<span data-en>Windows 10 or 11 · Download, double-click, and you're in. About 10 minutes to set up.</span><span data-ar>ويندوز 10 أو 11 · حمّل، دوس مرتين، وابدأ. حوالي 10 دقايق للتجهيز.</span>` : `<span data-en>Windows 10 or 11 · About 10 minutes to set up. You'll also install Python (free): the download has a 3-step guide.</span><span data-ar>ويندوز 10 أو 11 · حوالي 10 دقايق للتجهيز. هتنزّل Python كمان (مجاني): التحميل فيه شرح في 3 خطوات.</span>`}</p></div>
<div class="box"><b data-en>You stay in control</b><b data-ar>إنت المتحكم</b><ul class="c" style="margin-top:14px;color:#E6EEEA">
<li><span data-en>You set the most money it may use</span><span data-ar>إنت بتحدد أقصى مبلغ يستخدمه</span></li>
<li><span data-en>Start small, add more once you see it working</span><span data-ar>ابدأ صغير وزوّد لما تشوفه شغّال</span></li>
<li><span data-en>Stop it anytime with one button</span><span data-ar>وقّفه في أي وقت بزرار واحد</span></li></ul></div></div>
<section id="how"><h2><span data-en>How it works</span><span data-ar>بيشتغل إزاي</span></h2><ol class="grid">
<li class="card"><span class="n">1</span><b><span data-en>Download Mo Green</span><span data-ar>حمّل Mo Green</span></b><span><span data-en>Install it on your Windows computer and create your account.</span><span data-ar>نزّله على الكمبيوتر واعمل حسابك.</span></span></li>
<li class="card"><span class="n">2</span><b><span data-en>Connect your broker</span><span data-ar>اربط شركة السمسرة</span></b><span><span data-en>Paste your broker API key. It stays on your computer.</span><span data-ar>الصق مفتاح الـ API. بيفضل على جهازك.</span></span></li>
<li class="card"><span class="n">3</span><b><span data-en>Choose your system</span><span data-ar>اختار نظامك</span></b><span><span data-en>Use a ready system or build your own with AI, then test it.</span><span data-ar>استخدم نظام جاهز أو اعمل نظامك بالذكاء الاصطناعي، وجرّبه.</span></span></li>
<li class="card"><span class="n">4</span><b><span data-en>Press Start</span><span data-ar>اضغط ابدأ</span></b><span><span data-en>The robot follows your rules every market day.</span><span data-ar>الروبوت بيمشي على قواعدك كل يوم بورصة.</span></span></li></ol></section>
<section style="display:flex;flex-wrap:wrap;gap:40px"><div style="flex:1 1 340px"><h2><span data-en>Is it safe?</span><span data-ar>هل هو آمن؟</span></h2><p style="font-size:16px;line-height:1.5;color:#3D4A45"><span data-en>Mo Green is a tool you control. It doesn't hold your money and it doesn't decide for you. It only follows the rules you chose.</span><span data-ar>Mo Green أداة إنت بتتحكم فيها. مش بيمسك فلوسك ومش بيقرر بدالك. بيمشي على القواعد اللي إنت اخترتها بس.</span></p></div>
<ul class="c" style="flex:1 1 400px"><li><span data-en>Your money stays in your own broker account.</span><span data-ar>فلوسك بتفضل في حساب السمسرة بتاعك.</span></li><li><span data-en>Your API key stays on your computer.</span><span data-ar>مفتاح الـ API بيفضل على جهازك.</span></li><li><span data-en>Needs: a Windows PC that's on during market hours (10:00–14:30, Sunday–Thursday) and a broker account with API trading.</span><span data-ar>محتاج: كمبيوتر ويندوز شغّال وقت البورصة (10:00–14:30، من الأحد للخميس) وحساب سمسرة فيه تداول بالـ API.</span></li></ul></section>
<section style="border-top:1px solid #E3E9E6"><p style="font-size:15px;line-height:1.6;background:#F5F8F6;border-radius:14px;padding:14px">${exe ? "" : `<b data-en>How to install:</b><b data-ar>إزاي تنزّله:</b> <span data-en>1) Install Python from python.org and tick "Add python.exe to PATH". 2) Unzip the download. 3) Double-click "Install Mo Green".</span><span data-ar>1) نزّل Python من python.org وعلّم على "Add python.exe to PATH". 2) فك الضغط عن الملف. 3) دوس مرتين على "Install Mo Green".</span><br>`}<b data-en>If Windows shows a warning:</b><b data-ar>لو ويندوز ظهّر تحذير:</b> <span data-en>Mo Green is new, so Windows may say "Windows protected your PC". Click <b>More info</b>, then <b>Run anyway</b>.</span><span data-ar>Mo Green جديد، فويندوز ممكن يقول "Windows protected your PC". اضغط <b>More info</b> وبعدين <b>Run anyway</b>.</span></p>
<p class="small"><span data-en>Trading stocks involves risk, and you can lose money. Results from past prices don't promise future results. Mo Green is a tool that follows your rules. It isn't investment advice.</span><span data-ar>تداول الأسهم فيه مخاطرة، وممكن تخسر فلوس. نتايج الأسعار اللي فاتت مش ضمان للنتايج الجاية. Mo Green أداة بتمشي على قواعدك، ومش نصيحة استثمارية.</span></p></section>
</div></body></html>`;
