"""Print the course HTML using an isolated local Edge session (optional)."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def main():
    serve = partial(Quiet, directory=ROOT)
    with ThreadingHTTPServer(("127.0.0.1",0), serve) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as runner:
                edge = Path(os.environ["ProgramFiles(x86)"])/"Microsoft/Edge/Application/msedge.exe"
                browser = runner.chromium.launch(executable_path=str(edge),headless=True,
                                                 args=["--disable-background-networking"])
                page = browser.new_page(viewport={"width":1050,"height":900})
                for name in ("SAQI-Lab-Guide.ar","SAQI-Technical-Report.en"):
                    page.goto(f"http://127.0.0.1:{server.server_port}/course/{name}.html",wait_until="networkidle")
                    page.evaluate("document.fonts.ready")
                    assert page.locator("img").evaluate_all("(images) => images.every(i => i.naturalWidth > 0)")
                    page.pdf(path=str(ROOT/"course"/f"{name}.pdf"),print_background=True,prefer_css_page_size=True)
                    print(f"Printed {name}.pdf")
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()

