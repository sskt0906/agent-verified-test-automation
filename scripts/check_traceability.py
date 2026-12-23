"""テスト観点TV-01〜TV-25の全てに対応するテストがあるか機械的に確認する。

テスト名・本文中の TV-xx / tvxx 表記を拾い、観点ごとの対応ファイルを表示する。
対応のない観点があれば終了コード1。BR-09（予約編集なし）は機能の不在のため
対象外とし、API不在テストと画面一覧で確認する（03-test-design.md 第6章）。
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = [f"TV-{i:02d}" for i in range(1, 26)]


def main() -> int:
    found: dict[str, set[str]] = {tv: set() for tv in EXPECTED}
    for path in sorted((ROOT / "tests").rglob("test_*.py")):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"tv[-_]?(\d{1,2})", text, re.IGNORECASE):
            tv = f"TV-{int(m.group(1)):02d}"
            if tv in found:
                found[tv].add(str(path.relative_to(ROOT)))
        # tv05_to_tv12 のような範囲表記を展開する
        for m in re.finditer(r"tv(\d{1,2})_to_tv(\d{1,2})", text, re.IGNORECASE):
            for n in range(int(m.group(1)), int(m.group(2)) + 1):
                found[f"TV-{n:02d}"].add(str(path.relative_to(ROOT)))
    missing = []
    for tv in EXPECTED:
        files = ", ".join(sorted(found[tv])) or "（対応なし）"
        print(f"{tv}: {files}")
        if not found[tv]:
            missing.append(tv)
    if missing:
        print(f"\nFAIL: 対応テストのない観点: {', '.join(missing)}")
        return 1
    print(f"\nPASS: 全{len(EXPECTED)}観点に対応テストがあります")
    return 0


if __name__ == "__main__":
    sys.exit(main())
