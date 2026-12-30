#!/usr/bin/env python3
"""LuckyGo Meta Token 自動續期腳本（Threads + Instagram）。

支援：
  1. Threads：呼叫 https://graph.threads.net/refresh_access_token (grant_type=th_refresh_token)
     將未過期的長效 Token 再延長 60 天。
  2. Instagram：若已設定 META_APP_ID 與 META_APP_SECRET，呼叫
     https://graph.facebook.com/v21.0/oauth/access_token (grant_type=fb_exchange_token)
     換發最新長效 Token。
  3. 透過 GitHub CLI (`gh secret set`) 將新 Token 寫回 Repository Secrets。

安全性：絕不在標準輸出或日誌印出任何 Token / App Secret 明文。
"""

import argparse
import json
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request


def refresh_threads_token(current_token: str):
    qs = urllib.parse.urlencode({
        "grant_type": "th_refresh_token",
        "access_token": current_token,
    })
    url = f"https://graph.threads.net/refresh_access_token?{qs}"
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    new_token = (data.get("access_token") or "").strip()
    expires_in = data.get("expires_in")
    if not new_token:
        raise RuntimeError("Threads refresh_access_token 未回傳 access_token")
    return new_token, expires_in


def refresh_ig_token(current_token: str, app_id: str, app_secret: str):
    qs = urllib.parse.urlencode({
        "grant_type": "fb_exchange_token",
        "client_id": app_id,
        "client_secret": app_secret,
        "fb_exchange_token": current_token,
    })
    url = f"https://graph.facebook.com/v21.0/oauth/access_token?{qs}"
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    new_token = (data.get("access_token") or "").strip()
    expires_in = data.get("expires_in")
    if not new_token:
        raise RuntimeError("Instagram fb_exchange_token 未回傳 access_token")
    return new_token, expires_in


def update_github_secret(secret_name: str, secret_value: str, gh_pat: str, repo: str):
    env = os.environ.copy()
    env["GH_TOKEN"] = gh_pat
    proc = subprocess.run(
        ["gh", "secret", "set", secret_name, "--repo", repo],
        input=secret_value,
        text=True,
        capture_output=True,
        env=env,
        timeout=30,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gh secret set {secret_name} 失敗: {proc.stderr.strip()}")


def main():
    parser = argparse.ArgumentParser(description="LuckyGo Threads & IG Token 自動續期")
    parser.add_argument("--dry-run", action="store_true", help="僅測試呼叫續期 API 驗證有效性，不寫回 GitHub Secrets")
    args = parser.parse_args()

    repo = (os.environ.get("GITHUB_REPOSITORY") or "sheldonchuang/lucky-draw-tw").strip()
    gh_pat = (os.environ.get("GH_PAT") or "").strip()
    threads_token = (os.environ.get("THREADS_ACCESS_TOKEN") or "").strip()
    ig_token = (os.environ.get("IG_ACCESS_TOKEN") or "").strip()
    app_id = (os.environ.get("META_APP_ID") or "").strip()
    app_secret = (os.environ.get("META_APP_SECRET") or "").strip()

    if not args.dry_run and not gh_pat:
        print("❌ 缺少 GitHub Secret: GH_PAT（需具 repo 權限的 PAT 才能自動寫回 Repository Secrets）。")
        raise SystemExit(1)

    errors = []

    # 1. Threads Token 續期
    if threads_token:
        try:
            new_th, exp_th = refresh_threads_token(threads_token)
            days_th = f"{int(exp_th) // 86400} 天" if exp_th else "60 天"
            if args.dry_run:
                print(f"✅ [DRY-RUN] THREADS_ACCESS_TOKEN 續期 API 驗證成功（新效期約 {days_th}，未寫回 Secret）。")
            else:
                update_github_secret("THREADS_ACCESS_TOKEN", new_th, gh_pat, repo)
                print(f"✅ 已自動續期並更新 GitHub Secret: THREADS_ACCESS_TOKEN（效期約 {days_th}）。")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            msg = f"Threads 續期 HTTP {e.code} 錯誤: {body}"
            print(f"❌ {msg}")
            errors.append(msg)
        except Exception as e:
            msg = f"Threads 續期失敗: {e}"
            print(f"❌ {msg}")
            errors.append(msg)
    else:
        print("⚠️ 未偵測到 THREADS_ACCESS_TOKEN，略過 Threads 續期。")

    # 2. Instagram Token 續期（需 META_APP_ID + META_APP_SECRET）
    if ig_token and app_id and app_secret:
        try:
            new_ig, exp_ig = refresh_ig_token(ig_token, app_id, app_secret)
            days_ig = f"{int(exp_ig) // 86400} 天" if exp_ig else "永不／長效"
            if args.dry_run:
                print(f"✅ [DRY-RUN] IG_ACCESS_TOKEN 續期 API 驗證成功（新效期約 {days_ig}，未寫回 Secret）。")
            else:
                update_github_secret("IG_ACCESS_TOKEN", new_ig, gh_pat, repo)
                print(f"✅ 已自動續期並更新 GitHub Secret: IG_ACCESS_TOKEN（效期約 {days_ig}）。")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            msg = f"Instagram 續期 HTTP {e.code} 錯誤: {body}"
            print(f"❌ {msg}")
            errors.append(msg)
        except Exception as e:
            msg = f"Instagram 續期失敗: {e}"
            print(f"❌ {msg}")
            errors.append(msg)
    elif ig_token:
        print("ℹ️ 未設定 META_APP_ID / META_APP_SECRET，略過 IG_ACCESS_TOKEN 換發（目前 IG Token 已驗證為 Never 效期）。")

    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
