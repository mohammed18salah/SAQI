"""Exercise operator shortcuts and record demonstration telemetry in a dedicated session."""

import argparse
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


def run(url, browser, output):
    page = browser.new_page(viewport={"width": 1366, "height": 768}, reduced_motion="no-preference")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)

    def snapshot():
        for attempt in range(8):
            try:
                with urlopen(url + "/api/v1/snapshot", timeout=3) as response:
                    return json.load(response)
            except HTTPError as error:
                if error.code != 503 or attempt == 7:
                    raise
                page.wait_for_timeout(80)

    def until(test, description, seconds=20):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            value = snapshot()
            if test(value):
                return value
            page.wait_for_timeout(90)
        raise AssertionError(f"{description}: {value['cleaner']} {value['demonstration']}")

    def click(selector):
        page.locator(selector).click()

    click("#lease")
    if snapshot()["cleaner"]["hold"]:
        click("[data-tab=robot]")
        click("#resume")
        until(lambda value: value["cleaner"]["phase"] == "idle", "safe recovery")

    original_run = snapshot()["runId"]
    click("[data-tab=sim]")
    click("#reset")
    click("#confirm button[value=confirm]")
    until(lambda value: value["runId"] != original_run, "fresh run")
    click('#plots button[data-plot="B"]')
    click("#injections-open")
    page.locator('[name="moisture"]').fill("5")
    page.locator('[name="storage"]').fill("90")
    click("#inputs-form button")
    click("#quick-close")
    until(lambda value: (gate := value["plots"][1])["manualPct"] == 0
          and gate["aperturePct"] < 1 and gate["measuredLps"] == 0, "quick close")
    click("#quick-open")
    until(lambda value: (gate := value["plots"][1])["manualPct"] == gate["limitPct"]
          and gate["aperturePct"] > 10 and gate["measuredLps"] > 1, "quick open")

    old = snapshot()
    old_run = old["runId"]
    engine = old["engine"]
    click("#start-demo")
    click("#confirm button[value=confirm]")
    samples, max_x, max_z, pickup = {}, 0, 0, None
    deadline = time.monotonic() + 85
    while time.monotonic() < deadline:
        value = snapshot()
        demo = value["demonstration"]
        if value["runId"] != old_run and demo:
            phase = demo["phase"]
            cleaner, gate = value["cleaner"], value["plots"][1]
            max_x = max(max_x, cleaner["xM"])
            max_z = max(max_z, cleaner["zDownM"])
            if pickup is None and cleaner["phase"] == "rake":
                pickup = {"timeS": value["timeS"], "xM": cleaner["xM"], "zDownM": cleaner["zDownM"],
                          "aperturePct": gate["aperturePct"], "flowLps": gate["measuredLps"]}
                expect(page.locator("#camera-phase")).to_have_attribute("data-phase", "rake", timeout=1600)
                page.screenshot(path=output / f"{engine}-pickup.png")
            if phase not in samples and (phase != "irrigate" or gate["measuredLps"] > 1):
                samples[phase] = {
                    "timeS": value["timeS"], "flowLps": gate["measuredLps"],
                    "aperturePct": gate["aperturePct"], "occlusion": gate["screen"]["occlusion"],
                    "isolated": gate["isolated"], "binCount": cleaner["binCount"],
                }
                if phase in ("irrigate", "clean", "complete"):
                    expect(page.locator("#demo-status")).to_have_attribute("data-phase", phase, timeout=1600)
                    page.screenshot(path=output / f"{engine}-{phase}.png")
            if phase in ("complete", "interrupted", "failed"):
                break
        page.wait_for_timeout(85)

    assert {"irrigate", "detect", "clean", "complete"} <= samples.keys(), samples
    assert samples["clean"]["isolated"] and not gate["isolated"], gate
    assert max_x > 4.95 and max_z > 1.12 and cleaner["binCount"] == 1, cleaner
    assert pickup and abs(pickup["xM"] - 5) < .035 and pickup["aperturePct"] < 1 and pickup["flowLps"] == 0, pickup
    assert gate["screen"]["occlusion"] < .19 and value["settings"] == old["settings"], value["settings"]
    assert cleaner["mode"] == value["settings"]["cleaningMode"]
    expect(page.locator("#approval")).not_to_be_visible()
    if engine == "webots":
        expect(page.locator("#feed")).to_be_visible()
        expect(page.locator("#robot-view")).not_to_be_visible()
    else:
        expect(page.locator("#robot-view")).to_be_visible()
        expect(page.locator("#feed")).not_to_be_visible()
    with urlopen(url + "/api/v1/events", timeout=3) as response:
        events = json.load(response)["events"]
    required = {"screen_latched", "debris_attached", "debris_disposed", "screen_verified"}
    assert required <= {event["event"] for event in events}, events
    assert not errors, errors
    result = {"runId": value["runId"], "engine": engine, "maxXM": max_x, "maxDepthM": max_z,
              "binCount": cleaner["binCount"], "finalOcclusion": gate["screen"]["occlusion"],
              "pickup": pickup, "phases": samples, "events": [event for event in events if event["event"] in required]}
    (output / f"{engine}-demonstration.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("output", type=Path)
    parser.add_argument("--browser", type=Path, default=Path(os.environ.get(
        "ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as driver:
        with driver.chromium.launch(executable_path=args.browser, headless=True) as browser:
            run(args.url.rstrip("/"), browser, args.output)
