#!/usr/bin/env python3
"""
LuckyGo 台灣生活抽獎誌 — 每週精選好康週報產生與發送腳本
支援：
1. --dry-run 模式：僅產生 HTML 與 LINE 純文字預覽檔（不實際發信）
2. Email 發送：支援 Resend API (RESEND_API_KEY) 或 Gmail SMTP (SMTP_USER / SMTP_PASS)
3. LINE 推播：支援訂閱者個人 line_token 或站長全域 LINE_NOTIFY_TOKEN
"""

import argparse
import datetime
import html
import json
import os
import smtplib
import urllib.error
import urllib.parse
import urllib.request
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
EVENTS_JSON = ROOT_DIR / "events.json"


def load_top_events(limit: int = 10) -> list[dict]:
    if not EVENTS_JSON.exists():
        return []
    data = json.loads(EVENTS_JSON.read_text(encoding="utf-8"))
    events = data if isinstance(data, list) else data.get("events", [])
    active = [
        e for e in events
        if not e.get("is_expired") and not e.get("isExpired")
        and e.get("title")
        and (e.get("activityUrl") or e.get("officialUrl") or e.get("url"))
    ]
    return active[:limit]


def format_prizes(ev: dict) -> str:
    raw = ev.get("prizes") or ev.get("prize") or "依官方公告"
    if isinstance(raw, list):
        return "、".join(str(x) for x in raw if x) or "依官方公告"
    return str(raw)


def build_email_html(events: list[dict], today_str: str) -> str:
    rows = []
    for idx, ev in enumerate(events, 1):
        brand = html.escape(str(ev.get("brand") or "精選品牌"))
        title = html.escape(str(ev.get("title") or ""))
        prize = html.escape(format_prizes(ev))
        deadline = html.escape(str(ev.get("deadline") or "長期／依公告"))
        url = html.escape(str(ev.get("activityUrl") or ev.get("officialUrl") or ev.get("url") or "https://luckygo-b74.pages.dev/"))
        rows.append(
            f"""
            <tr>
              <td style="padding:14px 18px; border-bottom:1px solid #EAE4D9;">
                <div style="font-size:12px; color:#2D4B3E; font-weight:700;">#{idx} {brand} · 截止：{deadline}</div>
                <div style="font-size:15px; font-weight:700; color:#2B2823; margin:4px 0;">{title}</div>
                <div style="font-size:13px; color:#6B655C; margin-bottom:6px;">🎯 {prize}</div>
                <a href="{url}" style="font-size:13px; color:#B8834F; font-weight:700; text-decoration:none;">立即參加 / 查看詳情 →</a>
              </td>
            </tr>
            """
        )

    rows_html = "\n".join(rows)
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<body style="margin:0;padding:24px;background:#F6F3EC;font-family:'Noto Sans TC','PingFang TC',sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;margin:0 auto;background:#FFFFFF;border-radius:14px;overflow:hidden;border:1px solid #E5DEC9;">
    <tr>
      <td style="background:#2D4B3E;color:#FFFFFF;padding:22px 24px;">
        <div style="font-size:12px;opacity:0.85;">LuckyGo 台灣生活抽獎誌・每週好康週報</div>
        <h1 style="margin:6px 0 0;font-size:20px;">{today_str} 本週 TOP {len(events)} 抽獎與買一送一</h1>
      </td>
    </tr>
    {rows_html}
    <tr>
      <td style="padding:18px 24px;text-align:center;background:#FAF8F5;font-size:12px;color:#8C857B;">
        前往 <a href="https://luckygo-b74.pages.dev/" style="color:#2D4B3E;font-weight:700;">LuckyGo 官網</a> 探索全部 200+ 檔官方活動
      </td>
    </tr>
  </table>
</body>
</html>"""


def build_line_text(events: list[dict], today_str: str) -> str:
    lines = [f"\n🎁 LuckyGo 本週好康週報 ({today_str})", ""]
    for idx, ev in enumerate(events[:8], 1):
        brand = ev.get("brand") or "精選"
        title = ev.get("title") or ""
        prize = format_prizes(ev)
        dl = ev.get("deadline") or "依公告"
        url = ev.get("activityUrl") or ev.get("officialUrl") or ev.get("url") or "https://luckygo-b74.pages.dev/"
        lines.append(f"{idx}. 【{brand}】{title}")
        lines.append(f"   🎯 {prize}｜⏰ {dl}")
        lines.append(f"   👉 {url}")
    lines.append("")
    lines.append("完整活動清單：https://luckygo-b74.pages.dev/")
    return "\n".join(lines)


def fetch_subscribers() -> list[dict]:
    sb_url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    sb_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not sb_url or not sb_key:
        return []
    req = urllib.request.Request(
        f"{sb_url}/rest/v1/newsletter_subscribers?is_active=eq.true&select=email,channel,line_token,frequency",
        headers={
            "apikey": sb_key,
            "Authorization": f"Bearer {sb_key}",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_via_resend(to_email: str, subject: str, html_body: str, api_key: str) -> None:
    payload = json.dumps(
        {
            "from": os.environ.get("RESEND_FROM", "LuckyGo 台灣生活抽獎誌 <onboarding@resend.dev>"),
            "to": [to_email],
            "subject": subject,
            "html": html_body,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def send_via_smtp(to_emails: list[str], subject: str, html_body: str, user: str, password: str) -> None:
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "465"))
    with smtplib.SMTP_SSL(host, port, timeout=20) as server:
        server.login(user, password)
        for to_email in to_emails:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"LuckyGo 台灣生活抽獎誌 <{user}>"
            msg["To"] = to_email
            msg.attach(MIMEText(html_body, "html", "utf-8"))
            server.sendmail(user, [to_email], msg.as_string())


def send_line_notify(token: str, message: str) -> None:
    data = urllib.parse.urlencode({"message": message}).encode("utf-8")
    req = urllib.request.Request(
        "https://notify-api.line.me/api/notify",
        data=data,
        headers={"Authorization": f"Bearer {token}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="僅輸出預覽檔，不實際寄送")
    args = parser.parse_args()

    tw_now = datetime.datetime.utcnow() + datetime.timedelta(hours=8)
    today_str = tw_now.strftime("%Y/%m/%d")
    events = load_top_events(10)
    if not events:
        print("找不到有效活動資料，略過週報產生。")
        return

    html_body = build_email_html(events, today_str)
    line_text = build_line_text(events, today_str)
    subject = f"🎁 LuckyGo 本週精選好康週報 ({today_str})"

    if args.dry_run:
        out_dir = ROOT_DIR / "scripts"
        (out_dir / "weekly_digest_preview.html").write_text(html_body, encoding="utf-8")
        (out_dir / "weekly_digest_line.txt").write_text(line_text, encoding="utf-8")
        print(f"[DRY RUN] 已產生 {len(events)} 檔活動週報預覽。")
        return

    subscribers = fetch_subscribers()
    emails = sorted({s["email"] for s in subscribers if s.get("email")})
    line_tokens = sorted({s["line_token"] for s in subscribers if s.get("line_token")})
    global_line = os.environ.get("LINE_NOTIFY_TOKEN", "").strip()
    if global_line and global_line not in line_tokens:
        line_tokens.append(global_line)

    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()

    if emails:
        if resend_key:
            for addr in emails:
                try:
                    send_via_resend(addr, subject, html_body, resend_key)
                except Exception as exc:
                    print(f"Resend 寄送失敗 ({addr}): {exc}")
            print(f"已透過 Resend 發送 {len(emails)} 封週報。")
        elif smtp_user and smtp_pass:
            send_via_smtp(emails, subject, html_body, smtp_user, smtp_pass)
            print(f"已透過 SMTP 發送 {len(emails)} 封週報。")
        else:
            print(f"共有 {len(emails)} 位 Email 訂閱者，但尚未設定 RESEND_API_KEY 或 SMTP_USER/SMTP_PASS，略過寄信。")
    else:
        print("目前無啟用中的 Email 訂閱者（或未設定 SUPABASE_SERVICE_ROLE_KEY）。")

    if line_tokens:
        for tok in line_tokens:
            try:
                send_line_notify(tok, line_text)
            except Exception as exc:
                print(f"LINE Notify 發送失敗: {exc}")
        print(f"已發送 {len(line_tokens)} 則 LINE 週報推播。")


if __name__ == "__main__":
    main()
