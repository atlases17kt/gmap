"""to_delete.json に基づき、Google Mapsの保存リストから地点を削除するスクリプト。

Google Mapsには保存リストを書き換える公式APIが存在しないため、
Playwrightでユーザー自身のブラウザセッションを操作し、
各地点の「保存」ボタン(リスト選択パネル)からチェックを外すことで
削除を行う。

注意:
  - このスクリプトは実際のGoogleアカウントへのログインが必要であり、
    このリポジトリ内やCI/サンドボックス環境では実行・検証できない。
    利用者自身のPCで、利用者自身のGoogleアカウントで実行することを
    前提にしている。
  - Google MapsのDOM構造は予告なく変更されるため、このスクリプトの
    セレクタは将来のUI変更で動かなくなる可能性がある(ベストエフォート)。
    失敗した地点は data/delete_failures.json に記録するので、
    それらは手動で削除すること。
  - 初回実行時はブラウザが開くので、手動でGoogleにログインしてから
    ターミナルでEnterを押すこと。ログイン状態は --profile-dir に
    保存され、次回以降は再ログイン不要になる。

使い方:
    python -m src.deleter --queue data/to_delete.json
    python -m src.deleter --queue data/to_delete.json --dry-run
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

_SAVE_BUTTON_LABELS = ["保存", "Save"]


def _find_save_button(page):
    for label in _SAVE_BUTTON_LABELS:
        locator = page.get_by_role("button", name=label, exact=False)
        if locator.count() > 0:
            return locator.first
    return None


def _uncheck_list(page, list_name: str) -> bool:
    """保存パネル内で list_name に一致するリストのチェックを外す。成功したらTrue。"""
    # リスト名の完全一致・部分一致どちらも試す
    candidates = page.get_by_text(list_name, exact=False)
    if candidates.count() == 0:
        return False

    row = candidates.first.locator(
        "xpath=ancestor::*[self::div or self::li][.//input[@type='checkbox'] or .//div[@role='checkbox']][1]"
    )
    checkbox = row.locator("input[type='checkbox'], div[role='checkbox']").first
    if checkbox.count() == 0:
        return False

    checkbox.click(timeout=3000)
    return True


def process_item(page, item: dict, dry_run: bool) -> tuple[bool, str]:
    url = item.get("google_maps_url")
    if not url:
        return False, "google_maps_urlが無いため自動削除不可"

    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(2000)

    if dry_run:
        return True, "dry-run: ページ表示のみ確認"

    save_button = _find_save_button(page)
    if save_button is None:
        return False, "保存ボタンが見つかりませんでした"

    save_button.click(timeout=5000)
    page.wait_for_timeout(1000)

    ok = _uncheck_list(page, item["list_name"])
    # パネルを閉じる(Escapeキー)
    page.keyboard.press("Escape")
    page.wait_for_timeout(500)

    if not ok:
        return False, f"リスト「{item['list_name']}」のチェック解除に失敗しました"
    return True, "削除しました"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", default="data/to_delete.json")
    parser.add_argument(
        "--profile-dir",
        default="data/browser_profile",
        help="ログイン状態を保存する永続プロファイルのディレクトリ",
    )
    parser.add_argument(
        "--failures-out", default="data/delete_failures.json"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="実際には削除せず、各地点のページ表示までを確認する",
    )
    args = parser.parse_args()

    queue_path = Path(args.queue)
    if not queue_path.exists():
        raise SystemExit(f"{queue_path} が見つかりません。先にレビューUIで生成してください。")

    items = json.loads(queue_path.read_text(encoding="utf-8"))
    if not items:
        print("削除対象は0件です。")
        return

    profile_dir = Path(args.profile_dir)
    profile_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(profile_dir), headless=False
        )
        page = context.new_page()
        page.goto("https://www.google.com/maps", wait_until="domcontentloaded")

        input(
            "ブラウザでGoogleアカウントにログインしてください(ログイン済みならそのままでOK)。"
            "準備ができたらこのターミナルでEnterキーを押してください..."
        )

        failures = []
        for i, item in enumerate(items, start=1):
            print(f"[{i}/{len(items)}] {item['list_name']} / {item['name']} を処理中...")
            try:
                ok, message = process_item(page, item, args.dry_run)
            except Exception as exc:  # ベストエフォートのため広く捕捉しログに残す
                ok, message = False, f"例外: {exc}"

            print(f"  -> {'OK' if ok else 'NG'}: {message}")
            if not ok:
                failures.append({**item, "reason": message})

            time.sleep(1.0)

        context.close()

    failures_path = Path(args.failures_out)
    if failures:
        failures_path.parent.mkdir(parents=True, exist_ok=True)
        failures_path.write_text(
            json.dumps(failures, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            f"\n{len(failures)} 件は自動削除できませんでした。"
            f"{failures_path} を確認し、手動でGoogle Mapsから削除してください。"
        )
    else:
        print("\nすべての地点を削除しました。")


if __name__ == "__main__":
    main()
