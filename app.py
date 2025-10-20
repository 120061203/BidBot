import asyncio
import json
import os
from datetime import datetime
from pathlib import Path
from typing import List, Dict

import pytz
import schedule

from crawler import fetch_latest_auction_cases
from notifier import send_case_updates


DATA_FILE_PATH = Path(__file__).parent / "data.json"
TIMEZONE = pytz.timezone("Asia/Taipei")


def load_cached_cases() -> List[Dict]:
    if not DATA_FILE_PATH.exists():
        return []
    try:
        with open(DATA_FILE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
            return []
    except Exception:
        return []


def save_cached_cases(cases: List[Dict]) -> None:
    with open(DATA_FILE_PATH, "w", encoding="utf-8") as f:
        json.dump(cases, f, ensure_ascii=False, indent=2)


def diff_new_cases(latest: List[Dict], cached: List[Dict]) -> List[Dict]:
    cached_ids = {c.get("case_id") for c in cached}
    return [c for c in latest if c.get("case_id") not in cached_ids]


def job_run_once() -> None:
    bot_token = os.getenv("BOT_TOKEN")
    chat_id = os.getenv("CHAT_ID")

    if not bot_token or not chat_id:
        print("[BidBot] Missing BOT_TOKEN or CHAT_ID in environment. Skipping run.")
        return

    print(f"[BidBot] Job started at {datetime.now(TIMEZONE).strftime('%Y-%m-%d %H:%M:%S %Z')}")

    latest_cases = fetch_latest_auction_cases(max_pages=1)
    cached_cases = load_cached_cases()
    new_cases = diff_new_cases(latest_cases, cached_cases)

    if not new_cases:
        # Still send a heartbeat message once a day to confirm bot is alive
        message = "今日無新的法拍案件更新。"
        asyncio.run(send_case_updates(bot_token, chat_id, [], heartbeat_message=message))
        print("[BidBot] No new cases.")
        return

    # Send updates via Telegram
    asyncio.run(send_case_updates(bot_token, chat_id, new_cases))

    # Update cache: replace with latest snapshot to avoid re-sending
    save_cached_cases(latest_cases)
    print(f"[BidBot] Sent {len(new_cases)} new case(s) to Telegram and updated cache.")


def main() -> None:
    run_time_local = os.getenv("RUN_AT", "09:00")  # HH:MM in Asia/Taipei
    print(f"[BidBot] Scheduling daily job at {run_time_local} Asia/Taipei")
    schedule.every().day.at(run_time_local).do(job_run_once)

    # Immediate run on startup (optional). Comment out if not desired.
    job_run_once()

    while True:
        schedule.run_pending()
        # Sleep duration kept small to stay responsive; schedule controls cadence
        # Avoid busy-waiting; schedule doesn't expose next run without polling.
        import time
        time.sleep(1)


if __name__ == "__main__":
    main()


