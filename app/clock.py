"""現在時刻の取得。テストでは固定時刻を差し替える（04-technical-design.md 第7.2節）。

固定時刻はアプリ起動時の環境変数 RESERVATION_FIXED_NOW（例: 2026-12-23T08:00:00）
でのみ受け付ける。リクエストパラメータでは受け付けない。
"""
import os
from datetime import datetime
from zoneinfo import ZoneInfo

TOKYO = ZoneInfo("Asia/Tokyo")


def make_clock(fixed_now: datetime | None = None):
    if fixed_now is None:
        raw = os.environ.get("RESERVATION_FIXED_NOW")
        if raw:
            fixed_now = datetime.fromisoformat(raw)
    if fixed_now is not None:
        return lambda: fixed_now
    return lambda: datetime.now(TOKYO).replace(tzinfo=None)
