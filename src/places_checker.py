"""Places API (New) を使って地点の営業状態を確認するモジュール。

各 Place について Text Search (POST https://places.googleapis.com/v1/places:searchText)
を呼び出し、名前・住所・座標から最も一致度の高い候補を1件取得し、
businessStatus (OPERATIONAL / CLOSED_TEMPORARILY / CLOSED_PERMANENTLY) を判定する。

API呼び出し結果はローカルにキャッシュし、同じ地点への再判定でAPI課金が
発生しないようにする。
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

import requests

from .takeout_parser import Place

_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
_FIELD_MASK = (
    "places.id,places.displayName,places.businessStatus,places.formattedAddress"
)
_LOCATION_BIAS_RADIUS_M = 300.0
_REQUEST_INTERVAL_SEC = 0.05  # 簡易レートリミット


@dataclass
class PlaceStatus:
    place_key: str
    list_name: str
    name: str
    address: Optional[str]
    lat: Optional[float]
    lng: Optional[float]
    google_maps_url: Optional[str]
    matched_place_id: Optional[str]
    matched_name: Optional[str]
    business_status: str  # OPERATIONAL / CLOSED_TEMPORARILY / CLOSED_PERMANENTLY / NOT_FOUND / ERROR


def _load_cache(cache_path: Path) -> dict:
    if cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))
    return {}


def _save_cache(cache_path: Path, cache: dict) -> None:
    cache_path.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _query_place(place: Place, api_key: str) -> dict:
    query_text = place.name if not place.address else f"{place.name} {place.address}"
    body: dict = {"textQuery": query_text}

    if place.lat is not None and place.lng is not None:
        body["locationBias"] = {
            "circle": {
                "center": {"latitude": place.lat, "longitude": place.lng},
                "radius": _LOCATION_BIAS_RADIUS_M,
            }
        }

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": _FIELD_MASK,
    }

    resp = requests.post(_SEARCH_URL, json=body, headers=headers, timeout=15)
    resp.raise_for_status()
    return resp.json()


def check_place(place: Place, api_key: str) -> PlaceStatus:
    """1地点についてPlaces APIへ問い合わせ、営業状態を返す。"""
    try:
        data = _query_place(place, api_key)
    except requests.RequestException as exc:
        return PlaceStatus(
            place_key=place.key(),
            list_name=place.list_name,
            name=place.name,
            address=place.address,
            lat=place.lat,
            lng=place.lng,
            google_maps_url=place.google_maps_url,
            matched_place_id=None,
            matched_name=None,
            business_status=f"ERROR: {exc}",
        )

    results = data.get("places", [])
    if not results:
        return PlaceStatus(
            place_key=place.key(),
            list_name=place.list_name,
            name=place.name,
            address=place.address,
            lat=place.lat,
            lng=place.lng,
            google_maps_url=place.google_maps_url,
            matched_place_id=None,
            matched_name=None,
            business_status="NOT_FOUND",
        )

    top = results[0]
    return PlaceStatus(
        place_key=place.key(),
        list_name=place.list_name,
        name=place.name,
        address=place.address,
        lat=place.lat,
        lng=place.lng,
        google_maps_url=place.google_maps_url,
        matched_place_id=top.get("id"),
        matched_name=(top.get("displayName") or {}).get("text"),
        business_status=top.get("businessStatus", "UNKNOWN"),
    )


def check_places(
    places: list[Place], api_key: str, cache_path: str | Path
) -> list[PlaceStatus]:
    """複数地点をまとめて判定する。キャッシュ済みの地点はAPIを呼ばない。"""
    cache_path = Path(cache_path)
    cache = _load_cache(cache_path)
    statuses: list[PlaceStatus] = []

    for place in places:
        key = place.key()
        if key in cache:
            statuses.append(PlaceStatus(**cache[key]))
            continue

        status = check_place(place, api_key)
        cache[key] = asdict(status)
        statuses.append(status)
        _save_cache(cache_path, cache)
        time.sleep(_REQUEST_INTERVAL_SEC)

    return statuses
