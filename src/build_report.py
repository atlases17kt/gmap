"""Takeoutエクスポートを解析し、Places APIで営業状態を判定してレポートを作る CLI。

使い方:
    python -m src.build_report \\
        --takeout-dir data/takeout \\
        --api-key $GOOGLE_PLACES_API_KEY \\
        --out data/report.json
"""
from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict
from pathlib import Path

from .places_checker import check_places
from .takeout_parser import parse_takeout_dir

# 実質的に閉業扱いにする businessStatus / 判定不能ステータス
_CLOSED_STATUSES = {"CLOSED_PERMANENTLY"}
_ATTENTION_STATUSES = {"CLOSED_PERMANENTLY", "CLOSED_TEMPORARILY", "NOT_FOUND"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--takeout-dir",
        required=True,
        help="Takeoutの「マップ（自分の場所）」フォルダへのパス",
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("GOOGLE_PLACES_API_KEY"),
        help="Places API (New) のAPIキー（未指定時は環境変数 GOOGLE_PLACES_API_KEY を使用）",
    )
    parser.add_argument(
        "--out", default="data/report.json", help="出力するレポートJSONのパス"
    )
    parser.add_argument(
        "--cache",
        default="data/places_cache.json",
        help="Places APIの判定結果キャッシュファイル",
    )
    args = parser.parse_args()

    if not args.api_key:
        raise SystemExit(
            "Places APIキーが指定されていません。--api-key か環境変数 "
            "GOOGLE_PLACES_API_KEY を設定してください。"
        )

    places = parse_takeout_dir(args.takeout_dir)
    if not places:
        raise SystemExit(
            "地点が1件も見つかりませんでした。--takeout-dir の指定を確認してください。"
        )

    print(f"{len(places)} 件の地点を検出しました。Places APIで判定します...")
    statuses = check_places(places, args.api_key, args.cache)

    attention = [s for s in statuses if s.business_status in _ATTENTION_STATUSES]
    print(f"要確認: {len(attention)} 件 (閉業/一時休業/未検出)")

    lists: dict[str, list[dict]] = {}
    for status in statuses:
        lists.setdefault(status.list_name, []).append(asdict(status))

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"lists": lists}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"レポートを {out_path} に出力しました。")


if __name__ == "__main__":
    main()
