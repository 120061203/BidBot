#!/usr/bin/env python3
"""
測試爬蟲功能的腳本
"""
from crawler import get_session_and_captcha_image, fetch_latest_auction_cases
import json

def test_crawler():
    print('=== BidBot 爬蟲測試 ===')
    
    # 1. 測試驗證碼下載
    print('1. 下載驗證碼圖片...')
    session, captcha_path = get_session_and_captcha_image(download_dir='./captcha')
    
    if captcha_path:
        print(f'✅ 驗證碼圖片已下載: {captcha_path}')
        print('請查看圖片並記住驗證碼內容')
        
        # 2. 測試不帶驗證碼的爬取
        print('\n2. 測試不帶驗證碼爬取...')
        cases_no_captcha = fetch_latest_auction_cases(max_pages=1, session=session)
        print(f'不帶驗證碼爬取到 {len(cases_no_captcha)} 筆案件')
        
        # 3. 測試帶驗證碼的爬取（使用測試值）
        print('\n3. 測試帶驗證碼爬取...')
        test_captcha = 'TEST123'  # 測試用驗證碼
        print(f'使用測試驗證碼: {test_captcha}')
        
        cases_with_captcha = fetch_latest_auction_cases(
            max_pages=1, 
            captcha_value=test_captcha, 
            session=session
        )
        print(f'帶驗證碼爬取到 {len(cases_with_captcha)} 筆案件')
        
        # 4. 顯示結果
        all_cases = cases_no_captcha + cases_with_captcha
        print(f'\n總共爬取到 {len(all_cases)} 筆案件')
        
        if all_cases:
            print('\n前3筆案件範例:')
            for i, case in enumerate(all_cases[:3]):
                print(f'\n案件 {i+1}:')
                print(f'  案號: {case.get("case_id", "N/A")}')
                print(f'  標題: {case.get("title", "N/A")[:80]}...')
                print(f'  法院: {case.get("court", "N/A")}')
                print(f'  地點: {case.get("location", "N/A")}')
                print(f'  拍賣日期: {case.get("auction_date", "N/A")}')
        else:
            print('未找到任何案件')
            print('可能原因:')
            print('- 網站需要正確的驗證碼')
            print('- 網站結構已改變')
            print('- 網路連線問題')
    else:
        print('❌ 無法下載驗證碼圖片')

if __name__ == '__main__':
    test_crawler()
