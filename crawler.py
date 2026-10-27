from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional, Tuple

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
    price: Optional[str] = None
    address: Optional[str] = None

    def to_dict(self) -> Dict:
        return asdict(self)


def fetch_county_codes() -> Dict[str, str]:
    """Fetch COUNTY value->label mapping from the site's county dropdown.

    Returns a dict like {"B": "臺中市", ...} based on live HTML, avoiding hardcoded mistakes.
    """
    headers = {"User-Agent": USER_AGENT}
    url = "https://www.tpkonsale.moj.gov.tw/Estate/Query"
    try:
        resp = requests.get(url, headers=headers, timeout=20)
        resp.raise_for_status()
    except Exception:
        return {}

    soup = BeautifulSoup(resp.text, "html.parser")
    # Try to locate the county <select>. It may have id or name containing 'COUNTY'.
    select = soup.find("select", attrs={"name": "COUNTY"}) or soup.find("select", id=re.compile("county", re.I))
    if not select:
        # Fallback: choose the first select near text '縣市'
        for sel in soup.find_all("select"):
            label_text = sel.get_text(" ", strip=True)
            if "縣市" in label_text:
                select = sel
                break
    if not select:
        return {}

    mapping: Dict[str, str] = {}
    for opt in select.find_all("option"):
        value = opt.get("value")
        label = opt.get_text(strip=True)
        if not value or not label:
            continue
        if label == "縣市":  # skip placeholder
            continue
        mapping[value] = label

    return mapping


def get_session_and_captcha_image(download_dir: Optional[str] = None) -> Tuple[requests.Session, Optional[str]]:
    """Create a session, load the query page, find and download the CAPTCHA image.

    Returns (session, image_path). On failure to locate image, returns (session, None).
    """
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    base_url = "https://www.tpkonsale.moj.gov.tw"
    query_url = f"{base_url}/Estate/Query"
    try:
        resp = session.get(query_url, timeout=20, verify=False)
        resp.raise_for_status()
    except Exception:
        return session, None

    soup = BeautifulSoup(resp.text, "html.parser")
    # Locate captcha <img>
    img = soup.find("img", alt=re.compile("captcha", re.I)) or soup.find("img", title=re.compile("captcha", re.I))
    if not img:
        # fallback: find img under the block that contains label '驗證碼'
        for block in soup.find_all(["div", "span", "p", "label"]):
            if "驗證碼" in block.get_text(" ", strip=True):
                img = block.find("img")
                if img:
                    break
    if not img:
        return session, None

    src = img.get("src")
    if not src:
        return session, None

    # Build absolute URL if needed
    if src.startswith("/"):
        captcha_url = f"{base_url}{src}"
    elif src.startswith("http"):
        captcha_url = src
    else:
        captcha_url = f"{base_url}/{src}"

    try:
        img_resp = session.get(captcha_url, timeout=20, verify=False)
        img_resp.raise_for_status()
    except Exception:
        return session, None

    # Determine save path
    from pathlib import Path
    import base64
    import json
    
    save_dir = Path(download_dir) if download_dir else Path.cwd()
    save_dir.mkdir(parents=True, exist_ok=True)
    img_path = save_dir / "captcha.jpg"
    
    try:
        # Check if response is JSON with base64 encoded image
        try:
            json_data = img_resp.json()
            if "fileContent" in json_data:
                # Decode base64 image
                img_data = base64.b64decode(json_data["fileContent"])
                with open(img_path, "wb") as f:
                    f.write(img_data)
            else:
                # Fallback: write raw content
                with open(img_path, "wb") as f:
                    f.write(img_resp.content)
        except (json.JSONDecodeError, KeyError):
            # Not JSON, write raw content
            with open(img_path, "wb") as f:
                f.write(img_resp.content)
    except Exception:
        return session, None

    return session, str(img_path)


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


def fetch_latest_auction_cases(max_pages: int = 1, *, captcha_value: Optional[str] = None, session: Optional[requests.Session] = None) -> List[Dict]:
    """Fetch auction cases from Taiwan Ministry of Justice auction system."""
    headers = {"User-Agent": USER_AGENT}
    session = session or requests.Session()
    session.headers.update(headers)
    
    # 動態取得縣市代碼，避免硬編碼錯誤
    COUNTY_CODES = fetch_county_codes()
    if not COUNTY_CODES:
        # 若抓不到下拉代碼，退而求其次，以使用者傳來的示例推論（B 代表臺中市）
        COUNTY_CODES = {"B": "臺中市"}
    
    cases: List[AuctionCase] = []
    
    # 遍歷所有縣市
    for county_code, county_name in COUNTY_CODES.items():
        print(f"正在爬取 {county_name} ({county_code}) 的法拍案件...")
        
        for page in range(1, max_pages + 1):
            # Taiwan Ministry of Justice auction system URL
            url = "https://www.tpkonsale.moj.gov.tw/Estate/Query"
            params = {
                "USE_OKPRICE": "N",  # 不使用拍定價格查詢
                "PAGINATION_PAGE_NO": str(page),  # 分頁號碼
                "REQUERY": "false",  # 非重新查詢
                "COUNTY": county_code,  # 縣市代碼
                "AREA": "",  # 鄉鎮市區（空值=全部）
                "EXEC_DEPT_ID": "",  # 執行分署（空值=全部）
                "THE_USE": "",  # 用途（空值=全部）
                "POINTCRO": "",  # 是否點交（空值=全部）
                "AUCTION_TIME": "",  # 拍賣時間（空值=全部）
                "ADDR": "",  # 地址關鍵字（空值=全部）
                "OPEN_BID_TIME_S": "",  # 開標時間-起（空值=全部）
                "OPEN_BID_TIME_E": "",  # 開標時間-迄（空值=全部）
                "RSPRICE_S": "",  # 拍賣底價-起（空值=全部）
                "RSPRICE_E": "",  # 拍賣底價-迄（空值=全部）
                "AREA_NUM_S": "",  # 面積(平方公尺)-起（空值=全部）
                "AREA_NUM_E": "",  # 面積(平方公尺)-迄（空值=全部）
                "PING_S": "",  # 面積(坪)-起（空值=全部）
                "PING_E": "",  # 面積(坪)-迄（空值=全部）
                "SALE_TYPE": "",  # 拍賣類別（空值=全部）
                "OKPRICE_S": "",  # 拍定價格-起（空值=全部）
                "OKPRICE_E": "",  # 拍定價格-迄（空值=全部）
            }
            # CAPTCHA 在網站中是圖形驗證碼，若頁面要求，需先下載圖片並人工/服務解碼。
            # 若呼叫端提供 captcha_value，則一併帶上；否則省略此參數以進行一般列表頁抓取。
            if captcha_value:
                params["CAPTCHA"] = captcha_value
            
            try:
                # 使用 GET 請求，因為表單方法是 GET
                resp = session.get(url, params=params, timeout=20, verify=False)
                resp.raise_for_status()
            except Exception as e:
                print(f"Error fetching {county_name} page {page}: {e}")
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            
            # Find the main results table with class "tb_rwd"
            results_table = soup.find("table", class_="tb_rwd")
            if not results_table:
                continue
                
            # Find all data rows (skip header row)
            rows = results_table.find_all("tr")[1:]  # Skip header
            
            for row in rows:
                cells = row.find_all("td")
                if len(cells) < 6:  # Need at least basic info
                    continue
                    
                try:
                    # Extract case number and department
                    case_info = cells[1].get_text(strip=True)
                    case_number = case_info.split()[0] if case_info else ""
                    department = case_info.split("(")[1].split(")")[0] if "(" in case_info else ""

                    # Extract auction date and round
                    date_info = cells[2].get_text(strip=True)
                    auction_date = date_info.split()[0] if date_info else ""
                    auction_round = date_info.split()[1] if len(date_info.split()) > 1 else ""

                    # Extract description and details
                    description_cell = cells[6] if len(cells) > 6 else cells[-1]
                    description = description_cell.get_text(" ", strip=True)

                    # Extract price and area info
                    price_info = ""
                    area_info = ""
                    if "底價：" in description:
                        price_start = description.find("底價：") + 3
                        price_end = description.find(" ", price_start)
                        if price_end == -1:
                            price_end = description.find("面積", price_start)
                        if price_end > price_start:
                            price_info = description[price_start:price_end]

                    if "面積：" in description:
                        area_start = description.find("面積：") + 3
                        area_end = description.find("平方公尺", area_start)
                        if area_end > area_start:
                            area_info = description[area_start:area_end] + "平方公尺"

                    # Extract address after label or from anchor text
                    address = None
                    # Pattern 1: label
                    m_addr = re.search(r"地址/完整地號：\s*([^\s\u3000]+.*?)\s*(底價|面積|$)", description)
                    if m_addr:
                        address = m_addr.group(1).strip().rstrip("。")
                    if not address:
                        # Pattern 2: any anchor text inside description cell that looks like an address
                        for a in description_cell.find_all("a"):
                            txt = a.get_text(strip=True)
                            if txt and ("市" in txt or "縣" in txt):
                                address = txt
                                break

                    # Create unique case ID
                    case_id = f"{case_number}_{county_code}_{page}_{len(cases)}"

                    # Extract location from description (support all counties)
                    location = ""
                    for county in COUNTY_CODES.values():
                        if county in description:
                            location_start = description.find(county)
                            location_end = description.find(" ", location_start + len(county))
                            if location_end == -1:
                                location_end = description.find("底價", location_start)
                            if location_end > location_start:
                                location = description[location_start:location_end]
                            break

                    case = AuctionCase(
                        case_id=case_id,
                        title=(address or (description[:100] + "..." if len(description) > 100 else description)),
                        court=department,
                        location=location,
                        auction_date=auction_date,
                        link=f"https://www.tpkonsale.moj.gov.tw/Estate/Query?CASE_NO={case_number}",
                        price=price_info if price_info else None,
                        address=address,
                    )

                    cases.append(case)

                except Exception as e:
                    print(f"Error parsing row in {county_name}: {e}")
                    continue

    print(f"總共爬取到 {len(cases)} 筆案件")
    
    # Deduplicate by case_id, keep first occurrence
    seen = set()
    unique_cases: List[AuctionCase] = []
    for c in cases:
        if c.case_id in seen:
            continue
        seen.add(c.case_id)
        unique_cases.append(c)

    return [c.to_dict() for c in unique_cases]


def fetch_latest_auction_cases_with_captcha(max_pages: int = 1, *, download_dir: Optional[str] = None) -> Tuple[List[Dict], Optional[str]]:
    """Helper that downloads CAPTCHA, returns (cases, captcha_image_path).

    Flow:
      1) Create session and download captcha image to download_dir.
      2) Caller should solve captcha and provide the text back to call fetch_latest_auction_cases(..., captcha_value=..., session=session).
    """
    session, img_path = get_session_and_captcha_image(download_dir)
    if not img_path:
        # Even without captcha, try a fetch (some listing views may not require it)
        cases = fetch_latest_auction_cases(max_pages=max_pages, session=session)
        return cases, None
    # Return empty result with the captcha image path for manual solving
    return [], img_path


