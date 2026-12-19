"""Build the Arabic lab guide and English report from the archived course evidence."""
from html import escape
import json
from pathlib import Path

COURSE = Path(__file__).resolve().parents[1] / "course"
DATA = json.loads((COURSE / "observations.json").read_bytes())
CHECK = DATA["checks"]
E = CHECK["results"]
RUN = CHECK["runId"]
BROWSER = DATA["browser"]["runId"]
C = DATA["comparison"]
CSS = """@font-face{font-family:Noto;src:url(../saqi/ui/saqi-ar.woff)}
@font-face{font-family:Noto;src:url(../saqi/ui/saqi-ar-bold.woff);font-weight:700}
:root{--ink:#152828;--navy:#123737;--muted:#475c60;--line:#ceddda;--paper:#fff}
*{box-sizing:border-box} html{background:#eaf2ee} body{max-width:900px;margin:2rem auto;padding:0 1rem;color:var(--ink);font:16px/1.52 Arial,sans-serif}
[lang=ar] body{font-family:Noto,Arial,sans-serif;line-height:1.68} .sheet{background:var(--paper);padding:32px 42px;margin:0 0 1rem;border:1px solid var(--line)}
h1{font-size:2rem;line-height:1.2;color:var(--navy);margin:0 0 .55rem} h2{font-size:1.38rem;color:var(--navy);margin:.8rem 0 .25rem}
h3{font-size:1.08rem;color:var(--navy);margin:.75rem 0 .2rem} p{margin:0 0 .55rem} a{color:#136861;overflow-wrap:anywhere}
pre{direction:ltr;text-align:left;white-space:pre-wrap;background:#eff6f2;padding:.6rem;border:1px solid var(--line);font:13px/1.4 Consolas,monospace}
bdi,code,td.num{font-variant-numeric:tabular-nums} code{direction:ltr;unicode-bidi:isolate} .muted,figcaption{color:var(--muted);font-size:.88rem}
figure{margin:.65rem 0} img{width:100%;max-height:460px;object-fit:contain;display:block;background:#f5f8f6}
.two{display:grid;grid-template-columns:1fr 1fr;gap:.8rem}.two img{max-height:245px} figcaption{padding:.24rem 0}
table{border-collapse:collapse;width:100%;margin:.45rem 0 .75rem;font-size:.9rem} th,td{text-align:start;padding:.3rem .4rem;border-bottom:1px solid var(--line);vertical-align:top} th{background:#e5f1ec;color:#153b39} td.num{text-align:right}
dl{margin:.55rem 0;display:grid;grid-template-columns:max-content 1fr;gap:.3rem .75rem} dt{font-weight:bold;color:#144b44} dd{margin:0}
.note{padding:.6rem .7rem;background:#edf5f2;border:1px solid #d6e4e0} .data{overflow-wrap:anywhere}
ul,ol{margin:.3rem 0 .7rem;padding-inline-start:1.25rem}
@media(max-width:620px){.sheet{padding:18px}.two{grid-template-columns:1fr} dl{grid-template-columns:1fr}}
@page{size:A4;margin:13mm 14mm}
@media print{html{background:white}body{margin:0;padding:0;font-size:10.4pt;max-width:none}.sheet{padding:0;margin:0;border:0;break-after:page}
.sheet:last-child{break-after:auto} h1{font-size:21pt} h2{font-size:15pt} h3{font-size:12pt} figure,table,dl{break-inside:avoid} .two img{max-height:175px}
img{max-height:275px} a{text-decoration:none} pre{font-size:9pt} th,td{padding:.23rem .33rem} *{print-color-adjust:exact;-webkit-print-color-adjust:exact}}"""


def image(file, caption):
    return f'<figure><img src="{escape(file)}" alt="{escape(caption)}"><figcaption>{escape(caption)}</figcaption></figure>'


def ev(file):
    return f"evidence/{RUN}/{file}"


def tbl(headers, rows):
    return ("<table><thead><tr>" + "".join(f"<th>{escape(h)}</th>" for h in headers) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f'<td class="{"num" if i else ""}">{escape(str(v))}</td>'
                                       for i,v in enumerate(row)) + "</tr>" for row in rows) + "</tbody></table>")


def page(title, body):
    return f'<section class="sheet"><h1>{title}</h1>{body}</section>'


def save(filename,title,lang,pages):
    direction = "rtl" if lang=="ar" else "ltr"
    markup = f'<!doctype html><html lang="{lang}" dir="{direction}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title><style>{CSS}</style><body><main>{"".join(pages)}</main></body></html>'
    (COURSE/filename).write_text(markup,encoding="utf-8")


def amount(r):
    return sum(p["deliveredL"] for p in r["plots"].values())


H = E["hysteresis"]
A = E["allocation"]
B = E["cleaning"]["approvedB"]
ENERGY = E["energy"]
FLOW_C = A["transferredC"]["deliveredLps"]
B_POS = B["depth"]
TRAVEL, LOWER = E["estop"]
DECEL = TRAVEL["settledHold"][0]-TRAVEL["positionAtStop"][0]


def task(step, why, expect, record):
    return f"""<dl><dt>الخطوة</dt><dd>{step}</dd><dt>ليش؟</dt><dd>{why}</dd>
      <dt>النتيجة المتوقعة</dt><dd>{expect}</dd><dt>شنو تسجّل؟</dt><dd>{record}</dd></dl>"""


def arabic():
    p = []
    p.append(page("مختبر ساقي — تشغيل محطة الري",f"""
<p>دليل عملي باللهجة العراقية. التجربة تستخدم <bdi>Webots R2025a</bdi> ومتحكم <bdi>Python 3</bdi>. كل المواضع والصور اللي تحمل اسم Webots جاية من مفاصل وكاميرا المحاكاة.</p>
<h2>المهمة ١ · افتح المشروع وحدّد مصدر القراءات</h2>
{task('فك الحزمة بمجلد بيه مسافات إذا تريد. شغّل <code>Start-Webots.cmd</code>. من اللوحة اختَر <b>تولّي التحكم</b> وبعدها افتح تبويب الكاميرا. افتح <code>Start-Independent.cmd</code> إذا تريد تجرّب نموذج المحاكي المستقل.',
'حتى تميّز صورة كاميرا العربة من رسم المتصفح، وتشوف منين تجي قراءة الفتح.',
'تظهر حالة الاتصال ووقت الإطار. نافذة Webots تبدي مصغّرة، والمشهد الرئيسي ينفتح بتمرير <code>--window</code> إلى المشغّل.',
'رقم التشغيل من <code>run.json</code>، إصدار المحرك، خطوة الزمن، ومصدر الصورة.')}
{image(ev("overview.png"),"نظرة عامة من كاميرا Webots الثابتة — مشروع ساقي الحالي")}
<p class="muted data">رقم تشغيل اختبارات Webots <bdi>{RUN}</bdi></p>"""))
    p.append(page("المهمة ٢ · الهسترة وتوزيع المي",f"""
{task('للإعادة المضبوطة شغّل <code>Start-Webots.cmd --lab checks</code>. للتجربة اليدوية حمّل A على رطوبة 25% وخلي B وC وD على 78%. جرّب A عند 48% بعد 25%، وبعدين جرّب 48% بعد 78%. غيّر حدّي A إلى 50% و70% وهو شغّال.',
'القيمة داخل مجال الهسترة تحتفظ بحالة الري السابقة. تعديل المجال نفسه لازم ينعكس على القرار.',
'بجولة القياس A بقى طالب مي وهو صاعد إلى 48%. لما نزل إلى 48% من الجهة الرطبة ظل مغلق. الحدود المقلوبة أو الحصص اللي مجموعها مو 100% تنرفض كلها.',
'وقت القياس، الرطوبة، حالة الطلب، موضع البوابة بالمتر والتدفق.')}
{image("figures/hysteresis.png","قراءات المحرك A خلال خمس نقاط تحقق مضبوطة. التظليل هو المجال الأول.")}
{task('خلّي الأوزان A/B/C/D تساوي 35/30/20/15. جرّب بس A وC جافين، وبعدين رطّب A. اختبر وزن C صفر وحد فتح 20%. بالوضع اليدوي جرّب فتح C عند 14%.',
'التوزيع يعيد تطبيع أوزان البساتين المؤهلة. الحد الفردي يحدد شكد C يگدر يستلم بعد ما تنغلق A.',
f'من التدفق المطلوب، A أخذ 63.64% وC أخذ 36.36%. بعد إغلاق A تدفق C المقاس من الفتحة وصل {FLOW_C:.2f} L/s. لما الكل رطب كان التسليم صفراً.',
'سجل المطلوب والتدفق، وحد الفتح والفتح المقاس. افصل وزن التوزيع عن نسبة فتح البوابة.')}"""))
    p.append(page("المهمة ٣ · خزين القناة والطاقة",f"""
{task('نزّل الوارد بالتدريج 6 ثم 3 ثم 1 ثم 0 L/s. بعد تعديل الخزين إلى 118 L خلّي النقص يكمل بالري. جرّب استعادة الخزين إلى 219 L ثم 220 L، وارفعه للسعة الكاملة مع وارد مستمر.',
'نريد نفصل هبوط الرأس المائي عن انسداد مصفاة، ونسجل تعديل الخزين كإضافة أو طرح صريح.',
f'دخل النظام القطع عند عينة {E["water"]["cutoff"]["storageL"]:.2f} L. بقي مقطوع عند 219 L ورجع عند الوصول إلى 220 L عند بداية الخطوة. الفيض المقاس بالنموذج في المقطع المخصص صار {E["water"]["overflow"]["returnedL"]:.2f} L.',
'الخزين الابتدائي + الوارد + التعديلات − الخزين الحالي − الري − الفيض. قارن الخطأ مع 0.000001 L.')}
{image("evidence/browser/05-low-water.png","لقطة لوحة تشغيل متصلة فعلياً بـ Webots أثناء قطع مصدر المي")}
{task('خلّي الشمس صفر وابدأ قرب 8 Wh، بعدين رجّع الشمس 100% واضبط الشحن قرب 13 Wh. خلّي البطارية تقرب من السعة وراقب قص الفائض.',
'حد القطع وحد الرجوع منفصلين. أي شحن حقنته يدخل بسجل التعديلات.',
f'صفر W للطاقة الشمسية بمرحلة الليل. رجع التشغيل عند {ENERGY["solarRestart"]["batteryWh"]:.4f} Wh. البطارية ثبتت على 80 Wh وتجمّع قصّ مقداره {ENERGY["full"]["curtailedWh"]:.4f} Wh.',
'الشحن، إنتاج الشمس، الحمل المخدوم، الفائض، التعديلات وباقي الميزان بوحدة Wh.')}"""))
    p.append(page("المهمة ٤ · مصفاة B وحماية العربة",f"""
{task('خلّي التنظيف بالموافقة وحقن وسخ B. انتظر ظهور الطلب واعترف بالإنذار من سجل الاختبار، وبعدين اضغط إرسال مرة وحدة. كرّر تلقائياً لفرعين B وD.',
'الاعتراف يسجل استلام الإنذار. الإرسال يجي بعد التأكد أن الطلب معزول. النزول يحتاج اصطفاف X وبوابة مقفولة وحاليّاً التدفق ≤0.045 L/s.',
f'الانتظار المبرمج {B["scriptedApprovalS"]:.3f} s. عند B كانت X = {B_POS["xM"]:.3f} m وعمق بدء الكشط {B_POS["zDownM"]:.4f} m والتدفق صفر. ثبت التسلسل التلقائي B ثم D.',
'وقت الإنذار والموافقة والنزول، X وZ والفتحة، وقت التقاط الوسخ وتفريغه، والحجب وفرق الرأس بعد الفحص.')}
<div class="two">{image("evidence/browser/04-approval.png","شاشة موافقة حقيقية من جلسة اللوحة مع Webots")}
{image(ev("B-rake-webots.png"),"صورة خام من كاميرا العربة عند نزول المشط في B")}</div>
{task('سوّي عائق عالق، عطّل حساس C، وشغّل تجربة توقف محرك A المبرمجة. استعمل إعادة المحاولة بعد إزالة سبب العطل. جرّب الطوارئ أثناء النقل وأثناء النزول.',
'حتى تفرّق بين فشل قراءة التربة، فقد حركة المشغّل، وانسداد يبقى بعد المحاولة.',
f'العطل الظاهر في محرك A انكشف بعد {E["actuator"]["stallDetectionS"]:.3f} s. مسافة تباطؤ العربة في القطع أثناء النقل {DECEL:.3f} m. بقيت ثابتة بعدها لحد الاستئناف الصريح، والمهمة المقطوعة احتاجت إذن جديد.',
'الحالة قبل وبعد التوقف، حدود الحركة، وقت اكتشاف توقف المحرك ومعرّف الإنذار.')}"""))
    p.append(page("المهمة ٥ · قارن التشغيل وسلّم القياسات",f"""
{task('شغّل حالات <code>mixed-auto</code> و<code>mixed-manual</code> و<code>limited-auto</code> و<code>limited-manual</code> بنفس الخيار <code>--lab</code>. افتح <code>paired-results.csv</code> بعد حفظ نتائج الحزمة.',
'تتطابق كل حالة ويا قرينتها في البداية، الوارد، الاضطراب، البذرة ومدة 60 s. يختلف قرار الري. تبقى موافقة التنظيف المبرمجة 4 s.',
'تقيس الكمية المسلّمة لكل قطعة والعجز عن هدف اليوم عند نهاية الستين ثانية، والفيض واستهلاك الطاقة وزمن التنظيف. انتبه إذا كمل التفريغ وبقي الفحص معزول بسبب رأس مائي غير كافي.',
'رقم كل تشغيل، الفرق لكل بستان والفرق الكلي، انتظار الموافقة منفصل عن زمن الحركة.')}
{image("figures/paired-delivery.png","التسليم المائي في أربع جولات Webots متطابقة زوجياً")}
<h2>تسليم اللاب</h2>
<ol><li>اكتب حالة كل قراءة ومسار الدليل حتى يگدر زميلك يعيدها.</li><li>أرفق <code>motion-and-balance.csv</code> أو CSV الواجهة وملف الإعدادات.</li><li>اختبر انقطاع المتصفح وإعادة التحميل. ارجع للاتصال وتحقق أن استئناف الحركة يحتاج أمر واضح.</li></ol>
<p class="muted">تنظيم الجولات والحفظ اقتبس طريقة مختبر Robotics Lab 08. من تقرير تشخيص الأعطال استُخدمت فكرة مقارنة الأمر بالقراءة، وأولوية الحماية. كل الأرقام من ساقي.</p>"""))
    save("SAQI-Lab-Guide.ar.html","ساقي — دليل المختبر","ar",p)


def english():
    rows = [(r["condition"],r["policy"],f"{amount(r):.2f}",f"{sum(p['deficitL'] for p in r['plots'].values()):.2f}",
             f"{r['water']['returnedL']:.2f}",f"{r['power']['generatedWh']:.3f}",f"{r['power']['servedLoadWh']:.3f}",
             f"{r['alarmToDisposalS']:.3f}",
             f"{r['alarmToClearS']:.3f}" if r["alarmToClearS"] is not None else "Low head")
            for r in C]
    p = []
    p.append(page("SAQI irrigation robot",f"""
<p class="muted">Technical report · Webots R2025a · model 1.1.0</p>
<p>SAQI coordinates four canal gates with one cleaning carriage. It schedules irrigation from soil-moisture demand and isolates a blocked screen before the rake lowers. The course experiments combine simulated joint feedback and camera frames with discrete water and energy models.</p>
{image(ev("overview.png"),"Figure 1. The fixed overview camera rendered this Webots world during the course checks.")}
<h2>Model and interfaces</h2>
{tbl(["Signal or actuator","Unit","Source"],[
("Gates A–D","m, % stroke","One simulated slider PositionSensor per gate"),
("Carriage and rake","m","Two Webots prismatic joints and position sensors"),
("Camera","PNG, epoch s","Robot-mounted Webots Camera and controller capture timestamp"),
("Moisture, head, flow, debris","%, m, L/s","Discrete plant and screen models"),
("Energy","W, Wh","PV and battery ledger with modeled loads")])}
<p>The browser reads versioned snapshots over loopback. A renewable operator lease gates actuation. Camera sequence IDs and timestamps distinguish live frames from stale frames. Movement and hydraulic calculations advance on fixed 32 ms ticks. Browser timeouts and leases use wall-clock monotonic time. Capture timestamps are Unix epoch seconds.</p>
<p class="muted data">Webots evidence run {RUN}. Browser run {BROWSER}.</p>"""))
    p.append(page("Mechanism and control",f"""
<h2>Degrees of freedom and coordinate frames</h2>
<p>The carriage slides along world +X. Its home is <bdi>0 m</bdi> and the four gate positions are 2, 5, 8 and 11 m. The rake travels in the local downward Z convention. Controller depth increases toward the screen and opposes world +Z in the ENU frame. At home the raised rake is near 0 m depth. Its commanded downstroke is 1.18 m. Each of the four gates adds one independent prismatic degree of freedom with 0.65 m commanded stroke. The carriage velocity limit is 1.6 m/s and the rake limit is 0.65 m/s.</p>
<h2>Feedback and safety</h2>
<p>Gate allocation becomes a normalized aperture setpoint with flow feedforward and proportional correction. The position loop uses gain 8 s⁻¹. Velocity and acceleration limits govern the six simulated axes. The cleaner checks measured X alignment within 35 mm, the gate at or below 6 mm, and flow at or below 0.045 L/s before lowering. Motion phases cover raising, travel, interlock, raking, lifting, return, unloading and verification.</p>
<div class="two">{image(ev("B-rake-webots.png"),"Figure 2. Mounted Webots camera during the B rake cycle.")}
{image(ev("D-rake-webots.png"),"Figure 3. Mounted Webots camera during the D rake cycle.")}</div>
<p>A detected screen isolates its branch and queues one job. An approved job goes through the same interlocks as an automatic job. A persistent screen or inadequate head keeps the branch isolated. Acknowledgement records operator receipt. Retry or resume requires an explicit command and the applicable safety checks.</p>
<p>Emergency stop commands gate closure and holds the gantry after deceleration. In the travel test, X advanced {DECEL:.3f} m before settling. The lowered test settled at {LOWER["settledHold"][1]:.4f} m measured depth. Edits clamp hold commands within the commanded stroke even when joint feedback overshoots slightly. Interrupted jobs and queued automatic jobs require fresh authorization after a hold.</p>"""))
    p.append(page("Balance equations and functional results",f"""
<h2>Conservation checks</h2>
<p class="note">Water residual = initial storage + inlet + signed storage adjustments − current storage − irrigation − overflow.</p>
<p class="note">Energy residual = initial battery + solar generation + signed battery adjustments − stored battery − served load − curtailed generation. Unserved demand is tracked separately from served energy.</p>
<p>Water uses litres and a head-dependent square-root discharge model. Soil moisture uses independent wetting and drying coefficients. Solar input is rated panel power × sun ratio. Idle and movement estimates contribute to load, with charge clipped at capacity. Full-battery excess accrues as curtailment. The tested tolerances were 10⁻⁶ L and 10⁻⁸ Wh. Maximum absolute residuals over {CHECK["checkedTicks"]:,} ticks were {CHECK["maxWaterResidualL"]:.3g} L and {CHECK["maxEnergyResidualWh"]:.3g} Wh.</p>
<h2>Observed checks</h2>
{tbl(["Check","Observation"],[
("Hysteresis","A stayed active on rising to 48% and inactive on falling to 48%. The 50%/70% edit reactivated it. Rejected edits preserved prior settings."),
("Allocation","35/55 and 20/55 requested fractions. C rose from "+f"{A['weighted']['C']['deliveredLps']:.2f} to {FLOW_C:.2f} L/s"+" after A closed. All wet plots delivered 0 L/s."),
("Water source","Cutoff recorded at "+f"{E['water']['cutoff']['storageL']:.2f} L"+". A 219 L input kept protection latched. A 220 L input released it. No blockage alarm from depletion."),
("Screen and faults",f"B achieved X={B_POS['xM']:.3f} m and depth {B_POS['zDownM']:.4f} m at the rake interlock. B then D completed automatically. A stalled motor latched after {E['actuator']['stallDetectionS']:.3f} s."),
("Night and recharge","At night solar was 0 W. Recharge crossed 13 Wh before release. The 80 Wh ceiling curtailed "+f"{ENERGY['full']['curtailedWh']:.4f} Wh"+"."),
("Link and browser","Checked pause and measured 1.96× timing, stale live camera, lease loss, explicit recovery, page reload, archived reset and emergency stop.")])}
<p>Flow is an estimate from the measured aperture and the model state. The model cuts flow immediately when a safety guard isolates a branch, while the measured gate takes time to close.</p>"""))
    p.append(page("Manual and automatic irrigation",f"""
<p>Four fresh Webots runs formed two matched pairs. Both policies used the same initial moisture, source and battery per pair, seed 0, step 32 ms and 1,875 ticks. Debris entered B at tick 250. An identical 125-tick scripted approval delay followed the blockage latch. Manual requested a fixed 60% opening for eligible plots, subject to all interlocks. The script reissued B's opening after a verified clear when its guards permitted. Automatic used the sum-to-100 weights 35/30/20/15 and the moisture demand latch.</p>
{tbl(["Condition","Policy","Delivered L","Deficit L","Spill L","Solar Wh","Load Wh","Bin s*","Clear s*"],rows)}
<p class="muted">* Seconds since the blockage alarm. Each pair includes the same 4.000 s approval delay. Deficit is the sum of per-plot configured target minus litres delivered at 60 s, floored at zero. A low-head result records isolation at the end of verification.</p>
{image("figures/paired-delivery.png","Figure 4. Measured joint feedback drove the delivered-volume model. Each bar is one run.")}
<p>Differences in volume reflect which plots qualified for irrigation, cap redistribution and source drawdown. A block can reach the bin even when head is too low to confirm recovery. Served energy is a model total over 60 s, with idle and movement estimates included. These two fixed pairs provide descriptive comparisons for this simulation.</p>"""))
    p.append(page("Per-plot results and reproducibility",f"""
{tbl(["Condition and policy","A L / deficit","B L / deficit","C L / deficit","D L / deficit"],
[(r["condition"]+" "+r["policy"],*(f"{r['plots'][k]['deliveredL']:.1f} / {r['plots'][k]['deficitL']:.1f}" for k in "ABCD")) for r in C])}
<h2>Run records</h2>
<p class="data">Verification {RUN}. Browser {BROWSER}.</p>
<ul class="data">{"".join("<li>"+escape(r["runId"])+"</li>" for r in C)}</ul>
<p>Each raw CSV includes a row for every fixed tick, the controller clock and native Webots time. The launch manifest preserves the initial parameters, scenario file, model version, engine and world SHA-256. The event log includes injections, rejected settings, simulated motor stall, approval, raking, disposal, verification and recovery. The browser captures belong to the separate named browser run.</p>
<h2>Limitations and supporting material</h2>
<p>Webots evaluated joint movement and its virtual camera. Moisture, hydraulic flow, screen occlusion, head, solar generation and drag-free debris transfer are modeled. Hardware tests remain for probe calibration, real flow under head, physical obstruction sensing, measured energy, and fail-safe travel and braking distances. The launcher disables native viewport rendering by default on this Windows host. Camera capture remains active. Qt startup warnings are retained in the logs.</p>
<p>Course references include <em>Robotics Lab 08 — Pose Estimation</em> for packaged runs and JSON evidence, and <em>Fault Detection and Diagnosis in Robotic Systems</em>, sections 8–10 and 12, for command-conditioned diagnosis, evidence separation and fail-safe logic. Values and photos of the virtual mechanism come from the SAQI course runs.</p>"""))
    save("SAQI-Technical-Report.en.html","SAQI Technical Report","en",p)


arabic()
english()

