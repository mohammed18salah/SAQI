"""End-to-end browser checks against a dedicated Webots run (optional Playwright)."""

import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from saqi.config import ROOT


def check_dashboard(url, browser, output):
    from playwright.sync_api import expect
    page = browser.new_page(viewport={"width": 1366, "height": 768}, device_scale_factor=1)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.goto(url)
    expect(page.locator("#engine")).to_contain_text("مواضع مقاسة", timeout=12000)
    page.evaluate("document.fonts.ready")

    def snap():
        with urlopen(url + "/api/v1/snapshot", timeout=4) as response:
            return json.load(response)

    def until(test, description, timeout=32):
        deadline = time.monotonic() + timeout
        state = None
        while time.monotonic() < deadline:
            try:
                state = snap()
            except HTTPError as error:
                if error.code != 503:
                    raise
            else:
                if test(state):
                    return state
            time.sleep(.15)
        raise AssertionError(f"{description}: {state['cleaner'] if state else 'no snapshot'}")

    def click(selector):
        page.locator(selector).click(timeout=10000)

    def shot(name):
        page.screenshot(path=str(output / name), animations="disabled")

    def layout(width, height, mobile=False):
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_function("(w) => innerWidth === w", arg=width)
        sizes = page.evaluate("""() => ({
            scroll: document.documentElement.scrollWidth, width: innerWidth,
            rtl: getComputedStyle(document.body).direction,
            arabic: document.fonts.check('400 15px Saqi', 'المحطّة'),
            fonts: [...document.fonts].map(f => f.status),
            target: document.querySelector('#pause').getBoundingClientRect().height,
            clock: getComputedStyle(document.querySelector('#clock')).direction
        })""")
        assert sizes["scroll"] == sizes["width"] == width and sizes["rtl"] == "rtl" and sizes["clock"] == "ltr", sizes
        assert sizes["arabic"] and sizes["target"] >= 44 and "loaded" in sizes["fonts"], sizes
        page.evaluate("window.scrollTo(0, 550)")
        assert page.locator(".stage").evaluate("(element) => Math.abs(element.getBoundingClientRect().top) < 16")
        expect(page.locator("#world")).to_be_in_viewport()
        expect(page.locator("#camera-view")).to_be_in_viewport()
        page.evaluate("window.scrollTo(0, 0)")
        print(f"PASS {width}x{height} RTL, LTR clock, loaded Arabic font, 44px control and no overflow", flush=True)
        if mobile:
            shot("mobile-390x844.png")

    layout(1366, 768)
    layout(1920, 1080)
    layout(390, 844, mobile=True)
    page.set_viewport_size({"width":1366,"height":768})
    click("#language")
    expect(page.locator("html")).to_have_attribute("lang","en")
    expect(page.locator("html")).to_have_attribute("dir","ltr")
    expect(page.locator("h1")).to_have_text("Irrigation control room")
    expect(page.locator("#connection")).to_have_text("Live telemetry")
    expect(page.locator("#plots button[data-plot=A]")).to_contain_text("Palms")
    shot("07-english.png")
    click("#language")
    expect(page.locator("html")).to_have_attribute("dir","rtl")
    expect(page.locator("h1")).to_have_text("غرفة تشغيل الري")
    print("PASS English LTR and Arabic RTL switch on live telemetry", flush=True)
    mobile = browser.new_context(viewport={"width":390,"height":844}, has_touch=True, is_mobile=True)
    phone = mobile.new_page()
    phone.goto(url)
    phone.locator("#plots button[data-plot=B]").tap()
    expect(phone.locator("#plot-select")).to_have_value("B")
    phone.locator("[data-view=plan]").tap()
    expect(phone.locator("#view-source")).to_contain_text("مسقط عمودي")
    mobile.close()
    print("PASS mobile touch selection and view change", flush=True)
    page.set_viewport_size({"width":1366,"height":768})
    click("#lease")
    expect(page.locator("#lease")).to_contain_text("موصول")
    if snap()["cleaner"]["hold"] == "operator_link_lost":
        click("[data-tab=robot]")
        click("#resume")
        until(lambda s:s["cleaner"]["phase"] == "idle","startup link recovery")
    for _ in range(25):
        if page.locator("#world").evaluate("(element) => document.activeElement === element"):
            break
        page.keyboard.press("Tab")
    assert page.locator("#world").evaluate("(element) => element.matches(':focus-visible')"), "canvas keyboard focus"
    starting = page.locator("#world").evaluate("(element) => element.toDataURL()")
    page.keyboard.press("ArrowRight")
    page.wait_for_function("(image) => document.querySelector('#world').toDataURL() !== image", arg=starting)
    click("#reset-view")
    shot("01-3d-webots-data.png")
    click("[data-view=plan]")
    click("#plots button[data-plot=D]")
    expect(page.locator("#plot-select")).to_have_value("D")
    xy = page.locator("#world").evaluate("""c => {
       const w=c.clientWidth,h=c.clientHeight,s=Math.min(w/16,h/12);
       return [w/2+(8-5.75)*s,h*.53+(2.15-2)*s]
    }""")
    page.locator("#world").click(position={"x":xy[0],"y":xy[1]})
    expect(page.locator("#plot-select")).to_have_value("C")
    shot("02-overhead-webots-data.png")
    print("PASS shared selection, keyboard rotation, reset view and direct map selection", flush=True)

    click("#pause")
    frozen = until(lambda s:s["transport"]["paused"],"pause")["tick"]
    time.sleep(.8)
    assert snap()["tick"] == frozen, "controller clock moved while paused"
    page.locator("#speed").select_option("2")
    until(lambda s:s["transport"]["speed"] == 2,"speed selection while paused")
    assert snap()["tick"] == frozen
    click("#pause")
    start = until(lambda s:not s["transport"]["paused"],"resume")["timeS"]
    started = time.monotonic()
    time.sleep(1.6)
    elapsed = time.monotonic() - started
    sim = snap()["timeS"] - start
    assert 1.15 < sim/elapsed < 2.80, (sim, elapsed)
    print(f"PASS real clock pause/resume and 2x speed ({sim/elapsed:.2f}x measured)", flush=True)

    click("[data-tab=robot]")
    if page.locator("#auto-clean").is_checked():
        click("#auto-clean")
    until(lambda s:s["cleaner"]["mode"] == "approval","manual approval mode")
    expect(page.locator("#auto-clean")).not_to_be_checked()
    expect(page.locator("#auto")).to_have_attribute("aria-pressed","true")
    click("[data-view=camera]")

    frames = {}
    for key, target in [("B",5),("D",11)]:
        click("#plots button[data-plot="+key+"]")
        click("#inspect")
        at = until(lambda s:s["cameraFrame"] and s["cameraFrame"]["active"] == key and
                   abs(s["cameraFrame"]["xM"] - target) < .04 and s["cleaner"]["phase"] == "idle",
                   f"camera and measured feedback at {key}")
        expect(page.locator("#feed")).to_be_visible(timeout=8000)
        expect(page.locator("#camera-source")).to_contain_text("الفعلية", timeout=8000)
        with urlopen(url + "/api/v1/camera.png") as response:
            png = response.read()
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        frames[key] = hashlib.sha256(png).hexdigest()
        (output / f"camera-{key}-raw.png").write_bytes(png)
        shot(f"03-live-camera-{key}.png")
        print(f"PASS live camera {key}: X={at['cameraFrame']['xM']:.3f} m · {frames[key][:16]}", flush=True)
    assert frames["B"] != frames["D"]
    click("#home")
    until(lambda s:s["cleaner"]["phase"] == "idle" and abs(s["cleaner"]["xM"]) < .04,"home")
    click("[data-tab=sim]")
    page.locator("#scenario").select_option("low_water")
    click("#preset")
    until(lambda s:s["water"]["state"] == "cutoff" and sum(p["measuredLps"] for p in s["plots"]) == 0,"low water")
    expect(page.locator("#water-state")).to_have_text("الري مقطوع")
    click("[data-view=overview]")
    shot("05-low-water.png")
    page.locator("#scenario").select_option("normal")
    click("#preset")
    until(lambda s:s["water"]["state"] == "normal","water recovery")
    print("PASS low water preset, cutoff, zero delivery and recovery", flush=True)

    click("#plots button[data-plot=B]")
    click("#injections-open")
    click("#block")
    expect(page.locator("#approval")).to_be_visible(timeout=12000)
    expect(page.locator("#approval-title")).to_contain_text("B")
    expect(page.locator("#approval-image")).to_be_visible(timeout=8000)
    shot("04-approval.png")
    click("#defer")
    until(lambda s:s["plots"][1]["screen"]["job"] == "deferred" and s["plots"][1]["isolated"],"deferred and isolated")
    click("#jobs button")
    click("#approve")
    until(lambda s:s["cleaner"]["active"] == "B","job dispatch")
    until(lambda s:s["cleaner"]["binCount"] >= 1 and not s["plots"][1]["screen"]["latched"],"completed cleaning")
    expect(page.locator("#events")).to_contain_text("نجح فحص الشبكة",timeout=7000)
    expect(page.locator("#robot-phase")).to_have_text("بانتظار مهمة")
    expect(page.locator("#robot-job")).to_contain_text("الحاوية 1")
    click("[data-view=plan]")
    page.locator("#events").evaluate("(el) => {el.scrollTop = el.scrollHeight}")
    page.locator("#events-title").scroll_into_view_if_needed()
    shot("06-cleaning-verified.png")
    print("PASS approval dialog, defer, dispatch, disposal and verification", flush=True)

    click("#plots button[data-plot=C]")
    click("#injections-open")
    page.locator("#inputs-form input[name=moisture]").fill("20")
    page.locator("#inputs-form input[name=sun]").fill("61")
    page.locator("#inputs-form input[name=inflow]").fill("8")
    page.locator("#inputs-form button").click()
    until(lambda s:s["plots"][2]["moisturePct"] < 25 and s["power"]["sunRatio"] == .61
          and s["water"]["inflowLps"] == 8,"live injected input batch")
    click("[data-tab=gate]")
    click("#manual")
    until(lambda s:s["irrigationMode"]=="manual","manual irrigation")
    page.locator("#opening").fill("42")
    click("#position-gate")
    until(lambda s:s["plots"][2]["aperturePct"] > 38 and s["plots"][2]["measuredLps"] > 0,"measured manual gate")
    click("#close-gate")
    until(lambda s:s["plots"][2]["aperturePct"] < 1,"single gate close")
    click("#close-all")
    until(lambda s:all(p["aperturePct"] < 1 for p in s["plots"]),"all gates close")
    click("#auto")
    page.locator("#confirm button[value=confirm]").click()
    until(lambda s:s["irrigationMode"]=="automatic","confirmed automatic irrigation")
    print("PASS live input changes, measured manual opening, individual/all close and confirmed automatic", flush=True)

    click("[data-tab=sim]")
    click("#injections-open")
    click("#probe")
    until(lambda s:not s["plots"][2]["probeOk"] and s["plots"][2]["isolated"],"probe failure")
    click("#injections-open")
    click("#probe-restore")
    until(lambda s:s["plots"][2]["probeOk"],"probe recovery")
    page.locator("#scenario").select_option("low_battery")
    click("#preset")
    until(lambda s:s["power"]["lowPower"] and s["power"]["sunRatio"] == 0,"battery protection")
    page.locator("#scenario").select_option("normal")
    click("#preset")
    until(lambda s:not s["power"]["lowPower"],"battery recovery")
    print("PASS probe failure/recovery and battery protection/recovery", flush=True)

    click("#plots button[data-plot=D]")
    click("#injections-open")
    click("#jam")
    expect(page.locator("#approval-title")).to_contain_text("D",timeout=12000)
    click("#approve")
    until(lambda s:s["plots"][3]["screen"]["job"]=="retry_required" and s["plots"][3]["isolated"],"persistent jam")
    click("#injections-open")
    click("#clear-debris")
    click("[data-tab=robot]")
    click("#retry")
    until(lambda s:not s["plots"][3]["screen"]["latched"],"supervised retry clears screen")
    click("#auto-clean")
    until(lambda s:s["cleaner"]["mode"]=="automatic","automatic cleaning")
    expect(page.locator("#auto-clean")).to_be_checked()
    print("PASS persistent jam stays isolated and supervised retry clears it", flush=True)

    click("#settings-open")
    shares = page.locator('input[name="A.sharePct"]')
    original = shares.input_value()
    shares.fill(str(float(original) - 1))
    expect(page.locator("#save-settings")).to_be_disabled()
    page.locator('input[name="B.sharePct"]').fill(str(float(snap()["settings"]["plots"]["B"]["sharePct"]) + 1))
    page.locator('input[name="A.startPct"]').fill("35")
    click("#save-settings")
    until(lambda s:s["settings"]["plots"]["A"]["startPct"] == 35,"settings apply")
    click("#stop")
    until(lambda s:s["cleaner"]["hold"] == "emergency" and all(p["aperturePct"] < 1 for p in s["plots"]),
          "emergency closes all measured gates")
    click("#resume")
    until(lambda s:s["cleaner"]["hold"] is None and s["cleaner"]["phase"] == "idle","emergency recovery")
    print("PASS dashboard emergency stop and measured closure before recovery", flush=True)
    assert not errors, errors
    print("PASS zero browser console or page errors through live scenarios", flush=True)

    click("[data-view=camera]")
    expect(page.locator("#feed")).to_be_visible()
    page.route("**/api/v1/camera.png?*", lambda route:route.abort())
    expect(page.locator("#camera-source")).to_have_text("صورة قديمة",timeout=6000)
    expect(page.locator("#world")).to_be_visible()
    page.unroute("**/api/v1/camera.png?*")
    expect(page.locator("#camera-source")).to_contain_text("الفعلية",timeout=8000)
    page.context.set_offline(True)
    expect(page.locator("#connection")).to_have_text("الاتصال منقطع",timeout=6000)
    expect(page.locator("#camera-source")).to_have_text("الكاميرا غير متصلة")
    until(lambda s:s["cleaner"]["hold"]=="operator_link_lost","operator lease expires",timeout=12)
    page.context.set_offline(False)
    expect(page.locator("#connection")).to_have_text("قراءات مباشرة",timeout=8000)
    expect(page.locator("#hold-banner")).to_contain_text("انقطع اتصال",timeout=8000)
    click("#resume")
    until(lambda s:s["cleaner"]["phase"]=="idle" and not s["cleaner"]["hold"],"explicit recovery")
    print("PASS camera outage, connection loss, safe hold and explicit recovery", flush=True)

    old_run = snap()["runId"]
    click("[data-tab=sim]")
    click("#reset")
    page.locator("#confirm button[value=confirm]").click()
    until(lambda s:s["runId"]!=old_run and s["timeS"]<6,"archived run reset")
    page.reload()
    expect(page.locator("#engine")).to_contain_text("مواضع مقاسة")
    click("#settings-open")
    expect(page.locator('input[name="A.startPct"]')).to_have_value("35")
    page.locator("#settings [data-dismiss]").click()
    print("PASS atomic share validation, archived reset and persisted settings after reload", flush=True)
    page.close()
    print("PASS captured dashboard evidence in", output, flush=True)


if __name__ == "__main__":
    from playwright.sync_api import sync_playwright
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8775")
    parser.add_argument("--browser", type=Path, default=Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
                        / "Microsoft/Edge/Application/msedge.exe")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/screenshots")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=str(args.browser), headless=True,
                                         args=["--disable-background-networking"])
        try:
            check_dashboard(args.url.rstrip("/"), browser, args.output)
        finally:
            browser.close()

