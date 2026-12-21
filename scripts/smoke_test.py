#!/usr/bin/env python3
"""LuckyGo 全站前端煙霧測試與壞鏈檢查（Playwright 無頭瀏覽器）。

檢查項目：
1. 靜態檢查：全站所有根目錄 *.html 的本地 href 不可指向不存在的檔案；
   index.html 內所有 onclick 函式皆必須有定義。
2. 執行期檢查：以無頭瀏覽器開啟全站全部 15 個公開頁面，確認零未捕獲 JS 例外（pageerror）。
3. 互動檢查：index.html 必須正確渲染活動卡片（.event-card > 0），且點擊三大快捷專區與
   星期智慧置頂條按鈕皆須順利開啟 #quickPromoModal。
"""

import http.server
import os
import re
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


def check_static_links_and_handlers():
    broken_links = []
    root_htmls = sorted(f for f in os.listdir(REPO_DIR) if f.endswith(".html"))

    for fname in root_htmls:
        txt = open(os.path.join(REPO_DIR, fname), encoding="utf-8").read()
        for m in re.finditer(r'href="([^"]+)"', txt):
            href = m.group(1).strip()
            if (
                not href
                or href.startswith(("#", "http://", "https://", "mailto:", "tel:", "javascript:", "data:", "${", "' +"))
                or "${" in href
            ):
                continue
            path = href.split("?")[0].split("#")[0].lstrip("./")
            if path and not os.path.exists(os.path.join(REPO_DIR, path)):
                broken_links.append((fname, href))

    if broken_links:
        raise AssertionError(f"發現失效本地連結: {broken_links}")
    print(f"✅ 靜態壞鏈檢查通過（共檢查 {len(root_htmls)} 個 HTML 檔，0 壞鏈）")

    index_html = open(os.path.join(REPO_DIR, "index.html"), encoding="utf-8").read()
    builtins = {"window", "document", "history", "location", "alert", "confirm", "event", "if"}
    onclicks = {m.group(1) for m in re.finditer(r'onclick="([a-zA-Z_$][a-zA-Z0-9_$]*)\s*\(', index_html)}
    missing_fns = [
        fn for fn in sorted(onclicks - builtins)
        if not re.search(rf"(?:function\s+{fn}\s*\(|window\.{fn}\s*=|(?:const|let|var)\s+{fn}\s*=)", index_html)
    ]
    if missing_fns:
        raise AssertionError(f"index.html 發現未定義 onclick 函式: {missing_fns}")
    print(f"✅ index.html 按鈕函式檢查通過（共 {len(onclicks)} 個函式）")

    return root_htmls


def run_smoke_tests():
    root_htmls = check_static_links_and_handlers()

    from playwright.sync_api import sync_playwright

    httpd, port = start_server()
    base_url = f"http://127.0.0.1:{port}"
    pages = [f"/{f}" for f in root_htmls]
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
                page.wait_for_timeout(1000)
                page.remove_listener("pageerror", handler)

                if page_errors:
                    all_errors.append(f"{path} 出現未捕獲 JS 錯誤: {page_errors}")
                else:
                    print(f"✅ {path} 載入無 JS 例外")

                if path == "/index.html":
                    card_cnt = page.locator(".event-card").count()
                    assert card_cnt > 0, "index.html 未渲染任何 .event-card"
                    print(f"✅ index.html 已渲染 {card_cnt} 張活動卡片")

                    for selector in [".promo-fastfood", ".promo-drinks", ".promo-supermarket"]:
                        page.locator(selector).click()
                        page.wait_for_timeout(250)
                        assert page.locator("#quickPromoModal.open").count() > 0, f"點擊 {selector} 後 #quickPromoModal 未開啟"
                        page.evaluate("closeQuickPromo()")
                        page.wait_for_timeout(150)
                    print("✅ 三大快捷專區按鈕點擊＆彈窗正常")

                    banner_btns = page.locator("#weekdaySmartBanner button")
                    if banner_btns.count() > 0:
                        banner_btns.first.click()
                        page.wait_for_timeout(250)
                        assert page.locator("#quickPromoModal.open").count() > 0, "點擊 #weekdaySmartBanner 按鈕後 #quickPromoModal 未開啟"
                        page.evaluate("closeQuickPromo()")
                        print("✅ 星期智慧置頂按鈕點擊＆彈窗正常")

            browser.close()
    finally:
        httpd.shutdown()

    if all_errors:
        for msg in all_errors:
            print("❌", msg)
        sys.exit(1)
    print(f"🎉 全站煙霧測試（{len(pages)} 頁＋壞鏈掃描）全數通過！")


if __name__ == "__main__":
    run_smoke_tests()
