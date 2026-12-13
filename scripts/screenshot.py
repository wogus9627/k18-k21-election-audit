"""Render docs/index.html in a headless browser, report console errors, save screenshots.

    python scripts/screenshot.py [outdir]

Used to verify that the dashboard actually draws (no external assets, no CDN), at
desktop and phone widths. Screenshots are ordinary PNG files; nothing about the
page depends on this script.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "docs" / "index.html").resolve()
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "reports" / "shots"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as p:
        # Use a locally installed Chrome/Chromium if one is available (CHROME_PATH),
        # otherwise let Playwright find its own build.
        exe = os.environ.get("CHROME_PATH")
        browser = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        for tag, viewport in (("desktop", {"width": 1440, "height": 1000}),
                              ("mobile", {"width": 390, "height": 844})):
            ctx = browser.new_context(viewport=viewport, device_scale_factor=2 if tag == "desktop" else 3)
            page = ctx.new_page()
            page.on("console", lambda m, t=tag: errors.append(f"[{t}] console.{m.type}: {m.text}") if m.type in ("error", "warning") else None)
            page.on("pageerror", lambda e, t=tag: errors.append(f"[{t}] pageerror: {e}"))
            page.goto(PAGE.as_uri(), wait_until="load")
            page.wait_for_timeout(900)

            if tag == "desktop":
                page.screenshot(path=str(OUT / "dashboard-01-overview.png"))
                for sel, name in (("#ladder", "dashboard-02-verification-ladder"),
                                  ("#regions", "dashboard-03-regional-variation")):
                    page.locator(sel).scroll_into_view_if_needed()
                    page.wait_for_timeout(350)
                    page.screenshot(path=str(OUT / f"{name}.png"))
            else:
                page.screenshot(path=str(OUT / "dashboard-04-mobile.png"))
            ctx.close()
        browser.close()

    if errors:
        print("PAGE ERRORS / WARNINGS:")
        for e in errors:
            print(" ", e)
        return 1
    print(f"rendered without console errors -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
