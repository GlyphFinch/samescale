"""Exercise the local production build on pinned, sanitized P3 evidence."""

import json
import os
import sys
from pathlib import Path

from browser import ROOT, studio
from playwright.sync_api import expect, sync_playwright

QA = ROOT / "docs/qa/samescale-p3-20261223"


def check(page, url, out):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda r: (
            None if r.url.startswith((url + "/", "blob:", "data:")) else errors.append("external")
        ),
    )
    page.set_default_timeout(6000)
    page.goto(url)

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def snap(name):
        page.evaluate("document.fonts.ready")
        page.evaluate("Promise.all(document.getAnimations().map(a=>a.finished))")
        page.screenshot(path=out / (name + ".png"))

    click("版本对照")
    main = page.locator("main.review")
    expect(main).to_contain_text("正式可比 0 / 2")
    expect(main.get_by_text("持续失败", exact=True)).to_have_count(4)
    expect(main.locator("article")).to_contain_text("idempotent-replay")
    snap("comparison")
    main.get_by_text("补充观察", exact=False).click()
    expect(main.get_by_text("两批四份产物", exact=False)).to_be_visible()
    main.locator("article summary").nth(1).click()
    expect(main.locator(".strip").first).to_be_visible()
    click("切换深色")
    main.evaluate("(e)=>e.scrollTop=e.scrollHeight")
    snap("receipts")
    click("切换浅色")
    main.locator(".task").first.click()
    expect(main.locator("article")).to_contain_text("evicts-lru")
    main.locator("aside summary").first.click()
    expect(main.locator("aside")).to_contain_text("0.162.1")
    click("首次对照")
    expect(main.locator(".scope")).to_contain_text("ss-p3-check-02")
    click("要求复查")
    expect(main.locator(".scope")).to_contain_text("ss-p3-review-03")
    picker = main.locator("input[type=file]")
    picker.set_input_files(QA / "batch.json")
    expect(main).to_contain_text("来源未认证 · 仅试算")
    expect(main.locator("article")).to_contain_text("包内记录失败")
    main.locator("select").select_option("contract")
    with page.expect_download() as export:
        click("导出报告")
    report = json.loads(export.value.path().read_bytes())
    assert (
        report["operator_review"] == "contract"
        and report["id"] == json.loads((QA / "batch.json").read_bytes())["id"]
    )
    assert report["eligible"] == 0 and report.get("prior_cli") is None
    assert report["source"] == "upload" and report["source_authenticated"] is False
    assert all(pair["eligibility"] == "BLOCKED" for pair in report["pairs"])
    picker.set_input_files(QA / "plan.json")
    expect(page.get_by_role("alert")).to_contain_text("实验包校验失败")
    click("两批跟踪")
    expect(main.locator(".tracking")).to_have_count(1)
    for width in (1280, 1024, 768, 390, 320):
        page.set_viewport_size(dict(width=width, height=844))
        main.evaluate("(e)=>e.scrollTop=0")
        page.evaluate("document.fonts.ready")
        assert main.evaluate("(e)=>e.scrollWidth<=e.clientWidth+1"), width
        assert main.evaluate("(e)=>e.scrollHeight>=e.clientHeight")
        if width == 390:
            snap("mobile")
        main.locator(".task").first.click()
        expect(main.locator("article")).to_contain_text("evicts-lru")
        main.locator(".task").last.click()
    click("打开工作区")
    click("跨运行发现")
    expect(page.locator(".bars button")).to_have_count(30)
    click("打开工作区")
    click("版本对照")
    expect(main.locator(".tracking")).to_have_count(1)
    assert not errors, errors
    print("PASS history, details, theme, navigation, upload, rejection, export, 5 widths")


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.mkdir(exist_ok=True, parents=True)
    with studio(None) as (origin, _), sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        print("Chromium", browser.version)
        try:
            check(browser.new_page(viewport=dict(width=1440, height=960)), origin, target)
        finally:
            browser.close()
