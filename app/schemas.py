"""API入出力の形（05-api-spec.md 第2章）。予約オブジェクトの組み立ては service 側。"""

RESERVATION_FIELDS = [
    "id", "room_id", "room_name", "date", "start_time", "end_time",
    "booker_name", "purpose", "status",
]
CREATE_FIELDS = ["room_id", "date", "start_time", "end_time", "booker_name", "purpose"]
