# LuckyGo 台灣生活抽獎誌

> 集結台灣真實品牌抽獎、買一送一、速食隱藏優惠碼、壽星好康攻略、百貨優惠公告與全台 30,000+ 門市互動地圖的一站式省錢平台。
> **正式網址**：https://luckygo-b74.pages.dev/ ｜ 完整維運與架構說明請見 [HANDOVER.md](./HANDOVER.md)

---

## 核心功能與頁面

- **[index.html](./index.html)｜抽獎與省錢總覽**：收錄全台有效官方活動（買一送一、免消費即抽、發票換禮券、抽機票／iPhone／家電、百貨公告），支援 `/?event=` 活動直達、`/?promo=supermarket|drinks|fastfood|restaurant` 專區直開，以及免資料庫 **「📦 打包清單分享（`/?list=id1,id2,id3`）」**。
- **[nearby-deals.html](./nearby-deals.html)｜附近找好康互動地圖**：預載 30,399 間台灣連鎖門市＋百貨專館地標（涵蓋 89 品牌），支援地址搜尋、GPS 與點擊地圖選點，自動框選搜尋半徑圓與跨區門市抽樣。
- **[birthday-monthly.html](./birthday-monthly.html)｜當月壽星攻略＆排行程地圖**：67+ 筆壽星優惠、22 縣市與門檻篩選、註冊死線提醒、商圈推薦與 Google Maps 多點路線規劃。
- **[share.html](./share.html)｜站長推廣文案後台**：內建「Threads 固定儀式感欄目（每月 28 號／每週日／每週四）」、11 款 Threads 文案與 10 款 FB／Dcard 文案（含 SOGO／新光三越／誠品／京站百貨精華產生器）。
- **其他專區**：[bogo-monthly.html](./bogo-monthly.html)、[coupons.html](./coupons.html)、[invoice-deals.html](./invoice-deals.html)、[payment-deals.html](./payment-deals.html)、[brand.html](./brand.html)、[calendar.html](./calendar.html)、[community.html](./community.html)、[contact.html](./contact.html)。

---

## 自動化腳本與排程

- [scripts/crawler.py](./scripts/crawler.py) ＋ [scripts/build_ssg.py](./scripts/build_ssg.py)：每日由 [daily-update.yml](./.github/workflows/daily-update.yml) 自動執行，抓取品牌官網（含 SOGO／新光三越／京站／誠品）、Epic Games 與各大通路優惠，並生成 `events.json`、`data.js`、`sitemap.xml`、`feed.xml` 與 `event/*.html`。
- [scripts/build_stores.py](./scripts/build_stores.py)：每月由 [build-stores.yml](./.github/workflows/build-stores.yml) 更新靜態門市圖資 [assets/stores-tw.json](./assets/stores-tw.json)（內建合併保護防止限流掉筆數）。
- [scripts/send_weekly_digest.py](./scripts/send_weekly_digest.py)：每週一由 [weekly-digest.yml](./.github/workflows/weekly-digest.yml) 自動發送好康週報。

---

## 本機預覽

```bash
cd /Users/sheldonair/.gemini/antigravity/scratch/lucky-draw-tw
python3 -m http.server 8080
# 瀏覽器開啟 http://localhost:8080
```

## 贊助商申請與品牌合作

- 聯絡信箱：`scottsherlockwholmes@gmail.com`（合作方案詳見 [contact.html](./contact.html)）
