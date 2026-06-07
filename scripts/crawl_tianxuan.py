"""TianXuan Menu Crawler — Step 1: Fetch API, Step 2: Crawl all pages.

1. Fetch https://api.example.com/star_tian_xuan/sys/menu/nav/tree
2. Parse menu tree, extract all leaf pages with path -> full URL
3. Save to config/tianxuan_menus.json
4. Update config/page_routes.yaml with correct URLs
5. Crawl all pages and register elements in POKB
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from urllib import request as url_request, error as url_error

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

TIANXUAN_BASE = "https://app.example.com"
API_URL = "https://api.example.com/star_tian_xuan/sys/menu/nav/tree"
AUTH_TOKEN = "***REMOVED***"


# ═══════════════════════════════════════════════════════════════
# Step 1: Fetch & Parse Menu Tree
# ═══════════════════════════════════════════════════════════════

def fetch_menu_tree() -> dict:
    """Fetch the full menu tree from API."""
    req = url_request.Request(API_URL)
    req.add_header("Accept", "application/json, text/plain, */*")
    req.add_header("Authorization", AUTH_TOKEN)
    req.add_header("Origin", TIANXUAN_BASE)
    req.add_header("Referer", f"{TIANXUAN_BASE}/")
    req.add_header("User-Agent", "Mozilla/5.0")
    try:
        resp = url_request.urlopen(req, timeout=15)
        return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"[!] API fetch failed: {e}")
        return {}


def parse_meta(meta_str: str) -> dict:
    try:
        return json.loads(meta_str) if meta_str else {}
    except Exception:
        return {}


def extract_pages(nodes: list, parent_path: str = "") -> list[dict]:
    """Recursively extract all actual pages from the menu tree.

    Returns list of {title, path, url, module, depth}.
    Only returns pages that have a component (actual Vue component file).
    """
    pages = []
    for node in nodes:
        path = node.get("path", "")
        redirect = node.get("redirect", "")
        component = node.get("component", "")
        meta = parse_meta(node.get("meta", ""))
        title = meta.get("title", node.get("name", ""))
        children = node.get("children", [])

        # Actual pages have a component path like "/workbench/home/index"
        if component and component.startswith("/"):
            full_path = redirect or path
            # Ensure path starts without leading slash for clean URL join
            clean_path = full_path.lstrip("/")
            pages.append({
                "title": title,
                "path": full_path,
                "url": f"{TIANXUAN_BASE}/#/{clean_path}",
                "module": full_path.split("/")[1] if "/" in full_path else "root",
            })

        if children:
            pages.extend(extract_pages(children, path))

    return pages


def save_menu_data(data: dict):
    """Parse and save structured menu data."""
    menu_nodes = data.get("data", [])
    all_pages = extract_pages(menu_nodes)

    # Deduplicate by URL
    seen = set()
    unique_pages = []
    for p in all_pages:
        if p["url"] not in seen:
            seen.add(p["url"])
            unique_pages.append(p)

    # Save full menu tree
    tree_path = _PROJECT_ROOT / "config" / "tianxuan_menu_tree.json"
    tree_path.write_text(json.dumps(menu_nodes, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Full menu tree saved: {tree_path} ({len(menu_nodes)} root nodes)")

    # Save flattened page list
    pages_path = _PROJECT_ROOT / "config" / "tianxuan_pages.json"
    pages_path.write_text(json.dumps(unique_pages, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Flat page list saved: {pages_path} ({len(unique_pages)} pages)")

    # Print summary by module
    modules = {}
    for p in unique_pages:
        mod = p["module"]
        modules.setdefault(mod, []).append(p)

    print(f"\n{'='*60}")
    print(f"TianXuan Pages by Module ({len(unique_pages)} total)")
    print(f"{'='*60}")
    for mod, pages in sorted(modules.items()):
        print(f"\n  [{mod}] ({len(pages)} pages)")
        for p in pages[:8]:
            print(f"    - {p['title']}  ->  {p['path']}")
        if len(pages) > 8:
            print(f"    ... and {len(pages) - 8} more")

    return unique_pages


# ═══════════════════════════════════════════════════════════════
# Step 2: Build page_routes.yaml
# ═══════════════════════════════════════════════════════════════

def build_page_routes(pages: list[dict]):
    """Generate updated page_routes.yaml from API data."""
    # Group by module
    modules = {}
    for p in pages:
        mod = p["module"]
        modules.setdefault(mod, []).append(p)

    lines = [
        "# Generated from API: api.example.com/star_tian_xuan/sys/menu/nav/tree",
        f"# {len(pages)} pages across {len(modules)} modules",
        "",
        "示例平台:",
        "  name: \"示例平台\"",
        f"  base_url: \"{TIANXUAN_BASE}\"",
        "  pages:",
    ]

    # Write module headers and pages
    added = set()
    for mod_name, mod_pages in sorted(modules.items()):
        lines.append(f"    # {'━' * 20} {mod_name} {'━' * 20}")
        for p in mod_pages:
            key = p["title"]
            fragment = f"/#/{p['path'].lstrip('/')}"
            # Deduplicate titles
            dedup_key = key
            counter = 1
            while dedup_key in added:
                dedup_key = f"{key}({p['path'].rsplit('/', 1)[-1]})"
                counter += 1
            added.add(dedup_key)
            lines.append(f"    {dedup_key}: \"{fragment}\"")

    routes_path = _PROJECT_ROOT / "config" / "page_routes.yaml"
    routes_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n[OK] Page routes updated: {routes_path}")


# ═══════════════════════════════════════════════════════════════
# Step 3: Crawl pages & register in POKB
# ═══════════════════════════════════════════════════════════════

EXTRACT_JS = r"""() => {
    const SKIP_TEXTS = new Set(['dark','light','折叠导航','展开导航']);
    const SKIP_ARIA = ['menu-fold','menu-unfold','fullscreen','fullscreen-exit'];
    const all = document.querySelectorAll(
        'button, a, input, select, textarea, ' +
        '[role="button"], [role="checkbox"], [role="radio"], ' +
        '[role="combobox"], [role="tab"], [role="menuitem"], [role="switch"], ' +
        '[role="treeitem"], [role="option"]'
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
        }
        let elName = ariaLabel || text || placeholder || name || dataTestid;
        if (!elName && tag === 'a' && href) elName = href;
        if (!elName) elName = tag + '_' + results.length;
        elName = elName.substring(0, 60);
        results.push({
            tag, text, aria_label: ariaLabel, placeholder,
            type, href, role, name, data_testid: dataTestid,
            element_name: elName, element_type: elType
        });
    }
    return results;
}"""


def crawl_pages(page_list: list[dict], dry_run: bool = False, headless: bool = False):
    """Crawl all pages and register elements in POKB."""
    from playwright.sync_api import sync_playwright
    from src.drivers.pokb import PageObjectKB

    if not page_list:
        print("[!] No pages to crawl")
        return {"pages": 0, "elements": 0}

    pokb = PageObjectKB("data/pokb.db") if not dry_run else None
    stats = {"pages": 0, "elements": 0, "skipped": 0, "errors": 0}
    seen_urls = set()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless, args=["--start-maximized"])
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        # Load auth state if exists
        auth_path = _PROJECT_ROOT / "data" / "auth_state.json"
        if auth_path.exists():
            state = json.loads(auth_path.read_text(encoding="utf-8"))
            context.close()
            context = browser.new_context(
                viewport={"width": 1440, "height": 900},
                storage_state=state,
            )
            page = context.new_page()
            print("[*] Loaded cached auth state")

        # Verify login - use 'load' instead of 'networkidle' for SPAs
        page.goto(f"{TIANXUAN_BASE}/#/workbench/home", wait_until="load", timeout=60000)
        page.wait_for_timeout(3000)
        if "/auth/login" in page.url:
            print("[!] Not logged in. Crawling login page first...")
            login_url = f"{TIANXUAN_BASE}/#/auth/login"
            page.goto(login_url, wait_until="load", timeout=30000)
            page.wait_for_timeout(1000)
            print("\n>>> Please login manually in the browser window.")
            print(">>> You have 30 seconds...")
            for i in range(30, 0, -5):
                print(f"    {i}s...")
                time.sleep(5)
            if "/auth/login" in page.url:
                print("[!] Login may have failed, continuing anyway...")

        # Save auth state for future
        state = context.storage_state()
        auth_path.parent.mkdir(parents=True, exist_ok=True)
        auth_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

        try:
            for i, pinfo in enumerate(page_list):
                pname = pinfo["title"]
                purl = pinfo["url"]
                ppath = pinfo["path"]

                if purl in seen_urls:
                    continue
                seen_urls.add(purl)

                print(f"\n[{i+1}/{len(page_list)}] {pname}")
                print(f"    URL: {purl}")

                try:
                    page.goto(purl, wait_until="load", timeout=30000)
                    page.wait_for_timeout(2000)
                except Exception as e:
                    print(f"    [!] Nav failed: {e}")
                    stats["errors"] += 1
                    continue

                if "/auth/login" in page.url:
                    print(f"    [!] Redirected to login, skipping")
                    stats["errors"] += 1
                    continue

                # Check for 404 / empty page
                try:
                    body_text = page.evaluate("() => document.body.innerText?.substring(0, 200) || ''")
                    if "404" in body_text or "Not Found" in body_text:
                        print(f"    [!] Page appears to be 404, skipping")
                        stats["errors"] += 1
                        continue
                except Exception:
                    pass

                # Extract
                try:
                    elements = page.evaluate(EXTRACT_JS)
                    el_count = len(elements)
                    if el_count <= 1:
                        print(f"    [~] Only {el_count} element(s) — likely empty page, skipping")
                        stats["skipped"] += 1
                        continue
                    print(f"    [*] Found {el_count} elements")
                except Exception as e:
                    print(f"    [!] Extract failed: {e}")
                    stats["errors"] += 1
                    continue

                # Register
                registered = 0
                for el in elements:
                    tag = el.get("tag", "")
                    text = (el.get("text") or "").strip()
                    aria_label = (el.get("aria_label") or "").strip()
                    placeholder = (el.get("placeholder") or "").strip()
                    name = (el.get("name") or "").strip()
                    role = (el.get("role") or "").strip()

                    # Build selectors
                    selectors = []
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
                        elif tag not in ("input", "textarea"):
                            selectors.append(f':has-text("{e}")')
                    if role and role not in ("button", "link") and text:
                        selectors.append(f'[role="{role}"]:has-text("{_esc(text[:40])}")')

                    if not selectors:
                        stats["skipped"] += 1
                        continue

                    el_name = aria_label or text or placeholder or name
                    if not el_name:
                        el_name = f"{tag}_{stats['elements']}"
                    el_name = el_name[:60]

                    if dry_run:
                        registered += 1
                    else:
                        try:
                            pokb.insert(
                                page_url="/#" + ppath,
                                page_name=pname,
                                element_name=el_name,
                                element_type=el["element_type"],
                                primary_selector=selectors[0],
                                fallback_selectors=selectors[1:6],
                                locator_strategy="aria-label > text > placeholder > name",
                                source="api_crawl",
                                remark=f"Text={text[:80]}" if text else "",
                            )
                            registered += 1
                        except Exception:
                            stats["errors"] += 1

                stats["pages"] += 1
                stats["elements"] += registered
                print(f"    [OK] {registered} registered")

        finally:
            context.close()
            browser.close()

    if pokb:
        pokb.close()
    return stats


def _esc(s):
    return s.replace("\\", "\\\\").replace('"', '\\"')


# ═══════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch-only", action="store_true",
                       help="Only fetch API and save JSON, skip crawl")
    parser.add_argument("--crawl-only", action="store_true",
                       help="Only crawl pages from saved JSON")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--limit", type=int, default=0,
                       help="Max pages to crawl (0=all)")
    args = parser.parse_args()

    pages = []

    # Step 1: Fetch
    if not args.crawl_only:
        print("=" * 60)
        print("Step 1: Fetching menu tree from API...")
        print("=" * 60)
        data = fetch_menu_tree()
        if not data:
            print("[!] Failed to fetch menu tree")
            return
        pages = save_menu_data(data)
        build_page_routes(pages)
        if args.fetch_only:
            return
    else:
        pages_path = _PROJECT_ROOT / "config" / "tianxuan_pages.json"
        if pages_path.exists():
            pages = json.loads(pages_path.read_text(encoding="utf-8"))
            print(f"[*] Loaded {len(pages)} pages from {pages_path}")
        else:
            print("[!] No saved pages found. Run without --crawl-only first.")
            return

    # Step 2: Crawl
    if args.limit > 0:
        pages = pages[:args.limit]
        print(f"[*] Limited to {args.limit} pages")

    print(f"\nStep 2: Crawling {len(pages)} pages...")
    print(f"{'='*60}")

    stats = crawl_pages(pages, dry_run=args.dry_run, headless=args.headless)

    print(f"\n{'='*60}")
    print(f"Done: {stats['pages']} pages, {stats['elements']} elements, "
          f"skipped {stats['skipped']}, errors {stats['errors']}")
    if args.dry_run:
        print("[DRY-RUN] Remove --dry-run to commit.")


if __name__ == "__main__":
    main()
