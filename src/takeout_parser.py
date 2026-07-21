"""Google Takeoutの「マップ(自分の場所)」エクスポートを解析するモジュール。

Takeoutで「保存済み」データをJSON形式でエクスポートすると、
`Takeout/マップ（自分の場所）/` 以下に、リストごとに1つのJSONファイル
（GeoJSON FeatureCollection形式）が生成される。
例: 「お気に入り.json」「行きたい場所.json」「Saved Places.json」など。

このモジュールはそのディレクトリを走査し、各リストの地点情報を
共通の Place 形式に変換する。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Optional

# 地点リストではない付随ファイル（走査対象から除外する）
_IGNORE_FILENAMES = {
    "reviews.json",
    "photos.json",
    "commute settings.json",
    "aggregated.json",
}

_CID_PATTERN = re.compile(r"[?&]cid=(\d+)")


@dataclass
class Place:
    """1つの保存地点を表す。"""

    list_name: str
    name: str
    address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    google_maps_url: Optional[str] = None
    cid: Optional[str] = field(default=None)

    def key(self) -> str:
        """レポート/削除キュー内で地点を一意に識別するためのキー。"""
        return f"{self.list_name}::{self.name}::{self.lat}::{self.lng}"


def _extract_cid(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    m = _CID_PATTERN.search(url)
    return m.group(1) if m else None


def _parse_feature_collection(list_name: str, data: dict) -> Iterator[Place]:
    for feature in data.get("features", []):
        props = feature.get("properties", {})
        location = props.get("location", {})
        geometry = feature.get("geometry", {}) or {}
        coords = geometry.get("coordinates") or [None, None]
        lng, lat = (coords + [None, None])[:2]

        name = location.get("name") or props.get("Title") or props.get("title")
        if not name:
            # 名前が取れない地点は判定不能なのでスキップ
            continue

        address = location.get("address")
        url = props.get("google_maps_url") or props.get("Google Maps URL")

        yield Place(
            list_name=list_name,
            name=name,
            address=address,
            lat=lat,
            lng=lng,
            google_maps_url=url,
            cid=_extract_cid(url),
        )


def parse_takeout_dir(takeout_dir: str | Path) -> list[Place]:
    """Takeoutエクスポートのディレクトリを解析し、Placeのリストを返す。

    takeout_dir には「マップ（自分の場所）」フォルダ（あるいはそれを含む
    親ディレクトリ）を指定する。配下の *.json を再帰的に探索する。
    """
    takeout_dir = Path(takeout_dir)
    if not takeout_dir.exists():
        raise FileNotFoundError(f"Takeoutディレクトリが見つかりません: {takeout_dir}")

    places: list[Place] = []
    for json_path in sorted(takeout_dir.rglob("*.json")):
        if json_path.name.lower() in _IGNORE_FILENAMES:
            continue

        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue

        if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
            continue

        list_name = json_path.stem
        places.extend(_parse_feature_collection(list_name, data))

    return places
