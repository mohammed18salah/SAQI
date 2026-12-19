"use strict";

const english = new Map([
  ["ساقي","SAQI"],["انتقل إلى مشهد المحطة","Skip to station view"],["محطّة الري الشمسية","Solar irrigation station"],
  ["ساقي | غرفة تشغيل الري","SAQI | Irrigation control room"],["جارٍ الاتصال","Connecting"],
  ["تولّي التحكم","Take control"],["سرعة المحاكاة","Simulation speed"],["إيقاف مؤقت","Pause"],
  ["تشغيل","Run"],["إيقاف طارئ","Emergency stop"],["غرفة تشغيل الري","Irrigation control room"],["محطّة محلية","Local station"],
  ["مشهد المحطّة","Station view"],["طريقة العرض","View mode"],["ثلاثي الأبعاد","3D view"],
  ["المسقط العلوي","Overhead"],["الكاميرا","Camera"],["تكبير المشهد","Enlarge view"],["تكبير","Enlarge"],
  ["إنهاء التكبير","Exit full screen"],["مخطط محطة الري. استخدم الأسهم للتدوير والموجب والسالب للتقريب","Irrigation layout. Use arrow keys to rotate and plus or minus to zoom"],
  ["الصورة الفعلية من كاميرا عربة الروبوت في Webots","Actual feed from the Webots carriage camera"],
  ["بانتظار صورة من الكاميرا","Waiting for a camera frame"],["رسم تفاعلي","Interactive render"],
  ["إبعاد المشهد","Zoom out"],["تقريب المشهد","Zoom in"],["دوّر المشهد يساراً","Rotate left"],["دوّر المشهد يميناً","Rotate right"],
  ["إعادة المنظور","Reset view"],["اسحب لتدوير المشهد أو اختر بوابة من الرسم.","Drag to rotate or select a gate on the map."],
  ["اختيار البوابة","Select a gate"],["تشغيل المحطة","Station operations"],
  ["الماء والطاقة","Water and power"],["خزين القناة","Water storage"],["نسبة خزين القناة","Water storage percentage"],
  ["شحن البطارية","Battery charge"],["نسبة شحن البطارية","Battery charge percentage"],["تشغيل المحطّة","Station controls"],
  ["الإعدادات","Settings"],["أقسام التشغيل","Control sections"],["البوابات","Gates"],["الروبوت","Robot"],["المحاكاة","Simulation"],
  ["نظام الري","Irrigation mode"],["تلقائي","Automatic"],["يدوي","Manual"],["الفتح المطلوب للبوابة المحددة","Selected gate opening"],
  ["حرّك البوابة","Set opening"],["اختر الوضع اليدوي لتغيير الفتح.","Select manual mode to change the opening."],
  ["أغلق المحددة","Close selected"],["أغلق الكل","Close all"],["التنظيف التلقائي","Automatic cleaning"],
  ["معاينة","Inspect"],["عودة للمحطة","Return home"],["إرسال الروبوت","Dispatch robot"],["إعادة المحاولة","Retry"],
  ["إلغاء المهمة","Cancel job"],["استئناف آمن","Safe resume"],["أوامر تعليمية تغيّر مدخلات النموذج.","Change educational simulation inputs."],
  ["سيناريو جاهز","Scenario"],["استعادة الماء والطاقة","Restore water and power"],["انخفاض الخزين","Low water"],
  ["انخفاض الشحن","Low battery"],["انسداد البوابتين B وD","Block gates B and D"],["مدخلات المحاكاة","Simulation inputs"],
  ["بدء تشغيل جديد","New run"],["تولَّ التحكم من أعلى الصفحة لإرسال الأوامر.","Take control before sending commands."],
  ["قراءات البوابة","Gate readings"],["البستان","Orchard"],["عربة التنظيف","Cleaning carriage"],["عرض الكاميرا","Show camera"],
  ["بانتظار البيانات","Waiting for data"],["تقدّم المرحلة الحالية","Current phase progress"],["سجل الأحداث","Event history"],
  ["القياسات","Measurements"],["القراءات والإعدادات","Readings and settings"],["كل الأحداث","All events"],
  ["بانتظار سجل التشغيل","Waiting for events"],["ضبط الري والحماية","Irrigation and protection settings"],
  ["إغلاق","Close"],["حدّا الرطوبة مستقلان لكل بستان. الحصص أوزان للتوزيع ويجب أن يكون مجموعها","Each orchard has its own moisture band. Allocation weights must total"],
  ["حدود المصدر والبطارية","Water and battery limits"],["تطبيق وحفظ","Apply and save"],
  ["استعادة الإعدادات الأصلية","Restore defaults"],["تطبيق المدخلات","Apply inputs"],["حقن شوائب","Inject debris"],
  ["انسداد مستمر","Persistent jam"],["إزالة الشوائب المحقونة","Remove injected debris"],["تعطيل حساس الرطوبة","Fail moisture probe"],
  ["استعادة حساس الرطوبة","Restore moisture probe"],["إزالة الشوائب المحقونة لا ترفع العزل. يلزم أن ينهي الروبوت فحص الشبكة.","The branch remains isolated until the robot verifies the screen."],
  ["تحتاج موافقة المشغّل","Operator approval required"],["أغلق التنبيه","Close alert"],["انسداد مؤكد","Confirmed blockage"],
  ["عُزل الفرع لحماية القناة وأُعيد توزيع الماء. يبقى معزولاً حتى ينجح فحص الشبكة بعد التنظيف.","The branch is isolated and water has been redistributed. Isolation stays active until screen verification passes."],
  ["آخر صورة فعلية متاحة من عربة الروبوت","Latest available camera frame from the robot carriage"],["منظور الروبوت المرسوم","Rendered robot view"],
  ["بانتظار الكاميرا","Waiting for camera"],["لاحقاً","Defer"],["تأكيد","Confirm"],["إلغاء","Cancel"],
  ["النخيل","Palms"],["الحمضيات","Citrus"],["الرمان","Pomegranate"],["العنب","Grapes"],
  ["بانتظار مهمة","Idle"],["متوقف للحماية","Safety hold"],["رفع المشط","Raising rake"],["إلى البوابة","Travelling to gate"],
  ["التحقق من إغلاق البوابة","Checking gate interlock"],["إنزال المشط","Lowering rake"],["جمع الشوائب","Raking debris"],
  ["العودة إلى المحطة","Returning home"],["تفريغ الحاوية","Unloading into bin"],["فحص الشبكة","Verifying screen"],
  ["رفع آمن للمشط","Raising for recovery"],["عودة آمنة للمحطة","Returning for recovery"],["تفريغ آمن","Unloading safely"],
  ["رفع المشط للمعاينة","Raising for inspection"],["انتقال للمعاينة","Travelling for inspection"],
  ["في الطابور","Queued"],["بانتظار الموافقة","Awaiting approval"],["مؤجلة","Deferred"],["تم اعتمادها","Approved"],
  ["قيد التنفيذ","In progress"],["تحتاج إعادة محاولة بإشراف","Supervised retry required"],["انقطع اتصال المشغّل","Operator connection lost"],
  ["احتياطي الطاقة","Battery reserve"],["انتهت مهلة الحركة","Movement timed out"],["تفعيل قفل الأمان عند الشبكة","Screen interlock triggered"],
  ["قراءة موضع غير صالحة","Invalid position feedback"],["بدأ تشغيل المحطة","Station started"],["تغيّر طلب الري","Irrigation demand changed"],
  ["مرحلة الروبوت","Robot phase"],["أضيفت مهمة إلى الطابور","Cleaning job queued"],
  ["تأكد انسداد الشبكة وعُزل الفرع","Screen blockage confirmed and branch isolated"],
  ["التقط المشط الشوائب في النموذج","Rake picked up modeled debris"],["وصلت الشوائب إلى الحاوية","Debris deposited in bin"],
  ["نجح فحص الشبكة ورُفع العزل الناتج عن الانسداد","Screen verified and blockage isolation cleared"],
  ["فشل فحص الشبكة وبقي الفرع معزولاً","Screen failed verification and branch remains isolated"],
  ["توقفت المهمة وبقي العزل","Job interrupted and branch remains isolated"],["تغيّرت حالة المصدر","Water source state changed"],
  ["تغيّرت حماية الطاقة","Battery protection changed"],["تغيّرت حالة حساس التربة بالمحاكاة","Simulated probe state changed"],
  ["تغيّرت مدخلات المحاكاة","Simulation inputs changed"],["تغيّرت الشوائب المحقونة","Injected debris changed"],
  ["حُمّلت مدخلات البداية","Startup inputs applied"],["توقّف للحماية","Safety hold"],["بدأ الاستئناف الآمن","Safe recovery started"],
  ["أُلغي الفتح اليدوي للحماية","Manual opening cleared for safety"],["أمر المشغّل","Operator command"],
  ["وصل الروبوت للمعاينة","Robot arrived for inspection"],["طُبقت الإعدادات وحُفظت","Settings applied and saved"],
  ["استعيدت الإعدادات الأصلية","Defaults restored"],["تعذر تحميل الإعدادات المحفوظة","Unable to load saved settings"],
  ["شُغّل سيناريو","Scenario applied"],["نُقلت السجلات إلى أرشيف التشغيل السابق","Previous run archived"],
  ["خلل في حركة البوابة","Gate motion fault"],["ضبط ساعة المحاكاة","simulation clock"],["الإيقاف الطارئ","emergency stop"],
  ["الاستئناف الآمن","safe resume"],["وضع الري","irrigation mode"],["موضع البوابة","gate position"],["إغلاق كل البوابات","close all gates"],
  ["وضع التنظيف","cleaning mode"],["تأجيل المهمة","defer job"],["المعاينة","inspection"],["السيناريو","scenario"],
  ["حقن الشوائب","debris injection"],["حالة الحساس","probe status"],["حفظ الإعدادات","save settings"],["استعادة الإعدادات","restore defaults"],
  ["التحكم موصول","Control connected"],["الاتصال منقطع","Disconnected"],["المحاكاة متوقفة","Simulation paused"],["قراءات مباشرة","Live telemetry"],
  ["Webots متصل · مواضع مقاسة","Webots connected · measured positions"],["محاكي مستقل · مواضع مقدّرة","Standalone simulator · modeled positions"],
  ["Webots غير متصل","Webots disconnected"],["المحاكي غير متصل","Simulator disconnected"],["طبيعي","Normal"],
  ["خزين منخفض","Low water"],["الري مقطوع","Irrigation cut off"],["حماية الطاقة","Battery protection"],["الطاقة متاحة","Power available"],
  ["وارد","Inlet"],["سقف المخرج","Outlet limit"],["شمسي","Solar"],["الحمل","Load"],["الشمس","Sun"],
  ["هدف العربة","Carriage target"],["هدف المشط","Rake target"],["لا توجد مهمة نشطة","No active job"],["فارغ","Empty"],
  ["خلل حساس","Probe fault"],["معزولة","Isolated"],["تروي","Watering"],["مفتوحة","Open"],["مغلقة","Closed"],
  ["الرطوبة","Moisture"],["بدء / توقف","Start / stop"],["وزن التوزيع","Allocation weight"],["الحصة الفعالة","Effective share"],
  ["حد الفتح","Opening limit"],["الفتح المقاس","Measured opening"],["التدفق المقاس","Measured flow"],["التدفق المطلوب","Requested flow"],
  ["حجم هذا التشغيل","Run volume"],["حجم اليوم / الهدف","Today / target"],["حساس التربة","Soil probe"],["حالة البوابة","Gate status"],
  ["حجب الشبكة","Screen occlusion"],["فرق المنسوب","Differential head"],["سليم","Healthy"],["معطّل","Failed"],
  ["عرض الطلب","View request"],["الفتح مرفوض بسبب العزل أو مستوى الماء أو الرطوبة أو الطاقة.","Isolation, water, moisture or power blocks opening."],
  ["المحطة متوقفة للحماية.","The station is in a safety hold."],["الفرع معزول بسبب الحساس أو الشبكة أو عطل في البوابة.","The branch is isolated due to its probe, screen or gate."],
  ["حماية الطاقة تمنع الفتح.","Battery protection prevents opening."],["المصدر دون حد الاستئناف.","Water is below the recovery threshold."],
  ["وصلت التربة إلى حد التوقف.","Soil moisture reached the stop threshold."],["اكتمل هدف الماء لهذا اليوم.","The daily water target is complete."],
  ["اختر الوضع اليدوي لتحديد مقدار الفتح.","Select manual mode to set an opening."],["يطبّق المتحكم سقف الفتح وحدود الماء والرطوبة.","The controller enforces the opening, water and moisture limits."],
  ["الاتصال منقطع. الأوامر معطّلة.","Disconnected. Commands are disabled."],
  ["التحكم موصول. انقطاع الاتصال يفعّل التوقف للحماية.","Control connected. Losing this connection triggers a safety hold."],
  ["يلزم استعادة شروط الأمان وإغلاق البوابات قبل الاستئناف.","Restore safe conditions and close the gates before resuming."],
  ["الحركة اليدوية متاحة بعد انتهاء المهمة الحالية.","Manual movement is available once the current job finishes."],
  ["المعاينة تنتقل والمشط مرفوع. التنظيف يتطلب عزل الفرع.","Inspection travels with the rake raised. Cleaning requires branch isolation."],
  ["كاميرا Webots الفعلية","Actual Webots camera"],["الكاميرا غير متصلة","Camera disconnected"],["صورة قديمة","Stale frame"],
  ["آخر صورة أثناء الإيقاف المؤقت","Last frame before pause"],["منظور الروبوت · رسم المحاكاة","Robot view · rendered simulation"],
  ["مسقط عمودي · رسم من القراءات","Overhead · rendered from telemetry"],["مشهد ثلاثي الأبعاد · رسم من القراءات","3D · rendered from telemetry"],
  ["صورة العربة من حساس Webots","Live carriage camera from Webots"],["رسم بمنظور العربة من حالة المحاكي","Carriage view rendered from the simulator"],
  ["السكة ومسار العربة نحو هدفها. اختر بوابة على المخطط.","Rail and carriage path to its target. Select a gate on the map."],
  ["اسحب للتدوير، واستخدم + و− للتقريب. اختر بوابة من الرسم.","Drag to rotate, use + and − to zoom, or select a gate on the map."],
  ["بدء الري (%)","Start moisture (%)"],["توقف الري (%)","Stop moisture (%)"],["وزن التوزيع (%)","Allocation weight (%)"],["أقصى فتح (%)","Max opening (%)"],
  ["سقف المخرج (L/s)","Outlet limit (L/s)"],["القطع (L)","Cutoff (L)"],["التحذير (L)","Warning (L)"],["الاستئناف (L)","Recovery (L)"],
  ["احتياطي البطارية (Wh)","Battery reserve (Wh)"],["عودة الطاقة (Wh)","Power recovery (Wh)"],["رطوبة التربة (%)","Soil moisture (%)"],
  ["خزين القناة (%)","Water storage (%)"],["الوارد (L/s)","Inlet (L/s)"],["الشمس (%)","Sunlight (%)"],["البطارية (%)","Battery (%)"],
  ["تم تولّي التحكم.","Control is now active."],["المتحكم غير متصل. لم يُرسل الأمر.","Controller disconnected. The command was not sent."],
  ["تولَّ التحكم أولاً لإرسال الأمر.","Take control before sending a command."],["تعذر الاتصال بالمتحكم.","Could not reach the controller."],
  ["يلزم تولّي التحكم. قد يكون مشغّل آخر متصلاً.","Take control first. Another operator may hold the lease."],
  ["انتهت صلاحية الأمر أو تغيّر التشغيل. حاول بعد وصول قراءة جديدة.","Command expired or the run changed. Try again after the next update."],
  ["مجموع الحصص يجب أن يساوي 100%.","The allocation weights must total 100%."],
  ["حدّ البدء يجب أن يكون أقل من حدّ التوقف.","The start threshold must be below the stop threshold."],
  ["يجب أن يكون القطع أقل من التحذير، والتحذير أقل من الاستئناف.","Cutoff must be below warning, which must be below recovery."],
  ["احتياطي الطاقة يجب أن يكون موجباً وأقل من حدّ الاستئناف.","Battery reserve must be positive and below recovery."],
  ["حماية الطاقة أو قراءة البطارية تمنع هذا الإجراء.","Battery protection or an invalid charge reading blocks the command."],
  ["الإجراء غير متاح لحالة المهمة الحالية.","This action is unavailable in the current job state."],
  ["انتظر قراءة إغلاق البوابات قبل الاستئناف.","Wait for the measured gates to close before resuming."],
  ["أعد الروبوت إلى المحطّة قبل بدء تشغيل جديد.","Send the robot home before starting a new run."],
  ["انتظر انتهاء حركة الروبوت أو ألغِ المهمة أولاً.","Wait for the current motion to finish or cancel the job."],
  ["أزل سبب التوقف ثم استخدم الاستئناف الآمن.","Resolve the hold before selecting safe resume."],
  ["راجع القيم المدخلة والوحدات والحدود المسموح بها.","Check the input values, units and allowed limits."],
  ["أدخل قيمة واحدة على الأقل.","Enter at least one value."],["التكبير غير متاح في هذا المتصفح.","Full screen is unavailable in this browser."],
  ["الرجوع إلى الري التلقائي؟","Return to automatic irrigation?"],
  ["قد تفتح البوابات وفق رطوبة التربة وتوفر الماء والطاقة. تُلغى أوامر الفتح اليدوي.","Gates may open according to soil moisture, water and power. Manual openings will be cleared."],
  ["بدء تشغيل جديد؟","Start a new run?"],
  ["تُغلق البوابات ويُحفظ هذا التشغيل في الأرشيف. يعود عداد المحاكاة إلى الصفر وتبقى الإعدادات المحفوظة.","The gates close and this run is archived. The clock resets and saved settings carry over."],
  ["استعادة الإعدادات الأصلية؟","Restore the default settings?"],
  ["تُستبدل حدود الرطوبة وحصص الماء وحدود الحماية ووضع التنظيف بالقيم الموجودة في إعدادات المحطة.","Replace the moisture bands, shares, safety limits and cleaning mode with the configured defaults."],
  ["مقبول","Accepted"],["مرفوض","Rejected"],
  ["كاميرا الذراع","Robot camera"],["أوامر البوابة المحددة","Selected gate commands"],
  ["افتح البوابة","Open gate"],["أغلق البوابة","Close gate"],["أضف مخلفات","Inject debris"],["إرسال الذراع","Dispatch robot"],
  ["ألغِ تجاوز البوابة","Release gate override"],["تنبيهات المحطة","Station alerts"],
  ["عرض تلقائي للري والتنظيف","Automatic irrigation and cleaning demonstration"],
  ["محاكاة","Simulation"],["العرض التلقائي","Automatic demonstration"],["ابدأ العرض التلقائي","Start automatic demonstration"],
  ["أنهِ العرض وأغلق البوابات","End demo and close gates"],
  ["تدفق الري","Irrigation flow"],["تفتح","Opening"],["تغلق","Closing"],
  ["يُؤرشف التشغيل الحالي أولاً. يروي المتحكم البوابة المختارة ويغلقها عند تأكيد الانسداد ثم يرسل الذراع تلقائياً.","The current run is archived. The controller waters the selected plot, closes its gate when blockage is confirmed and dispatches the robot automatically."],
  ["يبدأ العرض عندما يكون الذراع في المحطة والبوابات جاهزة.","The robot must be at its dock and ready to start."],
  ["بانتظار تأكيد إغلاق البوابات لبدء التشغيل الجديد.","Waiting for measured gate closure before starting a new run."],
  ["العرض التلقائي قيد التشغيل.","Automatic demonstration in progress."],
  ["تفتح البوابة ويجري الماء","Gate opens and water flows"],
  ["المخلفات موجودة. يجري التحقق من الانسداد","Debris introduced. Checking for blockage"],
  ["الفرع معزول والذراع ينفّذ التنظيف","Branch isolated and robot cleaning"],
  ["نجح الفحص. يعود الري حسب طلب التربة","Screen verified. Irrigation follows demand"],
  ["اكتمل العرض ونجح تنظيف الشبكة","Demonstration complete and screen verified"],
  ["لم يكتمل العرض. راجع التنبيهات والقراءات","Demonstration did not complete. Check alerts and telemetry"],
  ["توقف العرض. راجع حالة الحماية والذراع","Demonstration interrupted. Check safety and robot status"],
  ["انتظر نهاية العرض أو استخدم الإغلاق العام قبل تغيير الأوامر.","Wait for the demo to finish or close all gates before changing commands."],
  ["العرض يحتاج حصة وفتح وماء كافي للبوابة المختارة. راجع الإعدادات.","The selected gate needs available share, aperture and supply. Check its settings."],
  ["سقف فتح هذه البوابة صفر.","This gate has a zero aperture limit."],
  ["تجاوز يدوي للبوابة. ألغِ التجاوز من تبويب البوابات.","Manual override active. Release it in the Gates tab."],
  ["التنظيف التلقائي مفعّل. يرسل المتحكم الذراع بعد تأكيد الانسداد.","Automatic cleaning is on. The controller dispatches the robot after blockage is confirmed."],
  ["إرسال الذراع متاح بعد تأكيد الانسداد. إضافة المخلفات مدخل للمحاكاة.","Dispatch becomes available once blockage is confirmed. Inject debris is a simulation input."],
  ["لا توجد تنبيهات نشطة","No active alerts"],["تأكيد قراءة التنبيه","Acknowledge alert"],
  ["تمت قراءة التنبيه والعزل مستمر","Alert acknowledged. Branch remains isolated"]
]);

const staticText = new Map();
const staticAttributes = new Map();
let language = "ar";
try { if (localStorage.getItem("saqi.language") === "en") language = "en"; } catch {}

const say = (ar, en) => language === "en" ? en : ar;
const tr = value => language === "en" ? english.get(String(value)) ?? value : value;

function applyLanguage(next) {
  language = next;
  document.documentElement.lang = language;
  document.documentElement.dir = say("rtl","ltr");
  document.title = tr("ساقي | غرفة تشغيل الري");
  for (const [node, original] of staticText) {
    if (node.isConnected) node.nodeValue = original.replace(original.trim(),tr(original.trim()));
  }
  for (const [element, entries] of staticAttributes) {
    for (const [key, value] of entries) element.setAttribute(key,tr(value));
  }
  const button = document.getElementById("language");
  button.textContent = say("EN","العربية");
  button.setAttribute("aria-label",say("عرض الواجهة بالإنكليزية","Switch to Arabic"));
  try { localStorage.setItem("saqi.language",language); } catch {}
}

const walker = document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
while (walker.nextNode()) {
  const node = walker.currentNode;
  if (english.has(node.nodeValue.trim())) staticText.set(node,node.nodeValue);
}
for (const element of document.querySelectorAll("[aria-label],[alt]")) {
  const entries = ["aria-label","alt"].flatMap(key => {
    const value = element.getAttribute(key);
    return english.has(value) ? [[key,value]] : [];
  });
  if (entries.length) staticAttributes.set(element,entries);
}
applyLanguage(language);

