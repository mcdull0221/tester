"""TianXuan Full Crawler — opens browser once, waits for manual login, crawls all 118 pages.
Features:
- Open visible Chromium, navigate to login page
- Wait 15s for human to slide captcha + click login
- Detect login success (URL change away from /auth/login)
- If login doesn't complete in 15s, extend wait
- Iterate all pages, extract interactive elements
- Click buttons/links to open dialogs/tabs and extract those too
- Register everything in POKB
- NEVER close browser during crawl (to avoid re-login)
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

TIANXUAN_BASE = "https://app.example.com"

EXTRACT_JS = r"""() => {
    const SKIP_TEXTS = new Set(['dark','light','折叠导航','展开导航']);
    const SKIP_ARIA = ['menu-fold','menu-unfold','fullscreen','fullscreen-exit'];
    const SKIP_CLASSES = ['anticon','el-icon','svg-icon'];
    const all = document.querySelectorAll(
        'button, a, input, select, textarea, ' +
        '[role="button"], [role="checkbox"], [role="radio"], ' +
        '[role="combobox"], [role="tab"], [role="menuitem"], [role="switch"], ' +
        '[role="treeitem"], [role="option"], [role="dialog"], [role="alertdialog"], ' +
        '.el-button, .ant-btn, .el-menu-item, .el-submenu, .el-tabs__item'
    );
    const seen = new Set();
    const results = [];
    for (const el of all) {
        const rect = el.getBoundingClientRect();
        if (rect.width === 0 || rect.height === 0) continue;
        if (rect.bottom < -200 || rect.top > window.innerHeight + 200) continue;
        const tag = (el.tagName || '').toLowerCase();
        const text = (el.textContent || '').trim().replace(/\s+/g, ' ').substring(0, 80);
        const ariaLabel = (el.getAttribute('aria-label') || '').trim();
        const placeholder = (el.getAttribute('placeholder') || '').trim();
        const type = (el.getAttribute('type') || '').trim();
        const href = (el.getAttribute('href') || '').trim();
        const role = (el.getAttribute('role') || '').trim();
        const name = (el.getAttribute('name') || '').trim();
        const dataTestid = (el.getAttribute('data-testid') || '').trim();
        const cls = (el.getAttribute('class') || '').trim();
        if (SKIP_TEXTS.has(text) || SKIP_TEXTS.has(ariaLabel)) continue;
        if (SKIP_ARIA.some(p => ariaLabel.startsWith(p))) continue;
        if (tag === 'button' && text.length <= 2 && !ariaLabel) continue;
        const key = `${tag}|${ariaLabel}|${text.substring(0, 50)}|${name}`;
        if (seen.has(key)) continue;
        seen.add(key);
        let elType = tag;
        if (tag === 'input') {
            elType = type==='checkbox'?'checkbox':type==='radio'?'radio':type==='file'?'file':'input';
        } else if (tag === 'a') {
            elType = 'link';
        } else if (tag === 'button' || role === 'button') {
            elType = 'button';
        } else if (tag === 'select' || role === 'combobox' || role === 'listbox') {
            elType = 'select';
        } else if (role === 'tab') {
            elType = 'tab';
        } else if (role === 'treeitem') {
            elType = 'treeitem';
        } else if (role === 'menuitem') {
            elType = 'menuitem';
        } else if (role === 'dialog' || role === 'alertdialog') {
            elType = 'dialog';
        }
        let elName = ariaLabel || text || placeholder || name || dataTestid;
        if (!elName && tag === 'a' && href) elName = href;
        if (!elName) elName = tag + '_' + results.length;
        elName = elName.substring(0, 60);
        results.push({
            tag, text, aria_label: ariaLabel, placeholder,
            type, href, role, name, data_testid: dataTestid, class: cls,
            element_name: elName, element_type: elType
        });
    }
    return results;
}"""


def _esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


def build_selectors(el: dict) -> list[str]:
    """Build CSS selectors for an element."""
    selectors = []
    tag = el.get("tag", "")
    text = (el.get("text") or "").strip()
    aria_label = (el.get("aria_label") or "").strip()
    placeholder = (el.get("placeholder") or "").strip()
    name = (el.get("name") or "").strip()
    role = (el.get("role") or "").strip()
    href = (el.get("href") or "").strip()

    if aria_label and len(aria_label) < 100:
        selectors.append(f'[aria-label="{_esc(aria_label)}"]')
    if name:
        selectors.append(f'[name="{_esc(name)}"]')
    if placeholder:
        selectors.append(f'[placeholder*="{_esc(placeholder[:40])}"]')
    if text and len(text) < 80:
        e = _esc(text)
        if tag == "button" or role == "button":
            selectors.append(f'button:has-text("{e}")')
        elif tag == "a":
            selectors.append(f'a:has-text("{e}")')
        elif tag not in ("input", "textarea", "select"):
            selectors.append(f':has-text("{e}")')
    if role and role not in ("button", "link") and text:
        selectors.append(f'[role="{role}"]:has-text("{_esc(text[:40])}")')

    return selectors


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="Max pages to crawl (0=all)")
    parser.add_argument("--start", type=int, default=0, help="Start from page N (0-based)")
    parser.add_argument("--login-wait", type=int, default=15, help="Seconds to wait for login")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--click-depth", type=int, default=1,
                       help="How many buttons/links to click per page (0=none)")
    args = parser.parse_args()

    # Load pages
    pages_path = _PROJECT_ROOT / "config" / "tianxuan_pages.json"
    if not pages_path.exists():
        print("[!] tianxuan_pages.json not found. Run with --fetch-only first.")
        return
    all_pages = json.loads(pages_path.read_text(encoding="utf-8"))
    pages = all_pages[args.start:]
    if args.limit > 0:
        pages = pages[:args.limit]

    print(f"=" * 70)
    print(f"TianXuan Full Crawler")
    print(f"  Pages to crawl: {len(pages)} (from {len(all_pages)} total, start={args.start})")
    print(f"  Click depth: {args.click_depth}")
    print(f"  Dry run: {args.dry_run}")
    print(f"=" * 70)

    # Init POKB
    pokb = None
    if not args.dry_run:
        from src.drivers.pokb import PageObjectKB
        pokb = PageObjectKB("data/pokb.db")

    from playwright.sync_api import sync_playwright

    stats = {"pages": 0, "elements": 0, "skipped": 0, "errors": 0, "dialogs": 0}
    seen_urls = set()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False, args=["--start-maximized"])
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        # ── Login Phase ──
        login_url = f"{TIANXUAN_BASE}/#/auth/login"
        print(f"\n[*] Navigating to login page: {login_url}")
        page.goto(login_url, wait_until="load", timeout=30000)
        page.wait_for_timeout(2000)

        # Check if already logged in (redirected away from login)
        if "/auth/login" not in page.url:
            print("[OK] Already logged in! (session cookie still valid)")
        else:
            print(f"\n{'='*60}")
            print(f">>> PLEASE MANUALLY LOGIN IN THE BROWSER <<<")
            print(f">>> Slide the captcha, then click the login button <<<")
            print(f">>> You have {args.login_wait} seconds... <<<")
            print(f"{'='*60}")

            logged_in = False
            for i in range(args.login_wait, 0, -1):
                time.sleep(1)
                try:
                    cur = page.url
                    if "/auth/login" not in cur and "#/" in cur:
                        print(f"\n[OK] Login detected! Current URL: {cur}")
                        logged_in = True
                        break
                except Exception:
                    pass
                if i % 5 == 0:
                    print(f"  {i}s remaining...")

            if not logged_in:
                print("\n[!] Login not detected in time. Waiting extra 15s...")
                for i in range(15, 0, -1):
                    time.sleep(1)
                    try:
                        cur = page.url
                        if "/auth/login" not in cur and "#/" in cur:
                            print(f"\n[OK] Login detected! Current URL: {cur}")
                            logged_in = True
                            break
                    except Exception:
                        pass
                    if i % 5 == 0:
                        print(f"  {i}s remaining...")

            if not logged_in:
                print("[!] Login may have failed. Continuing anyway...")

        # Save auth state
        state = context.storage_state()
        auth_dir = _PROJECT_ROOT / "data"
        auth_dir.mkdir(parents=True, exist_ok=True)
        (auth_dir / "auth_state.json").write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        print("[OK] Auth state saved.")

        # ── Crawl Phase ──
        print(f"\n{'='*60}")
        print(f"Starting crawl of {len(pages)} pages...")
        print(f"{'='*60}")

        for i, pinfo in enumerate(pages):
            pname = pinfo["title"]
            purl = pinfo["url"]
            ppath = pinfo["path"]

            if purl in seen_urls:
                continue
            seen_urls.add(purl)

            idx = args.start + i + 1
            print(f"\n[{idx}/{len(all_pages)}] {pname}")
            print(f"    URL: {purl}")

            # Navigate
            try:
                page.goto(purl, wait_until="load", timeout=30000)
                page.wait_for_timeout(2500)
            except Exception as e:
                print(f"    [!] Nav failed: {e}")
                stats["errors"] += 1
                continue

            # Check redirect
            if "/auth/login" in page.url:
                print(f"    [!] Redirected to login — session expired!")
                stats["errors"] += 1
                # Re-save state and try to re-login
                print(f"    [*] Please re-login in the browser (15s)...")
                time.sleep(15)
                if "/auth/login" in page.url:
                    print(f"    [!] Still on login, skipping remaining pages")
                    break
                # Re-save
                state = context.storage_state()
                (auth_dir / "auth_state.json").write_text(
                    json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

            # Check 404
            try:
                body_text = page.evaluate("() => document.body.innerText?.substring(0, 300) || ''")
                if ("404" in body_text[:100] or "Not Found" in body_text[:100] or
                        "页面不存在" in body_text[:200]):
                    print(f"    [!] Page appears to be 404/not-found, skipping")
                    stats["errors"] += 1
                    continue
            except Exception:
                pass

            # ── Extract main page elements ──
            try:
                elements = page.evaluate(EXTRACT_JS)
            except Exception as e:
                print(f"    [!] Extract failed: {e}")
                stats["errors"] += 1
                continue

            el_count = len(elements)
            if el_count <= 1:
                print(f"    [~] Only {el_count} element(s) — likely empty page, skipping")
                stats["skipped"] += 1
                continue

            print(f"    [*] Found {el_count} elements on main page")

            # Register main elements
            registered = 0
            for el in elements:
                selectors_list = build_selectors(el)
                if not selectors_list:
                    continue

                el_name = (el.get("aria_label") or el.get("text") or
                           el.get("placeholder") or el.get("name") or "")
                if not el_name:
                    el_name = f"{el.get('tag','el')}_{registered}"
                el_name = el_name[:60]

                if not args.dry_run:
                    try:
                        pokb.insert(
                            page_url="/#" + ppath,
                            page_name=pname,
                            element_name=el_name,
                            element_type=el["element_type"],
                            primary_selector=selectors_list[0],
                            fallback_selectors=selectors_list[1:6],
                            locator_strategy="aria-label > text > placeholder > name",
                            source="api_crawl",
                            remark=f"Text={el.get('text','')[:80]}" if el.get("text") else "",
                        )
                        registered += 1
                    except Exception:
                        stats["errors"] += 1
                else:
                    registered += 1

            stats["pages"] += 1
            stats["elements"] += registered
            print(f"    [OK] {registered} registered in POKB")

            # ── Click buttons to discover dialogs/dropdowns ──
            if args.click_depth > 0:
                clickable = [e for e in elements
                             if e["element_type"] in ("button", "link", "tab", "treeitem", "menuitem")]
                # Limit clicks to avoid too many
                clickable = clickable[:min(len(clickable), args.click_depth * 3)]

                for ci, btn in enumerate(clickable):
                    btn_name = btn.get("element_name", "")
                    selectors_list = build_selectors(btn)
                    if not selectors_list:
                        continue

                    sel = selectors_list[0]
                    try:
                        # Try to click
                        el = page.locator(sel).first
                        if el.is_visible():
                            el.click()
                            page.wait_for_timeout(1000)

                            # Extract new elements (dialog, dropdown, etc.)
                            new_els = page.evaluate(EXTRACT_JS)
                            new_count = len(new_els) - el_count
                            if new_count > 0:
                                for nel in new_els:
                                    nselectors = build_selectors(nel)
                                    if not nselectors:
                                        continue
                                    nel_name = (nel.get("aria_label") or nel.get("text") or
                                                nel.get("placeholder") or "")
                                    if not nel_name:
                                        nel_name = f"{nel.get('tag','el')}_dialog_{stats['dialogs']}"
                                    nel_name = nel_name[:60]

                                    if not args.dry_run:
                                        try:
                                            pokb.insert(
                                                page_url="/#" + ppath,
                                                page_name=pname,
                                                element_name=nel_name,
                                                element_type=nel["element_type"],
                                                primary_selector=nselectors[0],
                                                fallback_selectors=nselectors[1:6],
                                                locator_strategy="aria-label > text > placeholder > name",
                                                source="api_crawl_dialog",
                                                remark=f"From dialog: {btn_name}",
                                            )
                                        except Exception:
                                            pass

                                stats["elements"] += len([e for e in new_els
                                                         if build_selectors(e)])
                                stats["dialogs"] += 1
                                print(f"    [D] Clicked '{btn_name}' → +{new_count} elements in overlay")

                            # Close dialog if open (try Escape)
                            page.keyboard.press("Escape")
                            page.wait_for_timeout(500)
                    except Exception:
                        continue

        # ── Done ──
        print(f"\n{'='*60}")
        print(f"Crawl complete — closing browser...")
        print(f"{'='*60}")
        context.close()
        browser.close()

    if pokb:
        pokb.close()

    print(f"\n{'='*60}")
    print(f"FINAL STATS:")
    print(f"  Pages crawled:  {stats['pages']}")
    print(f"  Elements reg'd: {stats['elements']}")
    print(f"  Dialogs found:  {stats['dialogs']}")
    print(f"  Skipped:        {stats['skipped']}")
    print(f"  Errors:         {stats['errors']}")
    print(f"{'='*60}")

    if args.dry_run:
        print("[DRY-RUN] No data saved. Remove --dry-run to commit.")


if __name__ == "__main__":
    main()
