# エージェント検品型テスト自動化 ― AIエージェントに作らせ、人が検品する

小さな会議室予約管理アプリを対象に、テスト設計、テスト自動化、CI、失敗時レポートまでを示すポートフォリオです。完成物だけでなく、AIエージェントに作らせた成果物を人が検品し、品質を保証した過程も説明できる形にしています。

原則は「**AIは提案まで、プログラムは判定まで、人は決定まで**」です。判定はPASS／FAIL／要確認の3値とし、実行していないものを合格とは言いません。

正式名称は「エージェント検品型テスト自動化」、リポジトリ名は `agent-verified-test-automation` とし、公開リポジトリとして公開します（2026-12-23に人が決定。Q-01、Q-03解決）。

## 何を作ったか

- 対象アプリ: 会議室予約管理（会議室3室、09:00〜18:00、30分単位、予約編集なし）
- 画面3つ: 予約一覧（SCR-01）、予約作成（SCR-02）、予約詳細（SCR-03）
- 機能8つ（FR-01〜FR-08）、JSON API 5つ（API-01〜API-05）、テーブル2つ（rooms、reservations）
- 技術構成: Python 3.12、FastAPI、SQLite（標準ライブラリsqlite3）、サーバー描画（Jinja2）
- 業務ルールは `app/domain.py` の純粋関数に分離し、画面とAPIは同じ `app/service.py` を呼びます。判定を二重実装しません。

![予約一覧](docs/screenshots/list.png)

## どの範囲を、どのテスト層で保証したか

| 層 | 役割 | 件数（実測） |
|---|---|---:|
| 単体テスト | 業務ルールの境界（時刻範囲、30分単位、長さ、過去判定、重複、キャンセル可否、文字数） | 43件 |
| APIテスト（pytest） | API契約、状態遷移、エラー応答（ERR-01〜ERR-11）、同時送信 | 33件 |
| E2Eテスト（Playwright / Chromium） | 利用者の主要導線（一覧、作成、詳細、キャンセル、空状態、エラー表示、入力保持） | 13件 |
| 合計 |  | **89件** |

テスト観点TV-01〜TV-25の全てに対応テストがあることは、次のコマンドで機械的に確認できます。

```bash
.venv/bin/python scripts/check_traceability.py
# PASS: 全25観点に対応テストがあります
```

BR-09（予約編集なし）は機能の不在のため、編集・削除APIが405になるテストと画面一覧で確認しています。自動テストで保証したとは言いません。

## 実際に実行した結果（2026-12-23、ローカル）

```bash
.venv/bin/python -m pytest tests/unit tests/api -q
# 76 passed

.venv/bin/python -m pytest tests/e2e -q
# 13 passed（約16秒。テストごとに一時DB＋固定時刻で別プロセス起動）
```

- 失敗時の証跡: E2Eの初回実行で3件失敗した際、スクリーンショットとトレースが `test-results/` へ保存されることを実際に確認しました。原因はテスト側のロケータが複数要素に一致したこと（strict mode violation）で、期待値を弱めずロケータを絞って修正し、再実行で全件PASSしました。
- 既知の警告: `httpx` に関するStarletteの非推奨警告が1件出ます。テスト結果には影響していません。

## 実行方法

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[test]"
.venv/bin/python -m playwright install chromium   # E2Eを実行する場合

# アプリ起動（http://127.0.0.1:8000/）
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# テスト
.venv/bin/python -m pytest tests/unit tests/api -q
.venv/bin/python -m pytest tests/e2e -q
```

環境変数:

- `RESERVATION_DB_PATH`: SQLiteファイルの場所（既定 `data/reservations.db`）
- `RESERVATION_FIXED_NOW`: テスト用の固定時刻（例 `2026-12-23T08:00:00`）。テスト用途のみで、リクエストパラメータでは受け付けません。本番運用は対象外です。

依存バージョンは `pyproject.toml` に固定しています（Q-10解決）。Playwrightは1.66.0で、CIでは対応するChromiumをインストールします。

## CI

`.github/workflows/ci.yml` に、単体・APIテストとE2Eテストを分けた2ジョブを定義し、失敗時にHTMLレポート、JUnit XML、スクリーンショット、トレースを成果物として保存します。

2026-12-23に公開リポジトリへpushし、GitHub Actionsの実実行で両ジョブの成功を確認しました（単体・APIテスト26秒、E2Eテスト57秒。成功条件SC-05はPASS）。証跡は失敗時のみ保存する定義のため、成功した実行では成果物は保存されていません。

## 設計文書

1. [00-agent-prompt.md](docs/00-agent-prompt.md) ― Space「AIエージェントの使い方手順」を基にしたエージェント用プロンプト
2. [01-project-charter.md](docs/01-project-charter.md) ― 課題、目的、成功条件SC-01〜SC-08
3. [02-requirements.md](docs/02-requirements.md) ― 画面3つ、機能8つ、業務ルール、エラー条件
4. [03-test-design.md](docs/03-test-design.md) ― テスト観点TV-01〜TV-25、ピラミッド、Flaky対策
5. [04-technical-design.md](docs/04-technical-design.md) ― 技術構成、モジュール分割、テスト環境
6. [05-api-spec.md](docs/05-api-spec.md) ― API-01〜API-05、エラー形式、検証順序
7. [06-data-and-screen-design.md](docs/06-data-and-screen-design.md) ― テーブル、画面、ロケータ方針
8. [07-implementation-report.md](docs/07-implementation-report.md) ― 実装記録、欠陥、設計との差分

## 5分説明の構成

1. **課題**（30秒）: テストコードの量だけでは、観点の選び方と検品の過程が伝わらない。
2. **原則**（30秒）: AIは提案まで、プログラムは判定まで、人は決定まで。承認ゲートは6つ。
3. **対象の絞り方**（1分）: 画面3つ、機能8つ、API5つ、テーブル2つ。全体を説明できる大きさにした。
4. **テスト層の使い分け**（1分30秒）: 境界は単体43件、契約と状態遷移はAPI33件、主要導線だけE2E13件。観点25件の対応はスクリプトで機械確認できる。
5. **失敗の扱い**（1分）: 初回E2E失敗で証跡が残ることを確認し、原因を切り分けて直した。再実行で隠さない。
6. **未確認の明示**（30秒）: 未確認事項は未確認と明示する。実行していないものは合格と言わない。

## 未実装・未確認・対象外

- 未確認: CI実行時間とFlaky許容率の基準（Q-08。初回実測は単体・API26秒、E2E57秒）、証跡の保存期間（Q-09）
- ライセンスは付けないと決定済みです（2026-12-23）。ライセンスファイルは追加しておらず、既定では著作権保持・再利用不可の扱いです。
- 対象外: 認証・権限管理、決済、通知、繰り返し予約、予約編集、負荷試験、実在の個人情報の利用
- E2E対象ブラウザはChromiumのみです（Q-11）。広げる場合は理由を記録します。
