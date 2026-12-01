#!/usr/bin/env python
"""Calicat OAuth login - capture code from browser redirect."""
import os, sys, json, time, hashlib, base64, secrets
from pathlib import Path
from urllib.parse import urlencode, urlparse, parse_qs
if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
from playwright.sync_api import sync_playwright

AUTH_FILE = Path("C:/Users/60356/.local/share/mimocode/mcp-auth.json")
TOKEN_FILE = Path("C:/Users/60356/.local/share/mimocode/calicat_token.json")


def run():
    print("=" * 50)
    print("  Calicat OAuth Login (v2)")
    print("=" * 50)

    auth = json.loads(AUTH_FILE.read_text(encoding="utf-8"))
    calicat = auth.get("calicat", {})
    client_id = calicat.get("clientInfo", {}).get("clientId", "")

    # Generate PKCE
    code_verifier = secrets.token_urlsafe(32)
    digest = hashlib.sha256(code_verifier.encode()).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b'=').decode()

    # Build auth URL - use localhost:0 so Playwright captures the redirect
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

    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()

    # Capture navigation to find the callback URL
    auth_code = None
    def on_response(response):
        nonlocal auth_code
        url = response.url
        if "callback" in url and "code=" in url:
            parsed = urlparse(url)
            params = parse_qs(parsed.query)
            auth_code = params.get("code", [None])[0]

    page.on("response", on_response)

    print(f"\nOpening Calicat login page...")
    print("Please login and authorize in the browser.")
    print("The authorization code will be captured automatically.\n")

    page.goto(auth_url, wait_until="load", timeout=15000)
    page.wait_for_timeout(2000)

    # Wait for auth code
    t0 = time.time()
    while time.time() - t0 < 180:
        # Also check current URL
        current_url = page.url
        if "code=" in current_url:
            parsed = urlparse(current_url)
            params = parse_qs(parsed.query)
            auth_code = params.get("code", [None])[0]
            if auth_code:
                break
        if auth_code:
            break
        time.sleep(2)

    if not auth_code:
        print("Timeout: no authorization code received")
        print("Make sure you login and authorize Calicat in the browser.")
        browser.close()
        pw.stop()
        return

    print(f"Authorization code: {auth_code[:20]}...")

    # Exchange code for token
    print("Exchanging code for token...")
    try:
        import urllib.request
        token_payload = json.dumps({
            "grant_type": "authorization_code",
            "code": auth_code,
            "redirect_uri": "http://127.0.0.1:8366/callback",
            "client_id": client_id,
            "code_verifier": code_verifier,
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://www.calicat.cn/oauth/token",
            data=token_payload,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        resp = urllib.request.urlopen(req, timeout=15)
        token_response = json.loads(resp.read().decode("utf-8"))

        access_token = token_response.get("access_token", "")
        if access_token:
            print(f"Access token obtained!")
            TOKEN_FILE.write_text(json.dumps({
                "access_token": access_token,
                "refresh_token": token_response.get("refresh_token", ""),
                "expires_in": token_response.get("expires_in", 3600),
            }, indent=2), encoding="utf-8")
            print(f"Token saved to: {TOKEN_FILE}")

            # Test with Calicat MCP
            print("\nTesting Calicat MCP tools...")
            test_payload = json.dumps({
                "jsonrpc": "2.0", "id": 1, "method": "tools/list",
            }).encode("utf-8")
            test_req = urllib.request.Request("https://www.calicat.cn/mcp",
                data=test_payload, headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json",
                })
            test_resp = urllib.request.urlopen(test_req, timeout=15)
            test_data = json.loads(test_resp.read().decode("utf-8"))
            tools = test_data.get("result", {}).get("tools", [])
            print(f"Available tools: {len(tools)}")
            for t in tools:
                print(f"  - {t.get('name', '')}: {t.get('description', '')[:80]}")

            # Try to read the provided design
            print(f"\nReading design: https://www.calicat.cn/design/2061994077920542720")
            read_payload = json.dumps({
                "jsonrpc": "2.0", "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "get_meta_data",
                    "arguments": {"file_id": "2061994077920542720"}
                }
            }).encode("utf-8")
            read_req = urllib.request.Request("https://www.calicat.cn/mcp",
                data=read_payload, headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json",
                })
            read_resp = urllib.request.urlopen(read_req, timeout=30)
            read_data = json.loads(read_resp.read().decode("utf-8"))
            print(f"Design data: {json.dumps(read_data, ensure_ascii=False)[:1000]}")
        else:
            print(f"Token exchange failed: {token_response}")
    except Exception as e:
        print(f"Error: {e}")

    browser.close()
    pw.stop()


if __name__ == "__main__":
    run()
