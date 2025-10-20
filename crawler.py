from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional

import requests
from bs4 import BeautifulSoup


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/122.0.0.0 Safari/537.36"
)


@dataclass
class AuctionCase:
    case_id: str
    title: str
    court: Optional[str]
    location: Optional[str]
    auction_date: Optional[str]
    link: Optional[str]

    def to_dict(self) -> Dict:
        return asdict(self)


def parse_case_item(item) -> Optional[AuctionCase]:
    # The structure of the Judiciary auction site may vary; this parser uses heuristics
    link_tag = item.select_one("a")
    title = link_tag.get_text(strip=True) if link_tag else item.get_text(strip=True)
    href = link_tag["href"] if link_tag and link_tag.has_attr("href") else None

    # Extract a pseudo ID from link or text to act as unique key
    candidate_id = None
    if href:
        m = re.search(r"id=(\d+)|caseNo=([\w-]+)|case=([\w-]+)", href)
        if m:
            candidate_id = next(g for g in m.groups() if g)
    if not candidate_id:
        # fallback: slug of title
        candidate_id = re.sub(r"\W+", "-", title).strip("-")[:64]

    # Try to find court/location/date info in sibling spans/divs
    text_blob = item.get_text(" | ", strip=True)
    court = None
    location = None
    auction_date = None

    # Heuristics: look for date patterns
    m_date = re.search(r"(\d{4}[/-]\d{1,2}[/-]\d{1,2})", text_blob)
    if m_date:
        auction_date = m_date.group(1)

    # Look for keywords (Chinese)
    if "法院" in text_blob:
        court = re.search(r"([\u4e00-\u9fa5A-Za-z]+法院)", text_blob)
        court = court.group(1) if court else None
    if "地點" in text_blob or "座落" in text_blob:
        m_loc = re.search(r"(地點|座落)[：: ]?([^|]+)", text_blob)
        if m_loc:
            location = m_loc.group(2).strip()

    return AuctionCase(
        case_id=candidate_id,
        title=title,
        court=court,
        location=location,
        auction_date=auction_date,
        link=href,
    )


def fetch_latest_auction_cases(max_pages: int = 1) -> List[Dict]:
    # Placeholder: public Judiciary auction listing
    # If the site changes, update selectors accordingly.
    headers = {"User-Agent": USER_AGENT}

    cases: List[AuctionCase] = []
    for page in range(1, max_pages + 1):
        # Example URL pattern; adjust if needed
        # Official site example: https://aomp.judicial.gov.tw/pxweb/...
        # For a more stable approach, you might rely on the Court Auction Announcement System
        # However, we avoid hard-failing if response differs.
        url = "https://law.judicial.gov.tw/FJUD/FJUDQRY01_1.aspx"  # Fallback page
        try:
            resp = requests.get(url, headers=headers, timeout=20)
            resp.raise_for_status()
        except Exception:
            continue

        soup = BeautifulSoup(resp.text, "html.parser")

        # The real site layout may be complex; use broad selectors as fallback
        candidate_items = soup.select(".list a, .news a, a")
        if not candidate_items:
            continue

        # Parse top N items from the page to simulate latest
        for a_tag in candidate_items[:20]:
            case = parse_case_item(a_tag)
            if case:
                cases.append(case)

        # Stop early if we collected enough
        if cases:
            break

    # Deduplicate by case_id, keep first occurrence
    seen = set()
    unique_cases: List[AuctionCase] = []
    for c in cases:
        if c.case_id in seen:
            continue
        seen.add(c.case_id)
        unique_cases.append(c)

    return [c.to_dict() for c in unique_cases]


