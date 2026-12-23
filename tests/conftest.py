"""共通フィクスチャ。DB分離と時刻固定（04-technical-design.md 第7章）。"""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

FIXED_NOW = datetime(2026, 12, 23, 8, 0)
TODAY = "2026-12-23"


@pytest.fixture()
def client(tmp_path):
    """テストごとに一時DB＋固定時刻のアプリを作る。実行順序に依存しない。"""
    app = create_app(str(tmp_path / "test.db"), FIXED_NOW)
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def create(client, **overrides):
    body = {
        "room_id": 1, "date": TODAY, "start_time": "10:00", "end_time": "11:00",
        "booker_name": "架空 太郎", "purpose": "打ち合わせ",
    }
    body.update(overrides)
    return client.post("/api/reservations", json=body)
