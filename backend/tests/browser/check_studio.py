"""Run with python -m backend.tests.browser.check_studio against local synthetic.serve.

Requires Playwright for Python and Chromium. This uses the seeded fictional
accounts, opens forms and switches records, without uploading or saving data.
"""
import os
import shutil
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from backend.synthetic.seed_accounts import PASSWORD


BASE = os.environ.get("CURAI_STUDIO_URL", "http://127.0.0.1:8000/studio/")
TOOLS = ("diagnofast", "clinscribe", "lablens", "prescription", "referrals", "discharge")


def reflow(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url


def login(page, user):
    page.locator("#email").fill(f"{user}@example.com")
    page.locator("#password").fill(PASSWORD)
    page.locator("#signInForm button[type=submit]").click()
    expect(page.locator("#who .initials")).to_be_visible(timeout=12000)
    if page.viewport_size["width"] <= 860:
        page.locator("#open-nav").click()
        expect(page.locator("#rail a").first).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator("#open-nav")).to_be_focused()
    else:
        expect(page.locator("#rail a").first).to_be_visible()


def check_scroll(page):
    """Exercise actual transform changes, both scroll directions and user overrides."""
    page.emulate_media(reduced_motion="no-preference")
    page.goto(BASE)
    page.evaluate("document.fonts.ready")
    expect(page.locator("#motion")).to_have_text("Pause motion")
    if page.viewport_size["width"] <= 840:
        page.locator(".menu").click()
        expect(page.locator("#navigation a").first).to_be_focused()
        page.keyboard.press("Escape")
        expect(page.locator(".menu")).to_be_focused()
        expect(page.locator("#navigation")).to_be_hidden()
    assert page.locator(".entry.waiting").count() > 0
    page.evaluate("scrollTo(0, 280)")
    page.wait_for_function("""() => {
        const matrix = selector => new DOMMatrix(getComputedStyle(document.querySelector(selector)).transform);
        return matrix('.crop img').m42 > 0 && matrix('.sample').m42 < 0 && matrix('.progress').a > 0;
    }""")
    for entry in page.locator(".entry").all():
        entry.evaluate("el => el.scrollIntoView({block: 'center'})")
        expect(entry.locator(".tool-card")).to_have_css("opacity", "1")
    for index in (0, 1, 2, 1, 0):
        page.locator("#scenes article").nth(index).evaluate("el => el.scrollIntoView({block: 'center'})")
        expect(page.locator("#phase")).to_have_text(f"0{index + 1} / 03")
        expect(page.locator(".slide").nth(index)).to_have_class("slide active")
    size = page.evaluate("document.body.scrollHeight")
    page.locator("#motion").click()
    assert page.evaluate("document.body.scrollHeight") == size
    page.evaluate("scrollTo(0, 280)")
    page.wait_for_function("""() => new DOMMatrix(getComputedStyle(document.querySelector('.sample')).transform).m42 === 0""")
    page.emulate_media(reduced_motion="reduce")
    expect(page.locator(".waiting")).to_have_count(0)


def check(page):
    page.goto(BASE)
    expect(page.locator(".tile")).to_have_count(6)
    expect(page.locator("#motion")).to_have_text("Play motion")
    page.locator("#motion").click()
    expect(page.locator("#motion")).to_have_text("Pause motion")
    page.locator("#scenes article").last.evaluate("el => el.scrollIntoView({block: 'center'})")
    expect(page.locator("#phase")).to_have_text("03 / 03")
    page.locator("#motion").click()
    for stage, count in [("before", 1), ("during", 2), ("after", 3), ("all", 6)]:
        page.locator(f'[data-filter="{stage}"]').click()
        expect(page.locator(".tile:visible")).to_have_count(count)
    reflow(page)
    page.locator(".tile").first.click()
    page.locator("#signUpButton").click()
    expect(page.locator("#role")).to_be_focused()
    reflow(page)
    page.locator("#signInButton").click()
    page.locator('#signInForm .password-toggle-btn').click()
    expect(page.locator("#password")).to_have_attribute("type", "text")
    page.locator('#signInForm .password-toggle-btn').click()
    login(page, "doctor07")
    expect(page.locator(".queue-layout")).to_be_visible()
    assert page.url.endswith("care.html#/diagnofast")
    page.goto(BASE + "care.html#/home")
    page.locator(".studio-find").click()
    expect(page.locator(".chart input[type=search]")).to_be_focused()
    page.locator(".patient-row").first.click()
    expect(page.locator(".record-part").first).to_be_visible()
    expect(page.locator(".wristband .facts")).to_be_visible()
    reflow(page)

    for tool in TOOLS:
        page.goto(BASE + "care.html#/" + tool)
        expect(page.locator(f'.studio-stage .instrument[data-shape="{tool}"]')).to_be_attached()
        page.locator(".studio-help summary").click()
        expect(page.locator(".studio-help li")).to_have_count(3)
        reflow(page)
        page.locator(".studio-help summary").click()
        if tool == "referrals":
            expect(page.locator("#new-referral form")).to_be_hidden()
            page.locator("#new-referral summary").click()
            expect(page.locator("#new-referral form")).to_be_visible()
        elif tool == "diagnofast":
            page.get_by_role("button", name="New interview", exact=True).click()
            expect(page.locator("input[name=patient_name]")).to_be_in_viewport()
        elif tool in ("prescription", "lablens"):
            files = page.locator("input[type=file]")
            sample = Path(__file__).resolve().parents[3] / "web/icons/curai-logo.png"
            files.set_input_files(sample)
            if tool == "prescription":
                consent = page.locator(".consent-row input")
                expect(consent).not_to_be_checked()
                consent.check()
                files.set_input_files(sample.with_name("apple-touch-icon.png"))
                expect(consent).not_to_be_checked()
                expect(page.locator(".upload-preview img").first).to_be_visible()
            page.locator(".clear-files").click()
            expect(files).to_have_value("")
            expect(page.locator(".clear-files")).to_be_hidden()
            if tool == "prescription":
                expect(page.locator(".upload-preview img")).to_have_count(0)
        reflow(page)

    page.goto(BASE + "care.html#/account")
    page.locator("#main").get_by_role("button", name="Sign out").click()
    page.wait_for_url(BASE + "index.html")
    page.goto(BASE + "login.html")
    login(page, "patient007")
    expect(page.locator("#rail a[href='#/clinscribe']")).to_have_count(0)
    expect(page.locator(".tool-link").first).to_be_visible()
    reflow(page)
    page.goto(BASE + "care.html#/discharge")
    expect(page.locator("#main h1")).to_have_text("Going home")
    reflow(page)
    assert page.request.post(BASE + "../api/auth/logout", data={}).ok


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
        for width in (1440, 390, 320):
            errors = []
            page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            check_scroll(page)
            check(page)
            assert not errors, errors
            print(f"PASS Studio at {width}px")
            page.close()
        browser.close()
