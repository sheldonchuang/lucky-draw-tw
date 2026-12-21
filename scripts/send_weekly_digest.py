#!/usr/bin/env python3
"""
LuckyGo 台灣生活抽獎誌 — 每週精選好康週報產生與發送腳本
支援：
1. --dry-run 模式：僅產生 HTML 與 LINE 純文字預覽檔（不實際發信）
2. Email 發送：支援 Resend API (RESEND_API_KEY) 或 Gmail SMTP (SMTP_USER / SMTP_PASS)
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
      <td style="padding:18px 24px;text-align:center;background:#FAF8F5;font-size:12px;color:#8C857B;line-height:1.6;">
        前往 <a href="https://luckygo-b74.pages.dev/" style="color:#2D4B3E;font-weight:700;">LuckyGo 官網</a> 探索全部 200+ 檔官方活動<br>
        <span style="font-size:11px;color:#A19B91;">此信件寄送給 LuckyGo 註冊會員與訂閱者；若不想再收到週報，歡迎回信至 luckygotwoneandonly@gmail.com 告知取消。</span>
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


def build_supabase_headers(sb_key: str) -> dict[str, str]:
    headers = {
        "apikey": sb_key,
        "User-Agent": "LuckyGo-WeeklyDigest/1.0",
    }
    # 舊版 JWT (eyJ...) 需帶 Authorization Bearer；新版 sb_secret_... 不可當成 JWT 傳入 Authorization
    if sb_key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {sb_key}"
    return headers


def fetch_subscribers() -> tuple[list[dict], set[str]]:
    sb_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    sb_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not sb_url or not sb_key:
        return [], set()
    req = urllib.request.Request(
        f"{sb_url}/rest/v1/newsletter_subscribers?select=email,channel,frequency,is_active",
        headers=build_supabase_headers(sb_key),
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"讀取 Supabase 訂閱者失敗 (HTTP {exc.code}): {body[:300]}") from exc

    active_rows = [r for r in rows if r.get("is_active") is True]
    opted_out = {str(r["email"]).strip().lower() for r in rows if r.get("is_active") is False and r.get("email")}
    return active_rows, opted_out


def fetch_registered_member_emails() -> list[str]:
    """透過 Supabase Auth Admin API 讀取已註冊網站會員的 Email"""
    sb_url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    sb_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not sb_url or not sb_key:
        return []
    req = urllib.request.Request(
        f"{sb_url}/auth/v1/admin/users?page=1&per_page=1000",
        headers=build_supabase_headers(sb_key),
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"⚠️ 讀取 Supabase 註冊會員名單失敗 (HTTP {exc.code}): {body[:200]}")
        return []
    users = payload.get("users", []) if isinstance(payload, dict) else []
    return [
        str(u["email"]).strip()
        for u in users
        if isinstance(u, dict) and u.get("email")
    ]


def send_via_brevo(to_email: str, subject: str, html_body: str, api_key: str) -> None:
    sender_email = os.environ.get("BREVO_FROM", "luckygotwoneandonly@gmail.com").strip()
    payload = json.dumps(
        {
            "sender": {"name": "LuckyGo 台灣生活抽獎誌", "email": sender_email},
            "to": [{"email": to_email}],
            "subject": subject,
            "htmlContent": html_body,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=payload,
        headers={
            "api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {body[:250]}") from exc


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
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com"
    port = int(os.environ.get("SMTP_PORT", "465") or "465")
    sender_addr = os.environ.get("SMTP_FROM", user).strip() or user

    def _send_all(server):
        server.login(user, password)
        for to_email in to_emails:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = f"LuckyGo 台灣生活抽獎誌 <{sender_addr}>"
            msg["To"] = to_email
            msg.attach(MIMEText(html_body, "html", "utf-8"))
            server.sendmail(sender_addr, [to_email], msg.as_string())

    if port == 587:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            _send_all(server)
    else:
        with smtplib.SMTP_SSL(host, port, timeout=20) as server:
            _send_all(server)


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

    subscribers, opted_out = fetch_subscribers()
    member_emails = fetch_registered_member_emails()

    email_map: dict[str, str] = {}
    for addr in [s.get("email") for s in subscribers if s.get("email")] + member_emails:
        clean_addr = str(addr).strip()
        low = clean_addr.lower()
        if clean_addr and "@" in clean_addr and low not in opted_out:
            email_map.setdefault(low, clean_addr)

    emails = sorted(email_map.values(), key=str.lower)
    print(f"名單統計：訂閱者 {len(subscribers)} 筆、網站註冊會員 {len(member_emails)} 位、排除退訂 {len(opted_out)} 位 → 實際待寄 {len(emails)} 位。")

    brevo_key = os.environ.get("BREVO_API_KEY", "").strip()
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()

    if emails:
        if brevo_key:
            sent_ok = 0
            for addr in emails:
                try:
                    send_via_brevo(addr, subject, html_body, brevo_key)
                    sent_ok += 1
                except Exception as exc:
                    print(f"Brevo 寄送失敗 ({addr}): {exc}")
            print(f"已透過 Brevo 發送 {sent_ok}/{len(emails)} 封週報。")
            if sent_ok == 0:
                raise SystemExit(1)
        elif resend_key:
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
            print(f"共有 {len(emails)} 位 Email 訂閱者，但尚未設定 BREVO_API_KEY、RESEND_API_KEY 或 SMTP_USER/SMTP_PASS，略過寄信。")
    else:
        print("目前無啟用中的 Email 訂閱者（或未設定 SUPABASE_SERVICE_ROLE_KEY）。")


if __name__ == "__main__":
    main()
