"""Playwright E2Eテスト。主要導線のみ（03-test-design.md 第4.3節）。

ロケータは role → label → 表示テキストの順を優先する（06 第6章）。
testid は一覧の繰り返し行の特定にのみ使う。
現在時刻は 2026-12-23 08:00 に固定（tests/e2e/conftest.py）。
"""
import re

from playwright.sync_api import expect

TODAY = "2026-12-23"


def goto_list(page, server):
    page.goto(server.base_url + "/")
    expect(page.get_by_role("heading", name="予約一覧")).to_be_visible()


# TV-01: 当日の予約が開始時刻順に表示される
def test_tv01_list_in_start_time_order(page, server):
    server.api_create(room_id=2, start_time="11:00", end_time="12:00", booker_name="架空 次郎")
    server.api_create(room_id=1, start_time="09:00", end_time="10:00", booker_name="架空 太郎")
    goto_list(page, server)
    rows = page.locator("[data-testid^='reservation-row-']")
    expect(rows).to_have_count(2)
    texts = rows.all_inner_texts()
    assert "09:00" in texts[0] and "架空 太郎" in texts[0]
    assert "11:00" in texts[1] and "架空 次郎" in texts[1]


# TV-02: 日付変更で一覧が切り替わる
def test_tv02_date_change_switches_list(page, server):
    server.api_create(booker_name="当日の人")
    server.api_create(date="2026-12-24", booker_name="翌日の人")
    goto_list(page, server)
    expect(page.get_by_text("当日の人")).to_be_visible()
    page.get_by_label("日付").fill("2026-12-24")
    page.get_by_role("button", name="表示").click()
    expect(page.get_by_text("翌日の人")).to_be_visible()
    expect(page.get_by_text("当日の人")).to_have_count(0)


# TV-03: キャンセル済みが状態付きで一覧に残る
def test_tv03_cancelled_shown_in_list(page, server):
    created = server.api_create()
    server.api_cancel(created["id"])
    goto_list(page, server)
    expect(page.get_by_text("キャンセル済み")).to_be_visible()


# TV-04: 作成して詳細へ移動する
def test_tv04_create_and_see_detail(page, server):
    goto_list(page, server)
    page.get_by_role("link", name="予約を作成").click()
    expect(page.get_by_role("heading", name="予約作成")).to_be_visible()
    page.get_by_label("会議室（必須）").select_option(label="会議室B（定員8名）")
    page.get_by_label("予約日（必須）").fill(TODAY)
    page.get_by_label("開始時刻（必須）").select_option("13:00")
    page.get_by_label("終了時刻（必須）").select_option("14:00")
    page.get_by_label("予約者名（必須）").fill("架空 花子")
    page.get_by_label("目的", exact=True).fill("面談")
    page.get_by_role("button", name="予約する").click()
    expect(page.get_by_role("heading", name="予約詳細")).to_be_visible()
    expect(page.get_by_text("会議室B", exact=True)).to_be_visible()
    expect(page.get_by_text("架空 花子")).to_be_visible()
    expect(page.get_by_text("予約済み")).to_be_visible()


# TV-05: 必須未入力のエラー表示
def test_tv05_required_error_shown(page, server):
    page.goto(server.base_url + "/reservations/new")
    page.get_by_role("button", name="予約する").click()
    expect(page.get_by_role("alert")).to_be_visible()
    expect(page.get_by_role("alert").get_by_text("予約者名を入力してください")).to_be_visible()
    expect(page.get_by_role("heading", name="予約作成")).to_be_visible()


# TV-13: 重複予約は作成できず理由が表示される
def test_tv13_overlap_error_shown(page, server):
    server.api_create(start_time="10:00", end_time="11:00")
    page.goto(server.base_url + "/reservations/new")
    page.get_by_label("会議室（必須）").select_option(label="会議室A（定員4名）")
    page.get_by_label("予約日（必須）").fill(TODAY)
    page.get_by_label("開始時刻（必須）").select_option("10:30")
    page.get_by_label("終了時刻（必須）").select_option("11:30")
    page.get_by_label("予約者名（必須）").fill("架空 次郎")
    page.get_by_role("button", name="予約する").click()
    expect(page.get_by_text("同じ会議室で時間が重なる予約があります")).to_be_visible()


# TV-24: 作成失敗時に入力内容が保持される
def test_tv24_input_preserved_on_error(page, server):
    server.api_create(start_time="10:00", end_time="11:00")
    page.goto(server.base_url + "/reservations/new")
    page.get_by_label("会議室（必須）").select_option(label="会議室A（定員4名）")
    page.get_by_label("予約日（必須）").fill(TODAY)
    page.get_by_label("開始時刻（必須）").select_option("10:30")
    page.get_by_label("終了時刻（必須）").select_option("11:30")
    page.get_by_label("予約者名（必須）").fill("保持される名前")
    page.get_by_label("目的", exact=True).fill("保持される目的")
    page.get_by_role("button", name="予約する").click()
    expect(page.get_by_role("alert")).to_be_visible()
    expect(page.get_by_label("予約者名（必須）")).to_have_value("保持される名前")
    expect(page.get_by_label("目的", exact=True)).to_have_value("保持される目的")
    expect(page.get_by_label("開始時刻（必須）")).to_have_value("10:30")


# TV-17: 詳細の全項目と目的未入力の区別
def test_tv17_detail_shows_empty_purpose(page, server):
    created = server.api_create(purpose=None)
    page.goto(f"{server.base_url}/reservations/{created['id']}")
    expect(page.get_by_role("heading", name="予約詳細")).to_be_visible()
    expect(page.get_by_text("（未入力）")).to_be_visible()
    expect(page.get_by_text("会議室A", exact=True)).to_be_visible()


# TV-18: 存在しない予約詳細
def test_tv18_missing_detail_shows_error_and_link(page, server):
    response = page.goto(server.base_url + "/reservations/9999")
    assert response.status == 404
    expect(page.get_by_text("指定された予約が見つかりません")).to_be_visible()
    expect(page.get_by_role("link", name="予約一覧へ戻る")).to_be_visible()


# TV-19: キャンセルして状態が変わる
def test_tv19_cancel_from_detail(page, server):
    created = server.api_create()
    page.goto(f"{server.base_url}/reservations/{created['id']}")
    expect(page.get_by_text("キャンセル対象:")).to_be_visible()
    page.get_by_role("button", name="予約をキャンセル").click()
    expect(page.get_by_text("キャンセル済み")).to_be_visible()
    expect(page.get_by_role("button", name="予約をキャンセル")).to_have_count(0)


# TV-16: キャンセルした時間帯へ再予約できる
def test_tv16_rebook_after_cancel(page, server):
    created = server.api_create(start_time="10:00", end_time="11:00")
    server.api_cancel(created["id"])
    page.goto(server.base_url + "/reservations/new")
    page.get_by_label("会議室（必須）").select_option(label="会議室A（定員4名）")
    page.get_by_label("予約日（必須）").fill(TODAY)
    page.get_by_label("開始時刻（必須）").select_option("10:00")
    page.get_by_label("終了時刻（必須）").select_option("11:00")
    page.get_by_label("予約者名（必須）").fill("再予約の人")
    page.get_by_role("button", name="予約する").click()
    expect(page.get_by_role("heading", name="予約詳細")).to_be_visible()
    expect(page.get_by_text("予約済み")).to_be_visible()


# TV-22: 空状態
def test_tv22_empty_state(page, server):
    goto_list(page, server)
    expect(page.get_by_text("この日の予約はありません")).to_be_visible()


# TV-23: 取得失敗は空状態と区別される
def test_tv23_fetch_failure_differs_from_empty(page, broken_server):
    response = page.goto(broken_server.base_url + "/")
    assert response.status == 500
    expect(page.get_by_role("heading", name="取得に失敗しました")).to_be_visible()
    expect(page.get_by_text("この日の予約はありません")).to_have_count(0)
    expect(page.get_by_role("link", name="予約一覧へ戻る")).to_be_visible()
