"""pytest APIテスト。観点ID（TV-xx）をテスト名に含める。

現在時刻は 2026-12-23 08:00 に固定（tests/conftest.py）。
"""
import threading

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import FIXED_NOW, TODAY, create


def error_of(response):
    return response.json()["error"]


# --- API-01 / TV-04 の入力候補 ---
def test_api01_rooms_list(client):
    r = client.get("/api/rooms")
    assert r.status_code == 200
    assert r.json() == [
        {"id": 1, "name": "会議室A", "capacity": 4},
        {"id": 2, "name": "会議室B", "capacity": 8},
        {"id": 3, "name": "会議室C", "capacity": 12},
    ]


# TV-04: 正常作成
def test_tv04_create_success(client):
    r = create(client)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "reserved"
    assert body["room_name"] == "会議室A"
    assert body["booker_name"] == "架空 太郎"


def test_tv04_create_trims_and_blank_purpose_is_null(client):
    r = create(client, booker_name="  架空 花子 ", purpose="   ")
    assert r.status_code == 201
    assert r.json()["booker_name"] == "架空 花子"
    assert r.json()["purpose"] is None


# TV-01: 一覧の並び順（開始時刻昇順、同開始は会議室名昇順）
def test_tv01_list_order(client):
    create(client, room_id=2, start_time="10:00", end_time="11:00")
    create(client, room_id=1, start_time="10:00", end_time="11:00")
    create(client, room_id=3, start_time="09:00", end_time="10:00")
    r = client.get(f"/api/reservations?date={TODAY}")
    assert r.status_code == 200
    order = [(x["start_time"], x["room_name"]) for x in r.json()]
    assert order == [("09:00", "会議室C"), ("10:00", "会議室A"), ("10:00", "会議室B")]


# TV-02: 日付絞り込み
def test_tv02_list_filters_by_date(client):
    create(client)
    create(client, date="2026-12-24")
    r = client.get("/api/reservations?date=2026-12-24")
    assert [x["date"] for x in r.json()] == ["2026-12-24"]
    r = client.get("/api/reservations?date=2026-12-25")
    assert r.status_code == 200
    assert r.json() == []  # 空状態はエラーではない（FR-08）


# TV-03: キャンセル済みが一覧に残る
def test_tv03_cancelled_remains_in_list(client):
    rid = create(client).json()["id"]
    client.post(f"/api/reservations/{rid}/cancel")
    r = client.get(f"/api/reservations?date={TODAY}")
    assert [(x["id"], x["status"]) for x in r.json()] == [(rid, "cancelled")]


# TV-05〜TV-12: 入力検証のエラー応答（境界の網羅は単体テスト）
@pytest.mark.parametrize("overrides,code", [
    ({"booker_name": "   "}, "ERR-01"),
    ({"room_id": 99}, "ERR-01"),
    ({"booker_name": "あ" * 51}, "ERR-02"),
    ({"purpose": "あ" * 101}, "ERR-02"),
    ({"start_time": "08:30", "end_time": "09:30"}, "ERR-04"),
    ({"start_time": "10:15"}, "ERR-03"),
    ({"start_time": "10:00", "end_time": "12:30"}, "ERR-06"),
    ({"start_time": "11:00", "end_time": "10:30"}, "ERR-05"),
    ({"date": "2026-12-22"}, "ERR-07"),
])
def test_tv05_to_tv12_validation_errors(client, overrides, code):
    r = create(client, **overrides)
    assert r.status_code == 422
    e = error_of(r)
    assert e["code"] == code
    assert e["message"]
    assert e["fields"]  # 項目と理由が判定できること


def test_tv06_tv07_length_boundaries_ok(client):
    r = create(client, booker_name="あ" * 50, purpose="い" * 100)
    assert r.status_code == 201


def test_tv08_tv10_time_boundaries_ok(client):
    assert create(client, start_time="09:00", end_time="09:30").status_code == 201
    assert create(client, room_id=2, start_time="16:00", end_time="18:00").status_code == 201


# TV-13: 同一会議室の重複拒否（同一内容の再送信も409）
def test_tv13_overlap_rejected_and_resubmit_is_409(client):
    assert create(client).status_code == 201
    r = create(client)
    assert r.status_code == 409
    assert error_of(r)["code"] == "ERR-08"
    r = create(client, start_time="10:30", end_time="11:30")
    assert r.status_code == 409


# TV-14: 接する時刻は作成できる
def test_tv14_adjacent_reservations_ok(client):
    assert create(client, start_time="10:00", end_time="11:00").status_code == 201
    assert create(client, start_time="11:00", end_time="12:00").status_code == 201
    assert create(client, start_time="09:30", end_time="10:00").status_code == 201


# TV-15: 会議室が異なれば同じ時間に予約できる
def test_tv15_different_room_same_time_ok(client):
    assert create(client, room_id=1).status_code == 201
    assert create(client, room_id=2).status_code == 201


# TV-16: キャンセル後の再予約
def test_tv16_rebook_after_cancel(client):
    rid = create(client).json()["id"]
    assert client.post(f"/api/reservations/{rid}/cancel").status_code == 200
    assert create(client).status_code == 201


# TV-17: 詳細表示と目的未入力
def test_tv17_detail_and_empty_purpose(client):
    rid = create(client, purpose=None).json()["id"]
    r = client.get(f"/api/reservations/{rid}")
    assert r.status_code == 200
    body = r.json()
    assert body["purpose"] is None
    assert body["room_name"] == "会議室A"
    assert body["date"] == TODAY


# TV-18: 存在しないID
def test_tv18_missing_reservation_404(client):
    r = client.get("/api/reservations/9999")
    assert r.status_code == 404
    assert error_of(r)["code"] == "ERR-09"
    r = client.post("/api/reservations/9999/cancel")
    assert r.status_code == 404
    r = client.get("/api/reservations/abc")
    assert r.status_code == 422


# TV-19: キャンセル成功
def test_tv19_cancel_success(client):
    rid = create(client).json()["id"]
    r = client.post(f"/api/reservations/{rid}/cancel")
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"


# TV-20: 再キャンセル拒否
def test_tv20_second_cancel_is_409(client):
    rid = create(client).json()["id"]
    client.post(f"/api/reservations/{rid}/cancel")
    r = client.post(f"/api/reservations/{rid}/cancel")
    assert r.status_code == 409
    assert error_of(r)["code"] == "ERR-10"


# TV-21: 開始後のキャンセル拒否（固定時刻を進めた別アプリで判定）
def test_tv21_cancel_after_start_is_409(tmp_path):
    from datetime import datetime
    db = str(tmp_path / "t.db")
    early = TestClient(create_app(db, FIXED_NOW), raise_server_exceptions=False)
    rid = create(early).json()["id"]  # 10:00開始
    late = TestClient(create_app(db, datetime(2026, 12, 23, 10, 30)),
                      raise_server_exceptions=False)
    r = late.post(f"/api/reservations/{rid}/cancel")
    assert r.status_code == 409
    assert error_of(r)["code"] == "ERR-10"


# TV-23: 取得失敗は500・ERR-11で、内部情報を含めない
def test_tv23_broken_db_is_500_err11(tmp_path):
    broken = TestClient(create_app(str(tmp_path), FIXED_NOW),
                        raise_server_exceptions=False)  # ディレクトリをDBパスにする
    r = broken.get(f"/api/reservations?date={TODAY}")
    assert r.status_code == 500
    e = error_of(r)
    assert e["code"] == "ERR-11"
    assert "sqlite" not in r.text.lower()
    assert str(tmp_path) not in r.text


# TV-25: 不正な日付形式の一覧取得
@pytest.mark.parametrize("query", ["", "?date=", "?date=2026/12/23", "?date=2026-02-30"])
def test_tv25_bad_date_query_is_422(client, query):
    r = client.get(f"/api/reservations{query}")
    assert r.status_code == 422
    assert error_of(r)["code"] == "ERR-03"


# 同時送信でも一方だけ成立する（05-api-spec.md 第6章）
def test_concurrent_create_only_one_succeeds(tmp_path):
    db = str(tmp_path / "t.db")
    app = create_app(db, FIXED_NOW)
    barrier = threading.Barrier(2)
    results = []

    def worker():
        with TestClient(app, raise_server_exceptions=False) as c:
            barrier.wait(timeout=10)
            results.append(create(c).status_code)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert sorted(results) == [201, 409]


# 編集・削除APIが存在しないこと（BR-09。自動テストは不在の確認まで）
def test_no_edit_or_delete_api(client):
    rid = create(client).json()["id"]
    assert client.put(f"/api/reservations/{rid}", json={}).status_code == 405
    assert client.patch(f"/api/reservations/{rid}", json={}).status_code == 405
    assert client.delete(f"/api/reservations/{rid}").status_code == 405
