"""E2Eフィクスチャ。

- テストごとに、一時DB＋固定時刻でアプリを別プロセス起動する
  （04-technical-design.md 第7.1節）。テスト用リセット用エンドポイントは追加しない。
- 失敗時はスクリーンショットとトレースを test-results/ へ保存する（同 第8章）。
- 固定時間の待機は使わず、表示条件を待つ。
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "test-results"
FIXED_NOW = "2026-12-23T08:00:00"
TODAY = "2026-12-23"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self, base_url: str):
        self.base_url = base_url

    def api_create(self, **overrides) -> dict:
        body = {
            "room_id": 1, "date": TODAY, "start_time": "10:00", "end_time": "11:00",
            "booker_name": "架空 太郎", "purpose": "打ち合わせ",
        }
        body.update(overrides)
        req = urllib.request.Request(
            f"{self.base_url}/api/reservations",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as res:
            return json.loads(res.read())

    def api_cancel(self, reservation_id: int) -> dict:
        req = urllib.request.Request(
            f"{self.base_url}/api/reservations/{reservation_id}/cancel",
            data=b"", method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as res:
            return json.loads(res.read())


def _start_server(db_path: str) -> tuple[subprocess.Popen, str]:
    port = _free_port()
    env = {
        **os.environ,
        "RESERVATION_DB_PATH": db_path,
        "RESERVATION_FIXED_NOW": FIXED_NOW,
        "PYTHONPATH": str(ROOT),
    }
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app",
         "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError("サーバープロセスが起動に失敗しました")
        try:
            urllib.request.urlopen(f"{base_url}/api/rooms", timeout=2)
            return proc, base_url
        except urllib.error.HTTPError:
            return proc, base_url  # 500でも起動自体はしている（TV-23用）
        except OSError:
            time.sleep(0.1)
    proc.terminate()
    raise RuntimeError("サーバー起動待ちがタイムアウトしました")


@pytest.fixture()
def server(tmp_path):
    proc, base_url = _start_server(str(tmp_path / "e2e.db"))
    yield Server(base_url)
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture()
def broken_server(tmp_path):
    """DBパスをディレクトリにして取得失敗を再現する（TV-23）。"""
    proc, base_url = _start_server(str(tmp_path))
    yield Server(base_url)
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser
        browser.close()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)


@pytest.fixture()
def page(browser, request):
    context = browser.new_context()
    context.tracing.start(screenshots=True, snapshots=True)
    page = context.new_page()
    yield page
    report = getattr(request.node, "rep_call", None)
    if report is not None and report.failed:
        out = RESULTS / request.node.name
        out.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(out / "screenshot.png"), full_page=True)
        context.tracing.stop(path=str(out / "trace.zip"))
    else:
        context.tracing.stop()
    context.close()
