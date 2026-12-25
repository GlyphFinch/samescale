"""Run against a disposable Studio instance, never a user's library."""

import argparse
import hashlib
import json
import os
import secrets
import socket
import subprocess
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
LECTURE = ROOT / "docs/evidence/l1-a-candidate-real-20260921"


@contextmanager
def studio(run):
    with tempfile.TemporaryDirectory() as folder:
        name = Path(folder)
        sources = [
            dict(
                path=str(LECTURE / "normalized-trace.json"),
                format="normalized",
                kind="declared_real",
                manifest=str(LECTURE / "manifest.json"),
                episode=str(LECTURE / "episode.json"),
            )
        ]
        if run:
            sources.append(dict(path=str(run.absolute()), kind="declared_real"))
        config = name / "policy"
        config.write_text(json.dumps(dict(version=1, sources=sources)))
        key = secrets.token_hex(24)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        proc = subprocess.Popen(
            [str(ROOT / "samescale"), "--port", str(port)],
            cwd=ROOT,
            env=dict(
                os.environ,
                SAMESCALE_POLICY=str(config),
                SAMESCALE_TOKEN=key,
                SAMESCALE_HOME=str(name / "home"),
            ),
        )
        try:
            for _ in range(600):
                assert proc.poll() is None
                try:
                    with urllib.request.urlopen(url, timeout=1) as resp:
                        assert resp.status == 200
                    break
                except OSError:
                    time.sleep(0.2)
            else:
                raise RuntimeError("startup deadline")
            yield url, key
        finally:
            proc.terminate()
            proc.wait(timeout=12)


def execute(page, url, key, out, run):
    page.set_default_timeout(5000)
    errors = []
    external = []
    page.on("pageerror", lambda _: errors.append("page"))
    page.on(
        "console",
        lambda m: (
            errors.append("console")
            if m.type == "error" and "status of 422" not in m.text and "status of 401" not in m.text
            else None
        ),
    )
    page.on(
        "request",
        lambda r: (
            external.append(1) if not r.url.startswith((url + "/", "blob:", "data:")) else None
        ),
    )
    page.goto(url)

    def button(title):
        return page.get_by_role("button", name=title, exact=True)

    def click(title):
        button(title).click()

    def idle():
        page.locator(".shell[aria-busy=false]").wait_for()

    def selected(line):
        expect(page.locator(".title code")).to_have_text(line)

    def resize(width, height=960):
        page.set_viewport_size(dict(width=width, height=height))
        page.wait_for_timeout(120)
        assert page.evaluate("""()=>[document.documentElement,...document.querySelectorAll(
          '.shell,.workspace,.top,main,.activity,.bar,.body,.tabs,.split,.log,.entry,.inspector,dialog'
        )].every(e=>e.scrollWidth<=e.clientWidth+1)"""), width

    def shot(name):
        page.mouse.move(2, 2)
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(220)
        page.screenshot(path=out / (name + ".png"))

    def file(data):
        click("导入轨迹")
        page.locator("input[type=file]").set_input_files(
            dict(name="trial.jsonl", mimeType="application/json", buffer=data)
        )
        idle()

    def login():
        page.locator("input[type=password]").fill(key)
        click("解锁")
        idle()

    selected("#46")
    shot("after-subtitle-1440")
    visible = page.locator(".entry").evaluate_all("""rows=>rows.filter(r=>{
      const rect=r.getBoundingClientRect(),v=r.closest('.viewport').getBoundingClientRect()
      return rect.top>=v.top&&rect.bottom<=v.bottom
    }).length""")
    assert visible >= 9
    page.keyboard.press("Tab")
    expect(button("跳至诊断区")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("main")).to_be_focused()
    slider = page.get_by_role("separator")
    slider.press("ArrowRight")
    expect(slider).to_have_attribute("aria-valuenow", "59")
    box = slider.bounding_box()
    page.mouse.move(box["x"] + 5, box["y"] + 10)
    page.mouse.down()
    page.mouse.move(box["x"] - 110, box["y"] + 10, steps=6)
    page.mouse.up()
    assert int(slider.get_attribute("aria-valuenow")) < 57
    slider.dblclick()
    expect(slider).to_have_attribute("aria-valuenow", "57")
    page.locator(".failures button").nth(2).click()
    selected("#49")
    expect(page.locator(".paired")).to_have_id("event-48")
    click("关键事件")
    expect(page.locator(".entry")).to_have_count(10)
    page.locator(".inspector dd .ref").click()
    selected("#48")
    expect(button("关键事件")).to_have_attribute("aria-pressed", "false")
    page.get_by_label("筛选事件").select_option("异常")
    click("显示选中事件")
    expect(page.locator("#event-48")).to_be_in_viewport(ratio=0.95)
    page.locator(".failures button").first.click()
    selected("#46")
    print(
        "PASS skip, resize by key and pointer, failure index, paired highlight and filter recovery",
        flush=True,
    )
    for width, height in [(1280, 720), (1024, 768), (768, 1024), (320, 700), (390, 844)]:
        resize(width, height)
    shot("after-subtitle-390")
    click("下一处异常")
    selected("#47")
    click("事件流 · 56")
    click("关键事件")
    expect(button("关键事件")).to_have_attribute("aria-pressed", "true")
    resize(320, 700)
    click("关键事件")
    resize(390, 844)
    page.locator("#event-49").click()
    selected("#49")
    click("打开工作区")
    click("收起侧栏")
    resize(1440)
    resize(1100, 580)
    page.reload()
    selected("#49")
    expect(page.locator(".plot")).to_have_count(0)
    expect(page.locator("#event-49")).to_be_in_viewport(ratio=0.95)
    click("活动轨迹")
    resize(1440)
    page.keyboard.press("[")
    selected("#47")
    click("放大选中区域")
    click("异常事件 #51")
    selected("#51")
    click("显示全部事件")
    page.locator(".inspector dd .ref").click()
    selected("#50")
    page.keyboard.press("j")
    selected("#51")
    page.keyboard.press("k")
    selected("#50")
    page.keyboard.press("/")
    search = page.get_by_label("搜索事件", exact=True)
    expect(search).to_be_focused()
    search.fill("#49")
    search.press("Enter")
    selected("#49")
    search.press("Escape")
    page.get_by_label("筛选事件").select_option("异常")
    expect(page.locator(".entry")).to_have_count(4)
    page.locator(".inspector dd .ref").click()
    selected("#48")
    expect(page.get_by_label("筛选事件")).to_have_value("全部事件")
    page.reload()
    selected("#48")
    click("核对来源")
    expect(page.get_by_role("dialog")).to_contain_text("SHA-256")
    page.keyboard.press("Escape")
    expect(button("核对来源")).to_be_focused()
    page.keyboard.press("Control+k")
    page.get_by_label("查找案例与操作").fill("Hook")
    page.keyboard.press("Enter")
    expect(page.locator(".hook")).to_contain_text("5 / 5")
    expect(page.locator(".activity")).to_have_count(0)
    click("运行诊断")
    expect(page.locator(".body")).to_contain_text("独立通过")
    expect(page.locator(".body")).to_contain_text("未验证")
    shot("hook")
    click("切换深色")
    click("Sphinx-7748")
    expect(page.locator("article")).to_contain_text("12 / 14")
    expect(page.locator(".activity")).to_have_count(0)
    shot("summary-dark")
    click("SymPy-20916")
    expect(page.locator("article")).to_contain_text("1 / 2")
    click("切换浅色")
    print(
        "PASS historical, responsive, chart, links, keyboard, filters, dialogs, theme. Full rows",
        visible,
        flush=True,
    )
    file(b"INVALID_PRIVATE")
    page.get_by_role("alert").wait_for()
    assert "INVALID_PRIVATE" not in page.content()
    page.keyboard.press("Escape")
    sparse = [
        ("session_meta", dict(id="PRIVATE")),
        ("event_msg", dict(type="task_started")),
        ("response_item", dict(type="reasoning", summary="PRIVATE")),
        ("response_item", dict(type="function_call", name="exec_command", call_id="c")),
        (
            "event_msg",
            dict(
                type="item_completed",
                item=dict(type="CommandExecution", id="c", exit_code=1, command=["pytest"]),
            ),
        ),
        (
            "response_item",
            dict(type="function_call_output", call_id="c", output='{"metadata":{"exit_code":0}}'),
        ),
        ("event_msg", dict(type="turn_aborted")),
    ]
    file(b"\n".join(json.dumps(dict(type=t, payload=v)).encode() for t, v in sparse))
    selected("L5")
    assert "PRIVATE" not in page.content()
    page.locator("#event-6").click()
    expect(page.locator(".body")).to_contain_text("模型收到的返回记录")
    assert page.evaluate("location.hash") == "" and page.evaluate("sessionStorage.length") == 0
    click("关闭预览")
    page.get_by_role("dialog").get_by_role("button", name="关闭预览").click()
    selected("#46")
    file(
        b'{"type":"thread.started","thread_id":"synthetic"}\n{"type":"turn.started"}\n'
        + b'{"type":"item.completed","item":{"type":"agent_message","text":"test"}}\n' * 49997
        + b'{"type":"turn.failed"}'
    )
    selected("L50000")
    expect(page.locator("#event-50000")).to_be_visible()
    assert page.locator(".entry").count() < 40
    assert page.locator(".lane button").count() <= 321
    print(
        "PASS malformed, sparse session, separate channels, synthetic 50000-event browser trace",
        flush=True,
    )
    span = [
        dict(type="thread.started", thread_id="synthetic"),
        dict(type="turn.started"),
        dict(type="item.started", item=dict(type="command_execution", id="a", command="pytest")),
        *[dict(type="item.completed", item=dict(type="agent_message", text="test"))] * 45,
        dict(type="item.completed", item=dict(type="command_execution", id="a", exit_code=0)),
        dict(type="turn.completed"),
    ]
    file(b"\n".join(json.dumps(e).encode() for e in span))
    selected("L49")
    click("放大选中区域")
    expect(page.locator(".command button.before")).to_have_count(1)
    search.fill("L26")
    search.press("Enter")
    selected("L26")
    expect(page.locator(".command button.before.after")).to_have_count(1)
    search.fill("L3")
    search.press("Enter")
    selected("L3")
    expect(page.locator(".command button.after")).to_have_count(1)
    expect(page.locator(".lane .missing")).to_have_count(0)
    print("PASS zoomed span crossing either or both edges", flush=True)
    if run:
        click("导入轨迹")
        page.locator("input[type=file]").set_input_files(run)
        selected("L6")
        expect(page.locator(".chain")).to_contain_text("L14")
        expect(page.locator(".chain")).to_contain_text("L18")
        click("关键事件")
        assert page.locator(".entry").evaluate_all("rows=>rows.map(r=>r.id)") == [
            "event-6",
            "event-14",
            "event-18",
            "event-20",
        ]
        shot("exec-key-events")
        click("运行诊断")
        expect(page.locator(".rule").first).to_contain_text("L20")
        page.locator(".rule").first.locator("button").click()
        selected("L20")
        print("PASS approved real exec file selection and claim jump", flush=True)
    click("解锁报告库")
    page.locator("input[type=password]").fill("invalid")
    click("解锁")
    page.get_by_role("alert").wait_for()
    login()
    page.keyboard.press("Escape")
    click("导入轨迹")
    page.locator("dialog button.outline").last.click()
    idle()
    click("保存")
    click("批准并保存")
    idle()
    click("锁定并清空预览")
    selected("#46")
    assert key not in page.content()
    click("解锁报告库")
    login()
    page.keyboard.press("Escape")
    page.locator("nav button").last.click()
    idle()
    click("核对来源")
    expect(page.get_by_role("dialog")).to_contain_text("报告过期")
    page.keyboard.press("Escape")
    if run:
        selected("L6")
        expect(page.locator(".body")).to_contain_text("命令已恢复")
        page.locator("h1").click()
        shot("after-exec-1440")
        resize(390, 844)
        shot("after-exec-390")
        resize(1440)
        page.locator(".chain button").nth(1).click()
        selected("L14")
        page.locator(".chain button").filter(has_text="L18").click()
        selected("L18")
        page.locator(".related").click()
        expect(page.locator(".entry")).to_have_count(4)
        click("清空搜索")
        expect(page.locator("#event-18")).to_be_in_viewport(ratio=0.95)
        click("切换深色")
        click("运行诊断")
        shot("exec-diagnosis")
    with page.expect_download() as dl:
        click("导出报告")
    export = json.loads(dl.value.path().read_text())
    assert set(export) == {"id", "report", "created", "expires"}
    assert export["report"]["delivery"]["verdict"] == "NOT_VERIFIED"
    canonical = json.dumps(export["report"], sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert hashlib.sha256(canonical.encode()).hexdigest() == export["id"]
    if run:
        assert export["report"]["summary"]["recovered"] == 1
        assert export["id"] == "74afee20965036814496d9b2c45bb343b0da17897e4991abd53cbb8befd91c45"
        assert hashlib.sha256(run.read_bytes()).hexdigest() == export["report"]["source"]
        print(
            "PASS selected L18 visible after clearing search, full P1 approval and source verified",
            flush=True,
        )
    click("删除报告")
    click("确认删除")
    selected("#46")
    expect(page.locator("nav")).to_contain_text("暂无已保存")
    assert not external and not errors, (len(external), errors[:5])
    print(
        "PASS registered preview, approval, lock, reopen, export, delete, zero external requests",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--p1-exec", type=Path, help="Authorized P1 repair trial only")
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    with studio(args.p1_exec) as (origin, token), sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        print("Chromium", browser.version, flush=True)
        try:
            execute(
                browser.new_page(viewport=dict(width=1440, height=960)),
                origin,
                token,
                args.output,
                args.p1_exec,
            )
        finally:
            browser.close()
