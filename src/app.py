"""レビュー用ローカルWebアプリ。

build_report.py が生成した report.json をリストごとに一覧表示し、
削除したい地点にチェックを入れて「選択した地点を削除キューに追加」を
押すと、data/to_delete.json に選択内容を書き出す。

実際にGoogle Mapsから削除する処理は deleter.py が担当する
（このアプリ自体はGoogle Mapsを直接操作しない）。

使い方:
    python -m src.app --report data/report.json --out data/to_delete.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from flask import Flask, redirect, render_template, request, url_for

app = Flask(__name__)

_STATUS_LABELS = {
    "OPERATIONAL": "営業中",
    "CLOSED_TEMPORARILY": "一時休業",
    "CLOSED_PERMANENTLY": "閉業",
    "NOT_FOUND": "地点が見つかりません",
    "UNKNOWN": "不明",
}

_DEFAULT_CHECKED_STATUSES = {"CLOSED_PERMANENTLY"}

# argparseで受け取ったパスをFlaskのルートハンドラからも参照できるよう保持
_state: dict[str, Path] = {}


def _status_label(status: str) -> str:
    if status in _STATUS_LABELS:
        return _STATUS_LABELS[status]
    if status.startswith("ERROR"):
        return f"エラー ({status})"
    return status


def _load_report() -> dict:
    report_path = _state["report_path"]
    if not report_path.exists():
        return {"lists": {}}
    return json.loads(report_path.read_text(encoding="utf-8"))


@app.route("/", methods=["GET"])
def index():
    report = _load_report()
    lists = []
    for list_name, places in report.get("lists", {}).items():
        for place in places:
            place["status_label"] = _status_label(place["business_status"])
            place["default_checked"] = (
                place["business_status"] in _DEFAULT_CHECKED_STATUSES
            )
        lists.append({"list_name": list_name, "places": places})

    lists.sort(key=lambda l: l["list_name"])
    return render_template("report.html", lists=lists)


@app.route("/generate", methods=["POST"])
def generate():
    report = _load_report()
    selected_keys = set(request.form.getlist("place_key"))

    to_delete = []
    for list_name, places in report.get("lists", {}).items():
        for place in places:
            if place["place_key"] in selected_keys:
                to_delete.append(
                    {
                        "place_key": place["place_key"],
                        "list_name": place["list_name"],
                        "name": place["name"],
                        "address": place.get("address"),
                        "google_maps_url": place.get("google_maps_url"),
                        "business_status": place["business_status"],
                    }
                )

    out_path = _state["out_path"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(to_delete, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return redirect(url_for("generated", count=len(to_delete)))


@app.route("/generated")
def generated():
    count = request.args.get("count", "0")
    out_path = _state["out_path"]
    return (
        f"<p>{count} 件を削除キュー ({out_path}) に書き出しました。</p>"
        f'<p><a href="{url_for("index")}">一覧に戻る</a></p>'
        "<p>次に以下を実行して、実際にGoogle Mapsから削除してください:</p>"
        f"<pre>python -m src.deleter --queue {out_path}</pre>"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", default="data/report.json")
    parser.add_argument("--out", default="data/to_delete.json")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()

    _state["report_path"] = Path(args.report)
    _state["out_path"] = Path(args.out)

    if not _state["report_path"].exists():
        raise SystemExit(
            f"{_state['report_path']} が見つかりません。先に build_report.py を実行してください。"
        )

    app.run(host="127.0.0.1", port=args.port, debug=False)


if __name__ == "__main__":
    main()
