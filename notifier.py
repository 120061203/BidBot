from __future__ import annotations

import asyncio
from typing import List, Dict, Optional

from telegram import Bot


def format_case_message(case: Dict) -> str:
    lines = []
    title = case.get("title") or "(無標題)"
    lines.append(f"🏛️ {title}")
    if case.get("court"):
        lines.append(f"法院：{case['court']}")
    if case.get("location"):
        lines.append(f"地點：{case['location']}")
    if case.get("auction_date"):
        lines.append(f"拍賣日期：{case['auction_date']}")
    if case.get("link"):
        lines.append(f"連結：{case['link']}")
    return "\n".join(lines)


async def send_case_updates(
    bot_token: str,
    chat_id: str,
    new_cases: List[Dict],
    heartbeat_message: Optional[str] = None,
) -> None:
    bot = Bot(token=bot_token)

    if not new_cases and heartbeat_message:
        await bot.send_message(chat_id=chat_id, text=heartbeat_message)
        return

    if not new_cases:
        return

    # Send a header then individual items to avoid Telegram message length limits
    header = f"今日新增法拍案件共 {len(new_cases)} 筆："
    await bot.send_message(chat_id=chat_id, text=header)

    # Send items sequentially to keep order; can be batched if needed
    for case in new_cases:
        text = format_case_message(case)
        await bot.send_message(chat_id=chat_id, text=text, disable_web_page_preview=False)


