"""domain 層の単体テスト。観点ID（TV-xx）をテスト名に含め、対応表で機械確認する。

現在時刻は固定して渡す（03-test-design.md 第4.1節）。
"""
from datetime import date, datetime

import pytest

from app import domain

NOW = datetime(2026, 12, 23, 8, 0)
BASE = {
    "room_id": 1,
    "date": "2026-12-23",
    "start_time": "10:00",
    "end_time": "11:00",
    "booker_name": "架空 太郎",
    "purpose": "打ち合わせ",
}


def validate(**overrides):
    raw = {**BASE, **overrides}
    return domain.validate_create(raw, NOW)


def codes(errors):
    return [e.code for e in errors]


# TV-04: 正常入力と正規化
def test_tv04_valid_input_is_normalized():
    values, errors = validate(booker_name="  架空 太郎  ", purpose="  会議  ")
    assert errors == []
    assert values["booker_name"] == "架空 太郎"
    assert values["purpose"] == "会議"
    assert values["date"] == "2026-12-23"


def test_tv04_blank_purpose_becomes_none():
    values, errors = validate(purpose="   ")
    assert errors == []
    assert values["purpose"] is None


# TV-05: 必須未入力・空白のみ
@pytest.mark.parametrize("field", ["room_id", "date", "start_time", "end_time", "booker_name"])
def test_tv05_missing_required_field(field):
    values, errors = validate(**{field: None})
    assert values is None
    assert "ERR-01" in codes(errors)
    assert field in domain.fields_dict(errors)


@pytest.mark.parametrize("name", ["", "   ", "　"])
def test_tv05_blank_booker_name_rejected(name):
    # 全角空白は strip で除去されるため未入力として扱う
    _, errors = validate(booker_name=name)
    assert "ERR-01" in codes(errors)


# TV-06 / TV-07: 文字数境界
def test_tv06_booker_name_50_ok_51_ng():
    assert validate(booker_name="あ" * 50)[1] == []
    _, errors = validate(booker_name="あ" * 51)
    assert codes(errors) == ["ERR-02"]


def test_tv07_purpose_100_ok_101_ng():
    assert validate(purpose="あ" * 100)[1] == []
    _, errors = validate(purpose="あ" * 101)
    assert codes(errors) == ["ERR-02"]


# TV-08: 予約可能時間の境界
def test_tv08_open_and_close_boundaries_ok():
    assert validate(start_time="09:00", end_time="09:30")[1] == []
    assert validate(start_time="17:30", end_time="18:00")[1] == []


@pytest.mark.parametrize("start,end", [("08:30", "09:00"), ("17:30", "18:30"), ("18:00", "18:30")])
def test_tv08_outside_hours_rejected(start, end):
    _, errors = validate(start_time=start, end_time=end)
    assert "ERR-04" in codes(errors)


# TV-09: 30分単位
@pytest.mark.parametrize("start,end", [("10:15", "11:00"), ("10:00", "10:45")])
def test_tv09_non_30min_unit_rejected(start, end):
    _, errors = validate(start_time=start, end_time=end)
    assert "ERR-03" in codes(errors)


@pytest.mark.parametrize("bad", ["10時", "25:00", "10:60", "1:00"])
def test_tv09_bad_time_format_rejected(bad):
    _, errors = validate(start_time=bad)
    assert "ERR-03" in codes(errors)


# TV-10: 予約時間の長さ
def test_tv10_duration_30min_and_2h_ok():
    assert validate(start_time="10:00", end_time="10:30")[1] == []
    assert validate(start_time="10:00", end_time="12:00")[1] == []


def test_tv10_duration_over_2h_rejected():
    _, errors = validate(start_time="10:00", end_time="12:30")
    assert codes(errors) == ["ERR-06"]


# TV-11: 終了が開始以前
@pytest.mark.parametrize("start,end", [("11:00", "11:00"), ("11:00", "10:30")])
def test_tv11_end_not_after_start_rejected(start, end):
    _, errors = validate(start_time=start, end_time=end)
    assert "ERR-05" in codes(errors)


# TV-12: 過去判定（開始が現在時刻以前は不可、直後は可）
def test_tv12_start_equal_to_now_rejected():
    raw = {**BASE, "start_time": "10:00", "end_time": "11:00"}
    _, errors = domain.validate_create(raw, datetime(2026, 12, 23, 10, 0))
    assert "ERR-07" in codes(errors)


def test_tv12_start_after_now_ok_and_past_date_rejected():
    raw = {**BASE, "start_time": "10:00", "end_time": "11:00"}
    assert domain.validate_create(raw, datetime(2026, 12, 23, 9, 59))[1] == []
    _, errors = validate(date="2026-12-22")
    assert "ERR-07" in codes(errors)


# TV-13 / TV-14 / TV-15: 重複判定の純粋関数（会議室の区別はAPI側で判定）
@pytest.mark.parametrize("a,b,expected", [
    ((600, 660), (630, 690), True),    # 部分重なり
    ((600, 660), (600, 660), True),    # 完全一致
    ((600, 720), (630, 660), True),    # 内包
    ((600, 660), (660, 720), False),   # TV-14 接する（後）
    ((660, 720), (600, 660), False),   # TV-14 接する（前）
    ((600, 660), (720, 780), False),   # 離れている
])
def test_tv13_tv14_overlap_matrix(a, b, expected):
    assert domain.overlaps(a[0], a[1], b[0], b[1]) is expected


# TV-19 / TV-20 / TV-21: キャンセル可否
def test_tv19_cancel_before_start_ok():
    assert domain.can_cancel("reserved", date(2026, 12, 23), 600, NOW) is True


def test_tv20_cancelled_cannot_cancel_again():
    assert domain.can_cancel("cancelled", date(2026, 12, 23), 600, NOW) is False


def test_tv21_cancel_at_or_after_start_ng():
    assert domain.can_cancel("reserved", date(2026, 12, 23), 480, NOW) is False
    assert domain.can_cancel("reserved", date(2026, 12, 23), 450, NOW) is False


# TV-25: 不正な日付形式
@pytest.mark.parametrize("bad", ["2026/12/23", "2026-02-30", "2026-13-01", "abc", "20261223"])
def test_tv25_bad_date_rejected(bad):
    _, errors = validate(date=bad)
    assert "ERR-03" in codes(errors)
    assert domain.parse_date(bad) is None


# 検証順序: 主コードは最も早い段階のもの（05-api-spec.md 第4章）
def test_validation_order_primary_code_is_earliest_stage():
    _, errors = validate(booker_name="", start_time="08:30", end_time="08:00")
    assert domain.primary_code(errors) == "ERR-01"
    _, errors = validate(booker_name="あ" * 51, start_time="08:30", end_time="09:30")
    assert domain.primary_code(errors) == "ERR-02"
