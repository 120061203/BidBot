import json
import os
from datetime import datetime
from pathlib import Path
from typing import List, Dict

from flask import Flask, jsonify, send_from_directory, request

from crawler import fetch_latest_auction_cases


BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
LATEST_FILE = DATA_DIR / "latest.json"

app = Flask(__name__, static_folder=str(BASE_DIR / "static"))


def ensure_dirs() -> None:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def load_json(path: Path) -> List[Dict]:
    if not path.exists():
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_json(path: Path, data: List[Dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def take_snapshot() -> List[Dict]:
    ensure_dirs()
    # Note: For production, pass real captcha if required
    cases = fetch_latest_auction_cases(max_pages=1)
    today = datetime.now().strftime("%Y-%m-%d")
    snapshot_path = SNAPSHOT_DIR / f"{today}.json"
    save_json(LATEST_FILE, cases)
    save_json(snapshot_path, cases)
    return cases


@app.route("/api/latest")
def api_latest():
    ensure_dirs()
    refresh = request.args.get("refresh") in {"1", "true", "yes"}
    data = load_json(LATEST_FILE)
    if refresh or not data:
        data = take_snapshot()
    return jsonify({"date": datetime.now().strftime("%Y-%m-%d"), "count": len(data), "items": data})


@app.route("/api/history")
def api_history():
    ensure_dirs()
    history = []
    for file in sorted(SNAPSHOT_DIR.glob("*.json")):
        history.append({
            "date": file.stem,
            "count": len(load_json(file)),
            "file": file.name,
        })
    return jsonify({"history": history})


@app.route("/api/history/<date_str>")
def api_history_date(date_str: str):
    ensure_dirs()
    path = SNAPSHOT_DIR / f"{date_str}.json"
    if not path.exists():
        return jsonify({"error": "not_found"}), 404
    data = load_json(path)
    return jsonify({"date": date_str, "count": len(data), "items": data})


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/static/<path:filename>")
def static_files(filename: str):
    return send_from_directory(app.static_folder, filename)


if __name__ == "__main__":
    ensure_dirs()
    port = int(os.getenv("PORT", "8080"))
    app.run(host="0.0.0.0", port=port)


