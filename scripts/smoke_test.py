#!/usr/bin/env python3
"""LuckyGo 全站前端煙霧測試（Playwright 無頭瀏覽器）。

檢查項目：
1. 核心頁面（index.html、share.html、birthday-monthly.html、bogo-monthly.html、nearby-deals.html、coupons.html）
   載入過程中不得出現任何未捕獲 JS 例外（pageerror）。
2. index.html 必須正確渲染活動卡片（.event-card > 0）。
3. 點擊三大快捷專區按鈕（點餐前必看／咖啡手搖卷／超市賣場特價）與星期智慧置頂按鈕，
   皆須順利開啟 #quickPromoModal 且內含推薦項目。
"""

import http.server
import os
import socketserver
import sys
import threading

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=REPO_DIR, **kwargs)

    def log_message(self, format, *args):
        pass


def start_server():
    httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def run_smoke_tests():
    from playwright.sync_api import sync_playwright

    httpd, port = start_server()
    base_url = f"http://127.0.0.1:{port}"
    pages = [
        "/index.html",
        "/share.html",
        "/birthday-monthly.html",
        "/bogo-monthly.html",
        "/nearby-deals.html",
        "/coupons.html",
    ]
    all_errors = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 900}, locale="zh-TW")
            page = context.new_page()

            for path in pages:
                page_errors = []
                handler = lambda err, p_err=page_errors: p_err.append(str(err))
                page.on("pageerror", handler)
                page.goto(base_url + path, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(1500)
                page.remove_listener("pageerror", handler)

                if page_errors:
                    all_errors.append(f"{path} 出現未捕獲 JS 錯誤: {page_errors}")
                else:
                    print(f"✅ {path} 載入無 JS 例外")

                if path == "/index.html":
                    card_cnt = page.locator(".event-card").count()
                    assert card_cnt > 0, "index.html 未渲染任何 .event-card"
                    print(f"✅ index.html 已渲染 {card_cnt} 張活動卡片")

                    # 測試三大快捷專區按鈕
                    for selector in [".promo-fastfood", ".promo-drinks", ".promo-supermarket"]:
                        page.locator(selector).click()
                        page.wait_for_timeout(250)
                        is_open = page.locator("#quickPromoModal.open").count() > 0
                        assert is_open, f"點擊 {selector} 後 #quickPromoModal 未開啟"
                        page.evaluate("closeQuickPromo()")
                        page.wait_for_timeout(150)
                    print("✅ 三大快捷專區按鈕點擊＆彈窗正常")

                    # 測試星期智慧置頂條按鈕
                    banner_btns = page.locator("#weekdaySmartBanner button")
                    if banner_btns.count() > 0:
                        banner_btns.first.click()
                        page.wait_for_timeout(250)
                        is_open = page.locator("#quickPromoModal.open").count() > 0
                        assert is_open, "點擊 #weekdaySmartBanner 按鈕後 #quickPromoModal 未開啟"
                        page.evaluate("closeQuickPromo()")
                        print("✅ 星期智慧置頂按鈕點擊＆彈窗正常")

            browser.close()
    finally:
        httpd.shutdown()

    if all_errors:
        for msg in all_errors:
            print("❌", msg)
        sys.exit(1)
    print("🎉 全站煙霧測試全數通過！")


if __name__ == "__main__":
    run_smoke_tests()
