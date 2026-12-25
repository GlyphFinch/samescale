"""Exercise the production build using a disposable Studio home."""

import argparse
import os
from pathlib import Path

from browser import studio
from playwright.sync_api import expect, sync_playwright


def check(page, url, token, out, real):
    errors = []
    page.on("pageerror", lambda _: errors.append("page"))
    page.on(
        "request",
        lambda r: (
            None if r.url.startswith((url + "/", "blob:", "data:")) else errors.append("external")
        ),
    )
    page.set_default_timeout(6000)
    page.goto(url)

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def click(name):
        button(name).click()

    def snap(name):
        page.evaluate("document.fonts.ready")
        page.screenshot(path=out / (name + ".png"))

    click("跨运行发现")
    expect(page.locator(".bars button")).to_have_count(30)
    expect(page.locator("article")).to_have_count(2)
    snap("discovery")
    page.locator("article .link").first.click()
    expect(page.locator("main")).to_contain_text("12 / 14")
    click("返回发现")
    page.locator(".filters button").nth(2).click()
    expect(page.locator("article")).to_have_count(8)
    button("复核").first.click()
    click("选为未判控制")
    expect(button("未判控制")).to_be_visible()
    page.locator(".filters button").first.click()
    page.locator("article .outline").first.click()
    click("驳回")
    click("已驳回")
    page.get_by_label("复核分类").select_option("reporting")
    click("确认命中")
    expect(button("已确认")).to_be_visible()
    click("复核")
    click("确认命中")
    expect(button("已确认")).to_have_count(2)
    page.locator(".filters button").nth(1).click()
    expect(page.locator("article")).to_have_count(20)
    page.locator("article .outline").first.click()
    click("选为对照")
    expect(button("已选对照")).to_be_visible()
    page.get_by_label("评测集分类").select_option("reporting")
    click("生成草案")
    expect(page.locator("dialog")).to_contain_text("3 例")
    page.keyboard.press("Escape")
    page.get_by_label("评测集分类").select_option("")
    click("生成草案")
    expect(page.locator("dialog")).to_contain_text("4 例")
    click("确认冻结")
    expect(button("下载完整集")).to_be_visible()
    snap("frozen")
    for title, filename in [("下载完整集", "suite.json"), ("仅导出输入", "inputs.json")]:
        with page.expect_download() as dl:
            click(title)
        dl.value.save_as(out / filename)
    assert "expected" not in (out / "inputs.json").read_text()
    page.keyboard.press("Escape")
    page.locator(".issue").last.click()
    expect(page.locator("dialog")).to_contain_text("4 例")
    page.keyboard.press("Escape")
    click("切换深色")
    page.locator(".filters button").first.click()
    for w in [1280, 1024, 768, 390, 320]:
        page.set_viewport_size(dict(width=w, height=844))
        assert page.locator("main").evaluate("m=>m.scrollWidth<=m.clientWidth+1"), w
        if w == 390:
            snap("mobile")
            page.get_by_label("打开冻结评测集").select_option(index=1)
            expect(button("下载完整集")).to_be_visible()
            page.keyboard.press("Escape")
    page.set_viewport_size(dict(width=1440, height=960))
    click("切换浅色")
    print("PASS archive, evidence, rejection, split, merge, freeze, export, reopen, responsive")
    click("解锁报告库")
    page.locator("dialog input").fill(token)
    click("解锁")
    for i in range(2 if real else 1):
        if i:
            click("导入轨迹")
        page.locator("dialog button.outline").nth(i).click()
        click("保存")
        click("批准并保存")
        expect(button("删除报告")).to_be_visible()
    click("跨运行发现")
    click("报告库")
    expect(page.locator("article")).to_have_count(2 if real else 1)
    if real:
        expect(page.locator(".legend")).to_contain_text("5 次信号")
        expect(page.locator("main")).to_contain_text("1 次恢复")
        snap("private")
        click("L6")
        expect(page.locator("main")).to_contain_text("命令已恢复")
        click("返回发现")
    for _ in range(2 if real else 1):
        button("复核").first.click()
        click("确认命中")
        expect(page.locator("dialog")).to_have_count(0)
    click("生成草案")
    expect(page.locator("dialog")).to_contain_text("合成控制")
    click("确认冻结")
    expect(button("下载完整集")).to_be_visible()
    page.keyboard.press("Escape")
    click("锁定并清空预览")
    expect(button("解锁报告库")).to_be_visible()
    assert not errors, errors
    print(
        "PASS private approval, freeze and lock, no external page requests",
        "with real exec" if real else "without real exec",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--p1-exec", type=Path)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    with studio(args.p1_exec) as (origin, secret), sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        print("Chromium", browser.version)
        try:
            check(
                browser.new_page(viewport=dict(width=1440, height=960)),
                origin,
                secret,
                args.output,
                args.p1_exec,
            )
        finally:
            browser.close()
