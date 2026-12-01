#!/usr/bin/env python
"""Calicat OAuth login - automated via Playwright."""
import os, sys, json, time, hashlib, base64, secrets
from pathlib import Path
if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
from playwright.sync_api import sync_playwright
from urllib.parse import urlencode

AUTH_FILE = Path("C:/Users/60356/.local/share/mimocode/mcp-auth.json")
TOKEN_FILE = Path("C:/Users/60356/.local/share/mimocode/calicat_token.json")


def generate_pkce():
    code_verifier = secrets.token_urlsafe(32)
    digest = hashlib.sha256(code_verifier.encode()).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b'=').decode()
    return code_verifier, code_challenge


def run():
    print("=" * 50)
    print("  Calicat OAuth Login")
    print("=" * 50)

    # Load existing auth
    auth = json.loads(AUTH_FILE.read_text(encoding="utf-8"))
    calicat = auth.get("calicat", {})
    client_id = calicat.get("clientInfo", {}).get("clientId", "")
    print(f"Client ID: {client_id}")

    # Generate PKCE
    code_verifier, code_challenge = generate_pkce()

    # Build authorization URL
    auth_params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": "http://127.0.0.1:8366/callback",
        "scope": "openid profile email read write",
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "state": secrets.token_urlsafe(16),
    }
    auth_url = f"https://www.calicat.cn/oauth/authorize?{urlencode(auth_params)}"
    print(f"\nAuthorization URL: {auth_url[:100]}...")

    # Open browser for user to authorize
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)
    page = browser.new_page()

    print("\nOpening browser for Calicat login...")
    print("Please login and authorize in the browser.")
    print("Waiting up to 120 seconds...\n")

    page.goto(auth_url, wait_until="load", timeout=15000)
    page.wait_for_timeout(2000)

    # Wait for redirect to callback
    t0 = time.time()
    auth_code = None
    while time.time() - t0 < 120:
        current_url = page.url
        if "callback" in current_url and "code=" in current_url:
            # Extract authorization code
            from urllib.parse import urlparse, parse_qs
            parsed = urlparse(current_url)
            params = parse_qs(parsed.query)
            auth_code = params.get("code", [None])[0]
            print(f"Authorization code received: {auth_code[:20]}...")
            break
        time.sleep(2)

    if not auth_code:
        print("Timeout: no authorization code received")
        browser.close()
        pw.stop()
        return

    # Exchange code for token
    print("\nExchanging code for token...")
    try:
        token_payload = {
            "grant_type": "authorization_code",
            "code": auth_code,
            "redirect_uri": "http://127.0.0.1:8366/callback",
            "client_id": client_id,
            "code_verifier": code_verifier,
        }
        token_data = json.dumps(token_payload).encode("utf-8")
        req = url_request.Request(
            "https://www.calicat.cn/oauth/token",
            data=token_data,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        resp = url_request.urlopen(req, timeout=15)
        token_response = json.loads(resp.read().decode("utf-8"))

        access_token = token_response.get("access_token", "")
        refresh_token = token_response.get("refresh_token", "")

        if access_token:
            print(f"Access token: {access_token[:20]}...")
            # Save token
            TOKEN_FILE.write_text(json.dumps({
                "access_token": access_token,
                "refresh_token": refresh_token,
                "expires_in": token_response.get("expires_in", 3600),
            }, indent=2), encoding="utf-8")
            print(f"Token saved to: {TOKEN_FILE}")

            # Test the token
            print("\nTesting token with Calicat API...")
            test_url = "https://www.calicat.cn/mcp"
            test_payload = json.dumps({
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/list",
            }).encode("utf-8")
            test_req = url_request.Request(test_url, data=test_payload, headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json",
            })
            test_resp = url_request.urlopen(test_req, timeout=15)
            test_data = json.loads(test_resp.read().decode("utf-8"))
            tools = test_data.get("result", {}).get("tools", [])
            print(f"Available tools: {len(tools)}")
            for t in tools:
                print(f"  - {t.get('name', '')}: {t.get('description', '')[:60]}")
        else:
            print(f"Token exchange failed: {token_response}")
    except Exception as e:
        print(f"Token exchange error: {e}")

    browser.close()
    pw.stop()


import urllib.request as url_request
from urllib.parse import urlparse, parse_qs

if __name__ == "__main__":
    run()
