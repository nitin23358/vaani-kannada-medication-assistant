"""Exercise the running local workbench with Playwright (optional QA dependency)."""
import argparse
import io
import secrets
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:5173")
    parser.add_argument("--browser", help="Optional local Chromium executable")
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--report",type=Path,help="Local scanned PDF for an isolated upload/review check; its text is never submitted.")
    options = parser.parse_args()
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=options.browser,
            args=["--autoplay-policy=user-gesture-required"])
        page = browser.new_page(viewport={"width":1360,"height":950})
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(options.url)
        email = f"browser-{secrets.token_hex(8)}@example.test"
        password = secrets.token_urlsafe(18)
        page.get_by_role("link",name="Create account").click()
        page.get_by_label("Your name").fill("Demo Reviewer")
        page.get_by_label("Email address").fill(email)
        page.get_by_label("Password",exact=True).fill(password)
        page.get_by_role("button",name="Create account",exact=True).click()
        run = page.get_by_role("button", name="Process instruction")
        expect(run).to_have_count(0)
        page.get_by_role("button",name="My profile").click()
        page.get_by_label("Display name").fill("Kannada Reviewer")
        page.get_by_label("Slow · 0.85×",exact=True).check()
        page.get_by_role("button",name="Save profile").click()
        expect(page.get_by_role("status")).to_contain_text("Changes saved")
        page.get_by_role("button",name="Prescription assistant").click()
        def start_playback(player):
            player.get_by_role("button", name="Play audio", exact=False).click()
            expect(player.get_by_role("button", name="Pause audio", exact=False)).to_be_visible()
            page.wait_for_function("""() => {
                const audio = document.querySelector('audio');
                return audio && audio.currentTime > 0.15 && !audio.paused && !audio.muted;
            }""")
            recording = player.locator("audio")
            duration = recording.evaluate("audio => audio.duration")
            player.get_by_role("button", name="Pause audio", exact=False).click()
            return duration

        if options.report:
            page.set_viewport_size({"width":390,"height":844})
            page.locator("input[type=file]").set_input_files(options.report)
            rows = page.locator(".medicine-entry")
            expect(rows.first).to_be_visible(timeout=90000)
            expect(rows).to_have_count(3)
            expect(rows.locator(".medicine-summary[lang=kn]")).to_have_count(3)
            expect(rows.locator(".medicine-review[lang=kn]")).to_have_count(3)
            expect(rows.first.locator(".medicine-summary")).to_be_visible()
            expect(rows.first.locator("details")).not_to_have_attribute("open", "")
            expect(rows.first.get_by_text("Original and English")).to_be_visible()
            assert page.locator("audio").count() == 0
            audio_endpoint = "**/api/prescription-scan-audio"
            page.route(audio_endpoint, lambda route: route.fulfill(status=403, json={"detail":"Expired"}), times=1)
            rows.first.get_by_role("button", name="Listen in Kannada", exact=False).click()
            rows.first.get_by_role("button", name="Read prescription again").click()
            expect(rows).to_have_count(3, timeout=90000)
            for index, row in enumerate(rows.all()):
                if index == 0:
                    page.route(audio_endpoint, lambda route: route.fulfill(status=503, json={"detail":"Unavailable"}), times=1)
                row.get_by_role("button", name="Listen in Kannada", exact=False).click()
                if index == 0:
                    row.get_by_role("button", name="Retry audio").click()
                expect(row.locator("audio")).to_be_visible(timeout=90000)
                assert start_playback(row) > 0
                row.get_by_role("button", name="Close audio", exact=False).click()
            print("Played all three Kannada recordings on a mobile viewport with autoplay blocked",flush=True)
            expect(page.get_by_label("Review one complete instruction")).to_have_count(0)
            page.get_by_role("button",name="View original page 1").click()
            expect(page.get_by_role("dialog")).to_be_visible()
            page.get_by_role("button",name="Close",exact=True).click()
            expect(run).to_have_count(0)
            assert page.request.get(options.url + "/api/history").json()["items"] == []
            page.get_by_role("button",name="Remove file").click()
            page.get_by_role("button",name="My prescriptions",exact=True).click()
            expect(rows).to_have_count(3)
            expect(rows.locator(".medicine-summary[lang=kn]")).to_have_count(3)
            saved = rows.first
            saved.get_by_role("button",name="Listen in Kannada",exact=False).click()
            expect(saved.locator("audio")).to_be_visible(timeout=90000)
            assert start_playback(saved) > 0
            page.get_by_role("button",name="Prescription assistant",exact=True).click()
            print("All three cards reopened from My prescriptions and saved audio played",flush=True)
            page.set_viewport_size({"width":1360,"height":950})
        source = "Take 1 tablet twice daily after food for 5 days"
        image = Image.new("RGB",(1200,250),"white")
        font = ImageFont.truetype("arial.ttf",37) if Path("C:/Windows/Fonts/arial.ttf").exists() else ImageFont.load_default(size=37)
        ImageDraw.Draw(image).text((30,75),source,font=font,fill="black")
        encoded = io.BytesIO()
        image.save(encoded,format="PNG")
        page.locator("input[type=file]").set_input_files({"name":"sample.png","mimeType":"image/png","buffer":encoded.getvalue()})
        expect(page.locator(".medicine-entry").first).to_be_visible(timeout=90000)
        page.get_by_role("button",name="Remove file").click()
        pdf = io.BytesIO()
        image.save(pdf,format="PDF",save_all=True,append_images=[image.copy()])
        page.locator("input[type=file]").set_input_files({"name":"two-pages.pdf","mimeType":"application/pdf","buffer":pdf.getvalue()})
        expect(page.get_by_role("button",name="View original page 2")).to_be_visible(timeout=90000)
        expect(page.locator(".medicine-entry")).to_have_count(2)
        page.get_by_role("button",name="Remove file").click()
        page.locator("input[type=file]").set_input_files({"name":"prescription.txt","mimeType":"text/plain",
            "buffer":(source+"\nAzithromycin 500mg OD AC x 3d").encode()})
        expect(page.locator(".medicine-summary[lang=kn]")).to_have_count(2)
        expect(run).to_have_count(0)
        page.get_by_role("button",name="My prescriptions",exact=True).click()
        page.get_by_role("button",name="Prescription assistant",exact=True).click()
        if options.screenshot:
            page.screenshot(path=str(options.screenshot))
        page.get_by_role("button", name="I checked this entry",exact=False).first.click()
        audio = page.locator("audio").first
        expect(audio).to_be_visible(timeout=90000)
        duration = start_playback(page.get_by_role("region", name="Kannada instruction output"))
        assert duration > 0
        assert audio.evaluate("a => a.playbackRate") == 0.85
        old_audio = audio.get_attribute("src")
        def check_listening_controls():
            speed = page.get_by_role("combobox",name="Speed",exact=False)
            expect(speed).to_have_value("0.85")
            speed.select_option("0.7")
            with page.expect_response(lambda r: r.url.endswith(old_audio)) as replay:
                page.get_by_role("button",name="Replay",exact=False).click()
            assert replay.value.ok
            page.wait_for_function("document.querySelector('audio')?.currentTime > 0")
            assert audio.evaluate("a => !a.paused && a.preservesPitch && a.playbackRate === 0.7")
            audio.evaluate("a => a.pause()")
        check_listening_controls()
        page.get_by_role("button",name="My prescriptions",exact=True).click()
        page.get_by_role("button",name=source,exact=False).click()
        check_listening_controls()
        page.get_by_role("button",name="Prescription assistant",exact=True).click()
        page.get_by_role("button",name="Type or paste").click()
        page.get_by_label("Medication instruction",exact=True).fill(source)
        page.get_by_text("Research controls",exact=True).click()
        page.get_by_role("switch").click()
        expect(page.locator("audio")).to_have_count(0)
        run.click()
        expect(page.get_by_text("Safety Check Failed — Ask your pharmacist.",exact=True)).to_be_visible()
        expect(page.get_by_text("Frequency mismatch:",exact=False).first).to_be_visible()
        assert page.request.get(options.url + old_audio).status in (404, 409, 423)
        page.get_by_role("button",name="My prescriptions",exact=True).click()
        page.get_by_role("button",name=source,exact=False).filter(has_text="Needs review").click()
        expect(page.get_by_text("FHIR DetectedIssue",exact=True)).not_to_be_visible()
        page.get_by_text("Technical details",exact=True).click()
        expect(page.get_by_text("FHIR DetectedIssue",exact=True)).to_be_visible()
        page.get_by_role("button",name="Clinical notes",exact=True).click()
        use = page.get_by_role("button",name="Use line").first
        expect(use).to_be_visible(timeout=30000)
        use.click()
        assert page.get_by_role("textbox").input_value() != "Take 1 tablet twice daily after food for 5 days"
        page.get_by_role("button",name="H2 benchmark",exact=True).click()
        page.get_by_role("button",name="Run benchmark").click()
        expect(page.get_by_role("heading",name="Results by error type")).to_be_visible(timeout=60000)
        page.set_viewport_size({"width":375,"height":812})
        for tab in ("Prescription assistant","Clinical notes","My prescriptions","H2 benchmark","My profile"):
            page.get_by_role("button",name=tab,exact=True).click()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), tab
        page.get_by_role("button",name="Sign out").click()
        expect(page.get_by_role("heading",name="Welcome back")).to_be_visible()
        assert page.request.get(options.url + "/api/history").status == 401
        page.get_by_label("Email address").fill(email)
        page.get_by_label("Password",exact=True).fill(password)
        page.get_by_role("button",name="Sign in",exact=True).click()
        page.get_by_role("button",name="My prescriptions",exact=True).click()
        expect(page.get_by_role("button",name="Prescription · 2 medicines",exact=False).first).to_be_visible()
        page.get_by_role("button",name=source,exact=False).filter(has_text="Needs review").click()
        expect(page.get_by_text("This instruction needs pharmacist review.")).to_be_visible()
        assert not errors, errors
        print(f"PASS: Account signup, photo OCR, review, Kannada audio ({duration:.2f}s), error blocking, "
              "revocation, history after sign-in, corpus, benchmark and mobile navigation.")
        browser.close()


if __name__ == "__main__":
    main()
