"use strict";

const $ = id => document.getElementById(id);
const all = selector => [...document.querySelectorAll(selector)];
const num = (value, digits = 1) => value == null ? "—" : Number(value).toFixed(digits);
const unit = (value, suffix, digits) => value == null ? "—" : num(value, digits) + " " + suffix;
const names = {A:"النخيل", B:"الحمضيات", C:"الرمان", D:"العنب"};
const phases = {
  idle:"بانتظار مهمة", held:"متوقف للحماية", raise:"رفع المشط", travel:"إلى البوابة", interlock:"التحقق من إغلاق البوابة",
  lower:"إنزال المشط", rake:"جمع الشوائب", lift:"رفع المشط", return:"العودة إلى المحطة", unload:"تفريغ الحاوية",
  verify:"فحص الشبكة", recover_raise:"رفع آمن للمشط", recover_home:"عودة آمنة للمحطة", recover_unload:"تفريغ آمن",
  inspect_raise:"رفع المشط للمعاينة", inspect_travel:"انتقال للمعاينة"
};
const jobLabels = {queued:"في الطابور", waiting_approval:"بانتظار الموافقة", deferred:"مؤجلة",
  approved:"تم اعتمادها", active:"قيد التنفيذ", retry_required:"تحتاج إعادة محاولة بإشراف"};
const reasons = {emergency:"إيقاف طارئ", operator_link_lost:"انقطع اتصال المشغّل", low_power:"احتياطي الطاقة",
  cleaner_timeout:"انتهت مهلة الحركة", screen_interlock:"تفعيل قفل الأمان عند الشبكة", gantry_feedback:"قراءة موضع غير صالحة"};
const messages = {
  started:"بدأ تشغيل المحطة", demand_changed:"تغيّر طلب الري", phase:"مرحلة الروبوت", job_created:"أضيفت مهمة إلى الطابور",
  screen_latched:"تأكد انسداد الشبكة وعُزل الفرع", debris_attached:"التقط المشط الشوائب في النموذج", debris_disposed:"وصلت الشوائب إلى الحاوية",
  screen_verified:"نجح فحص الشبكة ورُفع العزل الناتج عن الانسداد", screen_verification_failed:"فشل فحص الشبكة وبقي الفرع معزولاً",
  job_interrupted:"توقفت المهمة وبقي العزل", source_state:"تغيّرت حالة المصدر", power_state:"تغيّرت حماية الطاقة",
  probe_overridden:"تغيّرت حالة حساس التربة بالمحاكاة", inputs_overridden:"تغيّرت مدخلات المحاكاة",
  debris_overridden:"تغيّرت الشوائب المحقونة", startup_overrides:"حُمّلت مدخلات البداية", hold:"توقّف للحماية", resumed:"بدأ الاستئناف الآمن",
  manual_opening_cleared:"أُلغي الفتح اليدوي للحماية", command:"أمر المشغّل", inspection_arrived:"وصل الروبوت للمعاينة",
  settings_applied:"طُبقت الإعدادات وحُفظت", settings_restored:"استعيدت الإعدادات الأصلية", settings_load_rejected:"تعذر تحميل الإعدادات المحفوظة",
  scenario_loaded:"شُغّل سيناريو", run_reset:"نُقلت السجلات إلى أرشيف التشغيل السابق", gate_motion_fault:"خلل في حركة البوابة",
  alarm_acknowledged:"تأكيد قراءة التنبيه"
};
const demoLabels = {
  irrigate:"تفتح البوابة ويجري الماء", detect:"المخلفات موجودة. يجري التحقق من الانسداد",
  clean:"الفرع معزول والذراع ينفّذ التنظيف", reopen:"نجح الفحص. يعود الري حسب طلب التربة",
  complete:"اكتمل العرض ونجح تنظيف الشبكة", failed:"لم يكتمل العرض. راجع التنبيهات والقراءات",
  interrupted:"توقف العرض. راجع حالة الحماية والذراع"
};
const actionLabels = {
  set_transport:"ضبط ساعة المحاكاة", emergency_stop:"الإيقاف الطارئ", resume:"الاستئناف الآمن",
  irrigation_mode:"وضع الري", manual_gate:"موضع البوابة", close_all:"إغلاق كل البوابات", cleaning_mode:"وضع التنظيف",
  approve:"إرسال الروبوت", defer:"تأجيل المهمة", cancel:"إلغاء المهمة", retry:"إعادة المحاولة",
  inspect:"المعاينة", go_home:"العودة إلى المحطة", scenario:"السيناريو", inject_inputs:"مدخلات المحاكاة",
  inject_debris:"حقن الشوائب", inject_probe:"حالة الحساس", apply_settings:"حفظ الإعدادات",
  restore_defaults:"استعادة الإعدادات", reset_run:"بدء تشغيل جديد", start_demo:"العرض التلقائي",
  ack_alarm:"تأكيد قراءة التنبيه"
};

const viewDefaults = {angle:-.24, tilt:.91, zoom:1};
let selected = "A", view = {...viewDefaults}, hitTargets = [];
let state = null, connected = false, leased = false, wantsLease = false, pending = false;
let approvalPlot = null, dismissedJobs = new Set(), cursor = 0, events = [];
let frameKey = "", frameUrl = "", frameRequest = null, frameFailed = false, cameraReady = false;
let decodedFrame = null;
let nextDraw = false, drag = null;
let lastDraw = 0, snapshotAt = 0, alertKey = "", stationView = "overview";
const clientId = crypto.randomUUID();

function text(id, value) {
  const el = $(id);
  value = tr(value);
  if (el.textContent !== String(value)) el.textContent = value;
}

function tone(id, label, className, base = "chip") {
  text(id, label);
  $(id).className = base + " " + className;
}

function report(value, error = false) {
  const dialog = $("settings").open ? $("settings-error") : $("approval").open ? $("approval-error") : null;
  if (dialog) dialog.textContent = error ? tr(value) : "";
  $("notice").hidden = false;
  $("notice").classList.toggle("danger-note", error);
  text("notice", value);
}

function refusal(error) {
  const message = error.message;
  const labels = [
    [/lease/,"يلزم تولّي التحكم. قد يكون مشغّل آخر متصلاً."],
    [/stale|timestamp|runId|run reset/,"انتهت صلاحية الأمر أو تغيّر التشغيل. حاول بعد وصول قراءة جديدة."],
    [/sum to 100/,"مجموع الحصص يجب أن يساوي 100%."],
    [/startPct.*less/,"حدّ البدء يجب أن يكون أقل من حدّ التوقف."],
    [/cutoffL.*warnL/,"يجب أن يكون القطع أقل من التحذير، والتحذير أقل من الاستئناف."],
    [/reserveWh.*restartWh/,"احتياطي الطاقة يجب أن يكون موجباً وأقل من حدّ الاستئناف."],
    [/battery reserve|power|batteryWh/,"حماية الطاقة أو قراءة البطارية تمنع هذا الإجراء."],
    [/guard prohibits/,"الفتح مرفوض بسبب العزل أو مستوى الماء أو الرطوبة أو الطاقة."],
    [/current state|job's/,"الإجراء غير متاح لحالة المهمة الحالية."],
    [/demonstration is active/,"انتظر نهاية العرض أو استخدم الإغلاق العام قبل تغيير الأوامر."],
    [/demo gate|demo water/,"العرض يحتاج حصة وفتح وماء كافي للبوابة المختارة. راجع الإعدادات."],
    [/closed|closure/,"انتظر قراءة إغلاق البوابات قبل الاستئناف."],
    [/send the robot home/,"أعد الروبوت إلى المحطّة قبل بدء تشغيل جديد."],
    [/cleaner.*busy|cleaner.*idle/,"انتظر انتهاء حركة الروبوت أو ألغِ المهمة أولاً."],
    [/hold|safety/,"أزل سبب التوقف ثم استخدم الاستئناف الآمن."],
    [/finite number|at least|expected fields/,"راجع القيم المدخلة والوحدات والحدود المسموح بها."]
  ];
  return labels.find(([pattern]) => pattern.test(message))?.[1]
    || (error instanceof TypeError ? "تعذر الاتصال بالمتحكم." : say("رفض المتحكم الأمر. ","Controller declined the command. ") + message);
}

async function api(path, body) {
  const response = await fetch("/api/v1" + path, {
    signal: AbortSignal.timeout(2300),
    ...(body ? {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)} : {})
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || response.statusText);
  return result;
}

async function takeControl() {
  if (!state || !connected) throw new Error("تعذر الاتصال بالمتحكم.");
  await api("/lease", {runId:state.runId, clientId});
  leased = wantsLease = true;
  updateControls();
}

async function action(name, args = {}, button, allowTakeControl = false) {
  if (!state || !connected) {
    report("المتحكم غير متصل. لم يُرسل الأمر.", true);
    return false;
  }
  if (pending && name !== "emergency_stop") return false;
  if (!leased && name !== "emergency_stop" && !allowTakeControl) {
    report("تولَّ التحكم أولاً لإرسال الأمر.", true);
    return false;
  }
  if (name !== "emergency_stop") {
    pending = true;
    updateControls();
  }
  if (button) button.disabled = true;
  try {
    if (!leased && allowTakeControl) await takeControl();
    const requestId = crypto.randomUUID();
    let receipt = await api("/commands", {apiVersion:1, runId:state.runId, clientId, requestId,
      issuedAt:Date.now()/1000, action:name, args, confirm:true});
    for (let i = 0; i < 22 && receipt.status === "queued"; i++) {
      await new Promise(resolve => setTimeout(resolve, 95));
      receipt = await api("/commands/" + requestId);
    }
    if (receipt.status === "rejected") throw new Error(receipt.error);
    if (receipt.status !== "applied") {
      report(say("بقي الأمر قيد الانتظار. راجع السجل قبل إرساله مرة ثانية. ",
                 "The command is still pending. Check the log before retrying. ") + requestId, true);
      return false;
    }
    report(say("تم قبول أمر ","Command accepted: ") + tr(actionLabels[name]) + ".");
    return true;
  } catch (error) {
    report(refusal(error), true);
    return false;
  } finally {
    if (name !== "emergency_stop") pending = false;
    updateControls();
  }
}

function confirmAction(title, copy) {
  const dialog = $("confirm");
  text("confirm-title", title);
  text("confirm-text", copy);
  dialog.showModal();
  return new Promise(resolve => {
    let accepted = false;
    const form = dialog.querySelector("form");
    const decide = event => {
      event.preventDefault();
      accepted = event.submitter?.value === "confirm";
      dialog.close();
    };
    form.addEventListener("submit", decide);
    dialog.addEventListener("close", () => {
      form.removeEventListener("submit", decide);
      resolve(accepted);
    }, {once:true});
  });
}

function on(id, handler) { $(id).addEventListener("click", handler); }
on("language", () => {
  applyLanguage(say("en","ar"));
  $("notice").hidden = true;
  if (state) {
    lastJobs = "-";
    catalog();
    render();
    if (events.length) renderEvents();
  }
});
on("lease", async () => {
  try { await takeControl(); report("تم تولّي التحكم."); }
  catch (error) { report(refusal(error), true); }
});
on("stop", event => action("emergency_stop", {}, event.currentTarget));
on("pause", event => action("set_transport", {paused:!state.transport.paused}, event.currentTarget));
$("speed").addEventListener("change", event => action("set_transport", {speed:Number(event.target.value)}, event.target));
on("manual", event => action("irrigation_mode", {mode:"manual"}, event.currentTarget));
on("auto", async event => {
  const button = event.currentTarget;
  if (state.irrigationMode === "automatic") return;
  if (await confirmAction("الرجوع إلى الري التلقائي؟", "قد تفتح البوابات وفق رطوبة التربة وتوفر الماء والطاقة. تُلغى أوامر الفتح اليدوي.")) {
    await action("irrigation_mode", {mode:"automatic"}, button);
  }
});
on("close-all", event => action("close_all", {}, event.currentTarget));
on("close-gate", event => action("manual_gate", {plot:selected, openingPct:0}, event.currentTarget));
on("quick-open", event => action("manual_gate", {plot:selected, openingPct:currentPlot().limitPct}, event.currentTarget));
on("quick-close", event => action("manual_gate", {plot:selected, openingPct:0}, event.currentTarget));
on("clear-override", event => action("manual_gate", {plot:selected, openingPct:null}, event.currentTarget));
on("quick-debris", event => action("inject_debris", {plot:selected, occlusion:.94, persistent:false}, event.currentTarget));
on("quick-dispatch", event => action("approve", {plot:selected}, event.currentTarget));
on("stop-demo", event => action("close_all", {}, event.currentTarget));
on("start-demo", async event => {
  const button = event.currentTarget, plot = selected;
  if (await confirmAction("ابدأ العرض التلقائي", "يُؤرشف التشغيل الحالي أولاً. يروي المتحكم البوابة المختارة ويغلقها عند تأكيد الانسداد ثم يرسل الذراع تلقائياً.")) {
    await action("start_demo", {plot}, button);
  }
});
$("gate-form").addEventListener("submit", event => {
  event.preventDefault();
  action("manual_gate", {plot:selected, openingPct:$("opening").valueAsNumber}, event.submitter);
});
$("auto-clean").addEventListener("change", event => action("cleaning_mode", {
  mode:event.target.checked ? "automatic" : "approval"
}, event.target));
for (const [id, name] of [["inspect","inspect"],["dispatch","approve"],["retry","retry"],["cancel-job","cancel"]]) {
  on(id, event => action(name, {plot:selected}, event.currentTarget));
}
on("home", event => action("go_home", {}, event.currentTarget));
on("resume", event => action("resume", {}, event.currentTarget));
on("preset", event => action("scenario", {name:$("scenario").value}, event.currentTarget));
on("reset", async event => {
  const button = event.currentTarget;
  if (await confirmAction("بدء تشغيل جديد؟", "تُغلق البوابات ويُحفظ هذا التشغيل في الأرشيف. يعود عداد المحاكاة إلى الصفر وتبقى الإعدادات المحفوظة.")) {
    await action("reset_run", {}, button);
  }
});

for (const button of all("[data-dismiss]")) button.addEventListener("click", () => button.closest("dialog").close());
$("approval").addEventListener("close", event => {
  if (event.currentTarget.open) return;
  if (approvalPlot) dismissedJobs.add(approvalPlot);
  approvalPlot = null;
});
for (const [id, name] of [["approve","approve"],["defer","defer"]]) on(id, async event => {
  const plot = approvalPlot;
  if (plot && await action(name, {plot}, event.currentTarget, true) && approvalPlot === plot) $("approval").close();
});

function numericField(label, name, value, max) {
  const wrap = document.createElement("label");
  wrap.textContent = tr(label);
  const input = document.createElement("input");
  Object.assign(input, {type:"number", dir:"ltr", name, step:"any", min:0, max, value:value ?? ""});
  wrap.append(input);
  return wrap;
}

const resourceFields = {
  source:{headerMaxLps:"سقف المخرج (L/s)", cutoffL:"القطع (L)", warnL:"التحذير (L)", recoverL:"الاستئناف (L)"},
  power:{reserveWh:"احتياطي البطارية (Wh)", restartWh:"عودة الطاقة (Wh)"}
};
const settingsLabels = {startPct:"بدء الري (%)", stopPct:"توقف الري (%)", sharePct:"وزن التوزيع (%)", limitPct:"أقصى فتح (%)"};

function drawSettings() {
  const settings = state.settings;
  $("plot-settings").replaceChildren(...Object.entries(settings.plots).map(([id, values]) => {
    const set = document.createElement("fieldset");
    const legend = document.createElement("legend");
    legend.textContent = tr(names[id]) + " · " + id;
    const fields = document.createElement("div");
    for (const [key, label] of Object.entries(settingsLabels)) {
      const field = numericField(label, id+"."+key, values[key], 100);
      field.lastChild.required = true;
      fields.append(field);
    }
    set.append(legend, fields);
    return set;
  }));
  $("resource-settings").replaceChildren();
  for (const [section, values] of Object.entries(resourceFields)) {
    for (const [key, label] of Object.entries(values)) {
      const max = section === "power" ? state.power.capacityWh : key === "headerMaxLps" ? state.limits.maxInflowLps : state.water.capacityL;
      const field = numericField(label, section+"."+key, settings[section][key], max);
      field.lastChild.required = true;
      $("resource-settings").append(field);
    }
  }
  $("settings-error").textContent = "";
  updateTotal();
}

function formNumber(form, key) {
  return form.elements.namedItem(key).valueAsNumber;
}

function updateTotal() {
  if (!state || !$("plot-settings").childElementCount) return;
  const total = Object.keys(state.settings.plots).reduce((sum, id) => sum + formNumber($("settings-form"), id+".sharePct"), 0);
  const good = Math.abs(total - 100) < 1e-8;
  text("share-total", say("مجموع الحصص ","Allocation total ") + num(total, 3) + "%");
  $("share-total").className = "total " + (good ? "ok" : "warn");
  $("save-settings").disabled = !leased || !connected || !good;
  $("share-total").dataset.valid = String(good);
}
on("settings-open", () => {
  if (!state) return;
  drawSettings();
  $("settings").showModal();
});
$("settings-form").addEventListener("input", updateTotal);
$("settings-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const next = structuredClone(state.settings);
  for (const [id, values] of Object.entries(next.plots)) {
    for (const key of Object.keys(values)) values[key] = formNumber(form, id+"."+key);
    if (values.startPct >= values.stopPct) {
      report(say("حد البدء يجب أن يكون أقل من حد التوقف للبوابة ",
                 "The start threshold must be below the stop threshold for gate ") + id + ".", true);
      return;
    }
  }
  if ($("share-total").dataset.valid !== "true") return;
  for (const [section, values] of Object.entries(resourceFields)) {
    for (const key of Object.keys(values)) next[section][key] = formNumber(form, section+"."+key);
  }
  if (await action("apply_settings", next, event.submitter)) $("settings").close();
});
on("defaults", async event => {
  const button = event.currentTarget;
  if (await confirmAction("استعادة الإعدادات الأصلية؟", "تُستبدل حدود الرطوبة وحصص الماء وحدود الحماية ووضع التنظيف بالقيم الموجودة في إعدادات المحطة.")) {
    if (await action("restore_defaults", {}, button)) $("settings").close();
  }
});

on("injections-open", () => {
  if (!state) return;
  text("injection-target", say("تُطبق قراءة الرطوبة والشوائب والحساس على بستان ",
                             "Moisture, debris and probe changes apply to ") + tr(names[selected]) + " · " + selected + ".");
  $("simulation-inputs").replaceChildren(...[
    ["رطوبة التربة (%)","moisture",100],["خزين القناة (%)","storage",100],
    ["الوارد (L/s)","inflow",state.limits.maxInflowLps],["الشمس (%)","sun",100],["البطارية (%)","battery",100]
  ].map(([label,key,max]) => numericField(label,key,"",max)));
  $("injections").showModal();
});
$("inputs-form").addEventListener("submit", async event => {
  event.preventDefault();
  const args = {};
  const form = event.currentTarget;
  for (const [field, transform] of Object.entries({
    moisture:value => args.moisturePct = {[selected]:value},
    storage:value => args.storageL = value * state.water.capacityL / 100,
    inflow:value => args.sourceInflowLps = value,
    sun:value => args.sunRatio = value / 100,
    battery:value => args.batteryWh = value * state.power.capacityWh / 100
  })) {
    const value = formNumber(form, field);
    if (Number.isFinite(value)) transform(value);
  }
  if (!Object.keys(args).length) { report("أدخل قيمة واحدة على الأقل.", true); return; }
  if (await action("inject_inputs", args, event.submitter)) $("injections").close();
});
for (const [id, occlusion, persistent] of [["block",.93,false],["jam",.93,true],["clear-debris",0,false]]) {
  on(id, async event => {
    if (await action("inject_debris", {plot:selected, occlusion, persistent}, event.currentTarget)) $("injections").close();
  });
}
for (const [id, failed] of [["probe",true],["probe-restore",false]]) {
  on(id, async event => {
    if (await action("inject_probe", {plot:selected, failed}, event.currentTarget)) $("injections").close();
  });
}

function currentPlot() { return state?.plots.find(p => p.id === selected); }
function selectPlot(id) {
  if (id === selected || !state?.plots.some(p => p.id === id)) return;
  selected = id;
  const plot = currentPlot();
  $("opening").value = plot.manualPct ?? 0;
  $("plot-select").value = id;
  render();
}
$("plot-select").addEventListener("change", event => selectPlot(event.target.value));
for (const button of all("[data-tab]")) button.addEventListener("click", () => {
  for (const other of all("[data-tab]")) {
    other.setAttribute("aria-pressed", String(button === other));
    $(other.dataset.tab+"-panel").hidden = button !== other;
  }
});

function changeView(next) {
  if (next !== "camera") stationView = next;
  $("monitors").classList.toggle("camera-focus",next === "camera");
  for (const button of all("[data-view]")) button.setAttribute("aria-pressed", String(button.dataset.view === next));
  renderCamera();
  requestDraw();
}
for (const button of all("[data-view]")) button.addEventListener("click", () => changeView(button.dataset.view));
on("show-camera", () => {
  changeView("camera");
  $("scene-title").scrollIntoView({block:"nearest"});
});
on("expand", async () => {
  try { if (document.fullscreenElement) await document.exitFullscreen(); else await document.querySelector(".stage").requestFullscreen(); }
  catch { report("التكبير غير متاح في هذا المتصفح.", true); }
});


document.addEventListener("fullscreenchange", () => {
  text("expand", document.fullscreenElement ? "إنهاء التكبير" : "تكبير");
  requestDraw();
});

const clamp = (value,min,max) => Math.max(min, Math.min(max,value));
function zoom(delta) {
  view.zoom = clamp(view.zoom + delta, .65, 2.1);
  requestDraw();
}
on("zoom-in", () => zoom(.15));
on("zoom-out", () => zoom(-.15));
on("turn-left", () => { view.angle -= .17; requestDraw(); });
on("turn-right", () => { view.angle += .17; requestDraw(); });
on("reset-view", () => { view = {...viewDefaults}; requestDraw(); });

$("world").addEventListener("keydown", event => {
  if (["+", "="].includes(event.key)) zoom(.15);
  else if (event.key === "-") zoom(-.15);
  else if (event.key === "Home") { view = {...viewDefaults}; requestDraw(); }
  else if (stationView === "overview" && ["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(event.key)) {
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") view.angle += event.key === "ArrowLeft" ? -.13 : .13;
    else view.tilt = clamp(view.tilt + (event.key === "ArrowUp" ? .08 : -.08), .32, 1.45);
    requestDraw();
  } else return;
  event.preventDefault();
});

$("world").addEventListener("pointerdown", event => {
  if (!event.isPrimary || event.button !== 0) return;
  drag = {id:event.pointerId,x:event.clientX,y:event.clientY, angle:view.angle, tilt:view.tilt, distance:0};
  $("world").setPointerCapture(event.pointerId);
});
$("world").addEventListener("pointermove", event => {
  if (!drag || drag.id !== event.pointerId) return;
  const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
  drag.distance = Math.max(drag.distance, Math.hypot(dx,dy));
  if (stationView !== "overview" || drag.distance < 5) return;
  view.angle = drag.angle + dx * .009;
  view.tilt = clamp(drag.tilt + dy * .007,.32,1.45);
  requestDraw();
});
$("world").addEventListener("pointerup", event => {
  if (!drag || drag.id !== event.pointerId) return;
  if (drag.distance < 8 && hitTargets.length) {
    const rect = $("world").getBoundingClientRect();
    const distances = hitTargets.map(([x,y]) => Math.hypot(x-event.clientX+rect.left, y-event.clientY+rect.top));
    const distance = Math.min(...distances);
    if (distance <= 42) selectPlot(state.plots[distances.indexOf(distance)].id);
  }
  drag = null;
});
$("world").addEventListener("pointercancel", () => { drag = null; });
$("world").addEventListener("wheel", event => {
  if (!event.ctrlKey) return;
  event.preventDefault();
  zoom(event.deltaY < 0 ? .12 : -.12);
}, {passive:false});

function canvasState(now) {
  const c = state.cleaner;
  const elapsed = connected && !state.transport.paused
    ? Math.min(.38, (now - snapshotAt) / 1000) * state.transport.speed : 0;
  return {
    t:state.timeS + elapsed, vol:state.water.storageL,
    c:{reservoir:{capacityL:state.water.capacityL,inletLps:state.water.inflowLps},
      robot:{stationsM:state.plots.map(p => p.xM)}},
    r:{x:c.xM ?? 0,z:c.zDownM ?? 0,target:c.targetXM,count:c.binCount,cargo:c.cargo},
    g:state.plots.map(p => ({id:p.id,wet:p.moisturePct ?? 0,flow:p.measuredLps,dirt:100*p.screen.occlusion,
      ap:p.aperturePct ?? 0,blocked:p.isolated,soilFault:!p.probeOk}))
  };
}
function paintCanvas(canvas, perspective, now) {
  const size = canvas.getBoundingClientRect(), dpr = Math.min(2, devicePixelRatio);
  if (size.width < 1 || size.height < 1) return [];
  const pixels = [Math.round(size.width*dpr), Math.round(size.height*dpr)];
  if (canvas.width !== pixels[0] || canvas.height !== pixels[1]) [canvas.width,canvas.height] = pixels;
  const context = canvas.getContext("2d");
  context.setTransform(dpr,0,0,dpr,0,0);
  if (!state) return [];
  return drawCanal(context,size.width,size.height,canvasState(now),perspective,state.plots.findIndex(p => p.id === selected),
    view.angle,view.tilt,view.zoom);
}
function requestDraw() {
  if (nextDraw) return;
  nextDraw = true;
  requestAnimationFrame(now => {
    nextDraw = false;
    if (now - lastDraw >= 27) {
      hitTargets = paintCanvas($("world"),stationView,now);
      if (!$("robot-view").hidden) paintCanvas($("robot-view"),"camera",now);
      if ($("approval").open && !$("approval-canvas").hidden) paintCanvas($("approval-canvas"),"camera",now);
      lastDraw = now;
    } else {
      requestDraw();
    }
    if (connected && !state?.transport.paused && !document.hidden
      && now - snapshotAt < 390 && !matchMedia("(prefers-reduced-motion: reduce)").matches
      && state?.plots.some(plot => plot.measuredLps > .045)) requestDraw();
  });
}
const monitorResize = new ResizeObserver(requestDraw);
for (const monitor of [$("viewport"), $("camera-view")]) monitorResize.observe(monitor);

function captureLabel() {
  const frame = decodedFrame;
  if (!frame?.capturedAt) return "";
  const stamp = new Intl.DateTimeFormat("en-GB", {timeStyle:"medium",hourCycle:"h23"}).format(frame.capturedAt*1000);
  return stamp + " · t " + num(frame.timeS,2) + " s";
}
function cameraStatus() {
  if (!connected) return "الكاميرا غير متصلة";
  if (!cameraReady) return "بانتظار صورة من الكاميرا";
  if (state.transport.paused) return "آخر صورة أثناء الإيقاف المؤقت";
  if (!state.cameraFrame || frameFailed || Date.now()/1000-decodedFrame.capturedAt > 2.5) return "صورة قديمة";
  return "كاميرا Webots الفعلية";
}
function renderCamera(scheduleFetch = true) {
  const liveMode = state?.engine === "webots";
  const cameraLabel = liveMode ? cameraStatus() : "منظور الروبوت · رسم المحاكاة";
  $("feed").hidden = !liveMode || !cameraReady;
  $("robot-view").hidden = !state || liveMode;
  $("camera-empty").hidden = Boolean(state && (!liveMode || cameraReady));
  text("camera-empty", liveMode ? cameraLabel : "بانتظار صورة من الكاميرا");
  $("camera-view").dataset.camera = !connected ? "offline" : liveMode && cameraLabel !== "كاميرا Webots الفعلية" ? "stale" : "ready";
  text("camera-source", state ? cameraLabel : "كاميرا الذراع");
  $("turn-left").hidden = $("turn-right").hidden = stationView !== "overview";
  text("view-source", stationView === "plan" ? "مسقط عمودي · رسم من القراءات" : "مشهد ثلاثي الأبعاد · رسم من القراءات");
  text("view-detail", stationView === "plan" ? "السكة ومسار العربة نحو هدفها. اختر بوابة على المخطط."
    : "اسحب للتدوير، واستخدم + و− للتقريب. اختر بوابة من الرسم.");
  text("camera-time", liveMode ? captureLabel() : "");
  if ($("approval").open) {
    $("approval-canvas").hidden = liveMode;
    $("approval-image").hidden = !liveMode || !cameraReady;
    text("approval-source", tr(cameraLabel) + (liveMode && cameraReady ? " · " + captureLabel() : ""));
  }
  if (scheduleFetch) fetchFrame();
}
async function fetchFrame() {
  if (frameRequest || !connected || state?.engine !== "webots" || !state.cameraFrame) return;
  const key = state.runId + "/" + state.cameraFrame.sequence;
  if (state.cameraFrame.sequence <= (decodedFrame?.sequence ?? 0)) return;
  const runId = state.runId;
  frameRequest = new AbortController();
  try {
    const response = await fetch("/api/v1/camera.png?frame="+state.cameraFrame.sequence, {
      signal:AbortSignal.any([frameRequest.signal, AbortSignal.timeout(2300)])
    });
    if (!response.ok) throw new Error("camera");
    const info = {
      sequence:Number(response.headers.get("X-SAQI-Frame")) || state.cameraFrame.sequence,
      capturedAt:Number(response.headers.get("X-SAQI-Captured")) || state.cameraFrame.capturedAt,
      timeS:response.headers.has("X-SAQI-Simulation-Time")
        ? Number(response.headers.get("X-SAQI-Simulation-Time")) : state.cameraFrame.timeS
    };
    const blob = await response.blob();
    if (state.runId !== runId) return;
    const link = URL.createObjectURL(blob);
    const preview = new Image();
    preview.src = link;
    try { await preview.decode(); } catch(error) { URL.revokeObjectURL(link); throw error; }
    if (state.runId !== runId) { URL.revokeObjectURL(link); return; }
    if (frameUrl) URL.revokeObjectURL(frameUrl);
    frameUrl = link;
    $("feed").src = $("approval-image").src = frameUrl;
    frameKey = key;
    decodedFrame = info;
    cameraReady = true;
    frameFailed = false;
  } catch {
    frameFailed = true;
  } finally {
    frameRequest = null;
    if (frameKey === key || frameFailed) renderCamera(false);
  }
}

function updateControls() {
  const allowed = connected && leased && !pending && !state?.transport.resetting;
  for (const button of all("[data-control]")) button.disabled = !allowed;
  $("lease").disabled = !connected || leased;
  $("stop").disabled = !connected;
  text("lease", leased ? "التحكم موصول" : "تولّي التحكم");
  text("control-hint", !connected ? "الاتصال منقطع. الأوامر معطّلة."
    : leased ? "التحكم موصول. انقطاع الاتصال يفعّل التوقف للحماية."
    : "تولَّ التحكم من أعلى الصفحة لإرسال الأوامر.");
  if (!state) return;
  const c = state.cleaner, plot = currentPlot(), water = state.water;
  const power = state.power, manual = state.irrigationMode === "manual";
  const busy = c.phase !== "idle", job = plot?.screen.job;
  const demoActive = ["irrigate","detect","clean","reopen"].includes(state.demonstration?.phase);
  if (demoActive) {
    for (const button of all("[data-control]")) button.disabled = true;
  }
  const local = allowed && !demoActive;
  const gateReason = c.hold ? "المحطة متوقفة للحماية."
    : plot?.isolated ? "الفرع معزول بسبب الحساس أو الشبكة أو عطل في البوابة."
    : power.lowPower ? "حماية الطاقة تمنع الفتح."
    : water.state === "cutoff" ? "المصدر دون حد الاستئناف."
    : plot?.moisturePct >= plot?.stopPct ? "وصلت التربة إلى حد التوقف."
    : plot?.dailyL >= plot?.targetL ? "اكتمل هدف الماء لهذا اليوم."
    : plot?.limitPct === 0 ? "سقف فتح هذه البوابة صفر."
    : !manual ? "اختر الوضع اليدوي لتحديد مقدار الفتح." : "يطبّق المتحكم سقف الفتح وحدود الماء والرطوبة.";
  const openingBlocked = Boolean(
    c.hold || plot?.isolated || power.lowPower || water.state === "cutoff"
    || plot?.moisturePct >= plot?.stopPct || plot?.dailyL >= plot?.targetL || plot?.limitPct === 0);
  $("opening").disabled = $("position-gate").disabled = !local || !manual || openingBlocked;
  $("quick-open").disabled = !local || openingBlocked;
  $("quick-close").disabled = $("close-gate").disabled = !local;
  $("clear-override").disabled = !local || plot?.manualPct == null || Boolean(c.hold);
  $("quick-debris").disabled = !local || Boolean(c.hold);
  $("close-all").disabled = !allowed;
  $("pause").disabled = !allowed || Boolean(c.hold);
  $("speed").disabled = !allowed;
  $("resume").disabled = !local || !c.hold || power.lowPower;
  $("auto").disabled = !local || Boolean(c.hold);
  $("manual").disabled = !local;
  $("inspect").disabled = $("home").disabled = !local || busy || Boolean(c.hold) || power.lowPower;
  $("quick-dispatch").disabled = $("dispatch").disabled = !local
    || !["waiting_approval","deferred"].includes(job) || Boolean(c.hold) || power.lowPower;
  $("retry").disabled = !local || job !== "retry_required" || Boolean(c.hold) || power.lowPower;
  $("cancel-job").disabled = !local || !job || job === "retry_required";
  $("reset").disabled = !local || busy || Boolean(c.hold);
  $("start-demo").hidden = demoActive;
  $("stop-demo").hidden = !demoActive;
  $("stop-demo").disabled = !allowed;
  $("start-demo").disabled = !local || busy || Boolean(c.hold) || !plot?.limitPct || !plot?.sharePct;
  const alertJob = state.plots.find(p => p.id === approvalPlot)?.screen.job;
  $("approve").disabled = $("defer").disabled = !connected || pending || Boolean(c.hold) || power.lowPower
    || !["waiting_approval","deferred"].includes(alertJob);
  $("auto").setAttribute("aria-pressed",String(!manual));
  $("manual").setAttribute("aria-pressed",String(manual));
  $("auto-clean").checked = c.mode === "automatic";
  $("opening").max = plot?.limitPct ?? 100;
  text("gate-hint", gateReason);
  text("quick-hint", !connected ? "الاتصال منقطع. الأوامر معطّلة."
    : state.transport.resetting ? "بانتظار تأكيد إغلاق البوابات لبدء التشغيل الجديد."
    : !leased ? "تولَّ التحكم من أعلى الصفحة لإرسال الأوامر."
    : demoActive ? "العرض التلقائي قيد التشغيل."
    : openingBlocked ? gateReason
    : plot.manualPct != null ? "تجاوز يدوي للبوابة. ألغِ التجاوز من تبويب البوابات."
    : c.mode === "automatic" ? "التنظيف التلقائي مفعّل. يرسل المتحكم الذراع بعد تأكيد الانسداد."
    : "إرسال الذراع متاح بعد تأكيد الانسداد. إضافة المخلفات مدخل للمحاكاة.");
  text("robot-hint", c.hold ? "يلزم استعادة شروط الأمان وإغلاق البوابات قبل الاستئناف."
    : busy ? "الحركة اليدوية متاحة بعد انتهاء المهمة الحالية." : "المعاينة تنتقل والمشط مرفوع. التنظيف يتطلب عزل الفرع.");
  text("pause", state.transport.paused ? "تشغيل" : "إيقاف مؤقت");
  if (document.activeElement !== $("speed")) $("speed").value = String(state.transport.speed);
  $("probe").disabled = !local || !plot?.probeOk;
  $("probe-restore").disabled = !local || plot?.probeOk !== false;
  if ($("settings").open) updateTotal();
  for (const button of all("#live-alerts [data-ack]")) button.disabled = !allowed;
}

function catalog() {
  $("plots").replaceChildren(...state.plots.map(p => {
    const button = document.createElement("button");
    button.dataset.plot = p.id;
    const key = document.createElement("bdi"), label = document.createElement("span"), meta = document.createElement("span");
    key.className = "gate-key"; key.textContent = p.id;
    label.className = "gate-title"; label.textContent = tr(names[p.id]) || p.crop;
    meta.className = "gate-meta";
    const reading = document.createElement("bdi");
    reading.dir = "ltr";
    meta.append(document.createTextNode(""), reading);
    button.append(key,label,meta);
    button.addEventListener("click", () => selectPlot(p.id));
    return button;
  }));
  $("plot-select").replaceChildren(...state.plots.map(p => new Option(tr(names[p.id])+" · "+p.id,p.id)));
  $("plot-select").value = selected;
}

function gateStatus(p) {
  if (!p.probeOk) return "خلل حساس";
  if (p.isolated) return "معزولة";
  const travel = p.gateM == null ? 0 : p.targetGateM - p.gateM;
  if (Math.abs(travel) > .014) return travel > 0 ? "تفتح" : "تغلق";
  return p.measuredLps > .05 ? "تروي" : p.aperturePct > 1 ? "مفتوحة" : "مغلقة";
}
function stats(plot) {
  const pairs = [
    ["الرطوبة",unit(plot.moisturePct,"%",1)],["بدء / توقف",num(plot.startPct,0)+" / "+num(plot.stopPct,0)+" %"],
    ["وزن التوزيع",unit(plot.sharePct,"%",1)],["الحصة الفعالة",unit(plot.effectiveSharePct,"%",1)],
    ["حد الفتح",unit(plot.limitPct,"%",1)],["الفتح المقاس",unit(plot.aperturePct,"%",1)],
    ["التدفق المقاس",unit(plot.measuredLps,"L/s",2)],["التدفق المطلوب",unit(plot.requestedLps,"L/s",2)],
    ["حجم هذا التشغيل",unit(plot.sessionL,"L",1)],["حجم اليوم / الهدف",num(plot.dailyL,1)+" / "+num(plot.targetL,0)+" L"],
    ["حساس التربة",plot.probeOk?"سليم":"معطّل"],["حالة البوابة",gateStatus(plot)],
    ["حجب الشبكة",unit(plot.screen.occlusion*100,"%",0)],["فرق المنسوب",unit(plot.screen.deltaM,"m",3)]
  ];
  $("readings").replaceChildren(...pairs.map(([label,reading],i) => {
    const entry = document.createElement("div"), term = document.createElement("dt"), value = document.createElement("dd");
    term.textContent = tr(label);
    value.textContent = tr(reading);
    if (i !== 10 && i !== 11) { value.dir = "ltr"; value.className = "number"; }
    entry.append(term,value);
    return entry;
  }));
}
function openApproval(id) {
  const p = state.plots.find(item => item.id === id);
  if (!p?.screen.latched) return;
  approvalPlot = id;
  text("approval-title",say("انسداد مؤكد في البوابة ","Confirmed blockage at gate ")+id+" · "+tr(names[id]));
  renderInline("approval-evidence", [["حجب الشبكة",unit(p.screen.occlusion*100,"%",0)],
                                     ["فرق المنسوب",unit(p.screen.deltaM,"m",3)]]);
  $("approval-error").textContent = "";
  if (!$("approval").open) $("approval").showModal();
  renderCamera();
  requestDraw();
  updateControls();
}
let lastJobs = "";
function displayJobs() {
  const jobs = state.plots.filter(p => p.screen.job);
  const signature = jobs.map(p => p.id+p.screen.job).join("/");
  if (signature !== lastJobs) {
    lastJobs = signature;
    $("jobs").replaceChildren(...jobs.map(p => {
      const li = document.createElement("li");
      li.textContent = tr(names[p.id]) + " · " + p.id + " — " + tr(jobLabels[p.screen.job]);
      if (["waiting_approval","deferred"].includes(p.screen.job)) {
        const button = document.createElement("button");
        button.textContent = tr("عرض الطلب");
        button.addEventListener("click", () => openApproval(p.id));
        li.append(button);
      }
      return li;
    }));
  }
  for (const id of dismissedJobs) {
    if (!jobs.some(p => p.id === id && ["waiting_approval","deferred"].includes(p.screen.job))) dismissedJobs.delete(id);
  }
  if (approvalPlot && !jobs.some(p => p.id === approvalPlot && ["waiting_approval","deferred"].includes(p.screen.job))) $("approval").close();
  if (all("dialog[open]").length || !connected || state.cleaner.mode !== "approval") return;
  const waiting = jobs.find(p => p.screen.job === "waiting_approval" && !dismissedJobs.has(p.id));
  if (waiting) openApproval(waiting.id);
}
function displayAlerts() {
  const alerts = [];
  if (!connected) alerts.push(["bad", "الاتصال منقطع"]);
  const {water, power, cleaner} = state;
  if (cleaner.hold) alerts.push(["bad",tr(reasons[cleaner.hold]) || cleaner.hold]);
  if (water.state !== "normal") alerts.push([water.state === "cutoff" ? "bad" : "warn",
    water.state === "cutoff" ? "الري مقطوع" : "خزين منخفض"]);
  if (power.lowPower) alerts.push(["warn","حماية الطاقة"]);
  for (const p of state.plots) {
    if (!p.screen.latched && !p.motionFault && p.probeOk) continue;
    const reason = p.motionFault ? "خلل في حركة البوابة" : !p.probeOk ? "خلل حساس" : "تأكد انسداد الشبكة وعُزل الفرع";
    const label = p.id + " · " + tr(reason) + (p.screen.job ? " · " + tr(jobLabels[p.screen.job]) : "");
    alerts.push([p.screen.job === "retry_required" || p.motionFault ? "bad" : "warn",label,p.id,p.alarmAcknowledged]);
  }
  const key = JSON.stringify([language,alerts]);
  if (alertKey === key) return;
  alertKey = key;
  $("alert-count").hidden = !alerts.length;
  text("alert-count", alerts.length);
  $("live-alerts").replaceChildren(...(alerts.length ? alerts : [["ok","لا توجد تنبيهات نشطة"]]).map(
    ([level, label, plot, acknowledged]) => {
      const li = document.createElement("li");
      li.classList.add(level);
      li.textContent = tr(label);
      if (plot && !acknowledged) {
        const button = document.createElement("button");
        button.dataset.ack = plot;
        button.className = "alert-action";
        button.textContent = tr("تأكيد قراءة التنبيه");
        button.addEventListener("click", () => action("ack_alarm", {plot}, button));
        li.append(button);
      } else if (acknowledged) {
        li.append(" · " + tr("تمت قراءة التنبيه والعزل مستمر"));
      }
      return li;
    }
  ));
}
function clock(seconds) {
  return [Math.floor(seconds / 3600),Math.floor(seconds / 60)%60,Math.floor(seconds)%60].map(v=>String(v).padStart(2,"0")).join(":");
}
function render() {
  if (!state) return;
  const {water:w,power:p,cleaner:c} = state;
  text("clock",clock(state.timeS));
  text("engine",state.engine === "webots" ? "Webots متصل · مواضع مقاسة" : "محاكي مستقل · مواضع مقدّرة");
  if (!connected) text("engine",state.engine === "webots" ? "Webots غير متصل" : "المحاكي غير متصل");
  $("hold-banner").hidden = !c.hold;
  text("hold-banner",c.hold ? say("توقف للحماية · ","Safety hold · ") + (tr(reasons[c.hold]) || c.hold) : "");
  tone("connection",!connected ? "الاتصال منقطع" : state.transport.paused ? "المحاكاة متوقفة" : "قراءات مباشرة",
    !connected ? "bad" : state.transport.paused ? "warn" : "ok","status");
  tone("water-state",{normal:"طبيعي",warning:"خزين منخفض",cutoff:"الري مقطوع"}[w.state],
    w.state === "normal" ? "ok" : w.state === "warning" ? "warn" : "bad");
  tone("power-state",p.lowPower ? "حماية الطاقة" : "الطاقة متاحة",p.lowPower ? "warn" : "ok");
  const waterPct = 100*w.storageL/w.capacityL, powerPct = 100*p.batteryWh/p.capacityWh;
  text("storage",unit(w.storageL,"L",0)); text("water-pct",unit(waterPct,"%",0)); $("water-meter").value = waterPct;
  $("water-meter").low = 100*w.warnL/w.capacityL; $("water-meter").high = 100*w.recoverL/w.capacityL; $("water-meter").optimum = 100;
  text("battery",unit(p.batteryWh,"Wh",1)); text("power-pct",unit(powerPct,"%",0)); $("power-meter").value = powerPct;
  $("power-meter").low = 100*p.reserveWh/p.capacityWh; $("power-meter").high = 100*p.restartWh/p.capacityWh; $("power-meter").optimum = 100;
  renderInline("water-meta",[["وارد",unit(w.inflowLps,"L/s",1)],["سقف المخرج",unit(w.limitLps,"L/s",1)]]);
  renderInline("power-meta",[["شمسي",unit(p.solarW,"W",0)],["الحمل",unit(p.loadW,"W",0)],["الشمس",unit(p.sunRatio*100,"%",0)]]);
  text("robot-phase",phases[c.phase] || c.phase);
  text("robot-pos","X "+unit(c.xM,"m",2)+" · Z "+unit(c.zDownM,"m",2));
  text("camera-phase",phases[c.phase] || c.phase);
  $("camera-phase").dataset.phase = c.phase;
  text("camera-position","X "+unit(c.xM,"m",2)+" · Z "+unit(c.zDownM,"m",2));
  renderInline("scene-flow",[["تدفق الري",unit(state.plots.reduce((sum,p) => sum+p.measuredLps,0),"L/s",2)]]);
  const demo = state.demonstration;
  $("demo-status").dataset.phase = demo?.phase ?? "";
  text("demo-status",demo ? demo.plot + " · " + tr(demoLabels[demo.phase])
    : "يبدأ العرض عندما يكون الذراع في المحطة والبوابات جاهزة.");
  $("robot-pos").dir = "ltr";
  renderInline("robot-target",[["هدف العربة","X "+unit(c.targetXM,"m",2)],["هدف المشط","Z "+unit(c.targetZDownM,"m",2)]]);
  $("robot-progress").hidden = c.phaseProgress == null;
  $("robot-progress").value = (c.phaseProgress ?? 0)*100;
  text("robot-job",(c.active ? say("ينظّف البوابة ","Cleaning gate ")+c.active
    : c.inspectionPlot ? say("آخر هدف معاينة ","Last inspection target ")+c.inspectionPlot : tr("لا توجد مهمة نشطة"))
    + say(" · ما أُودع في الحاوية "," · Bin count ") + c.binCount);
  text("robot-queue",say("الطابور ","Queue ") + (c.queue.join(say("، ",", ")) || tr("فارغ")));
  for (const p of state.plots) {
    const button = all("#plots button").find(btn => btn.dataset.plot === p.id);
    if (!button) continue;
    button.setAttribute("aria-pressed",String(selected === p.id));
    button.lastChild.firstChild.textContent = tr(gateStatus(p)) + " · ";
    button.lastChild.lastChild.textContent = (p.probeOk ? num(p.moisturePct,0)+"%" : "—")
      + (stationView === "plan" ? " · " + num(p.measuredLps,1)+" L/s" : "");
  }
  const plot = currentPlot();
  text("detail-title",say("البوابة ","Gate ")+selected+" · "+tr(names[selected]));
  stats(plot);
  displayJobs();
  displayAlerts();
  updateControls();
  renderCamera();
  requestDraw();
}
function renderInline(id, parts) {
  const el = $(id);
  const children = [];
  parts.forEach(([label,reading],i) => {
    if (i) children.push(" · ");
    const numeric = document.createElement("bdi");
    numeric.dir = "ltr";
    numeric.textContent = reading;
    children.push(tr(label)+" ",numeric);
  });
  el.replaceChildren(...children);
}
function renderEvents() {
  const recent = events.findLast(event => event.event === "screen_verified");
  $("last-clean").hidden = !recent;
  if (recent) {
    renderInline("last-clean", [[say("آخر تنظيف مؤكد","Last verified cleaning"),recent.plot + " · " + clock(recent.timeS)]]);
  }
  $("events").replaceChildren(...events.slice(-30).map(event => {
    const el = document.createElement("li"), when = document.createElement("time");
    when.dir = "ltr";
    when.textContent = clock(event.timeS);
    let label = tr(messages[event.event]) || event.event;
    if (event.category === "operator" && event.action) label += " · "+(tr(actionLabels[event.action]) || event.action)
      +" · "+tr(event.result === "applied" ? "مقبول" : "مرفوض");
    if (event.plot) label += " · "+event.plot;
    if (event.phase) label += " · "+(tr(phases[event.phase]) || event.phase);
    if (event.demoPhase) label = tr("العرض التلقائي") + " · " + event.plot + " · " + tr(demoLabels[event.demoPhase]);
    if (event.reason) label += " · "+(tr(reasons[event.reason]) || event.reason);
    el.append(when,label);
    return el;
  }));
}

async function poll() {
  try {
    const next = await api("/snapshot");
    if (next.timeS !== state?.timeS || next.runId !== state?.runId) snapshotAt = performance.now();
    if (next.runId !== state?.runId) {
      state = next;
      if ($("approval").open) $("approval").close();
      cursor = 0; events = []; lastJobs = "-"; dismissedJobs.clear();
      $("last-clean").hidden = true;
      if (frameUrl) URL.revokeObjectURL(frameUrl);
      frameUrl = frameKey = ""; cameraReady = frameFailed = false;
      decodedFrame = null;
      catalog();
    } else state = next;
    connected = Date.now()/1000 - state.publishedAt < 2.7;
    if (!connected) leased = false;
    render();
    const history = await api("/events?after="+cursor);
    if (history.events.length) {
      cursor = history.lastSequence;
      events.push(...history.events);
      events = events.slice(-100);
      renderEvents();
    }
  } catch {
    connected = false;
    leased = false;
    if (!state) tone("connection","الاتصال منقطع","bad","status");
    render();
    updateControls();
  } finally {
    setTimeout(poll,document.hidden ? 650 : 325);
  }
}
setInterval(async () => {
  if (!connected || !wantsLease || !state) return;
  try { await takeControl(); }
  catch { leased = false; updateControls(); }
}, 1450);
updateControls();
poll();
