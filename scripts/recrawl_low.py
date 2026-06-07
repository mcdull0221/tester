"""Re-crawl low-element TianXuan pages — opens browser once, waits for login, then targets specific pages."""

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
    selectors = []
    tag = el.get("tag", "")
    text = (el.get("text") or "").strip()
    aria_label = (el.get("aria_label") or "").strip()
    placeholder = (el.get("placeholder") or "").strip()
    name = (el.get("name") or "").strip()
    role = (el.get("role") or "").strip()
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


# Pages with <= 15 elements that need re-crawling
LOW_ELEMENT_PAGES = [
    ("workbench/home", "主页"),
    ("workbench/dataBigScreen/cityServiceCabinet", "城市服务商设备大屏"),
    ("user/customer/list", "用户列表"),
    ("user/iotUser/miniApp", "IOT小程序用户列表"),
    ("device/test/recordList", "设备测试记录"),
    ("device/warehouse/cabinetList", "仓库设备"),
    ("finance/check/tradeVerifyMonth", "账单核对"),
    ("finance/cabinet/costConfigList", "设备费用配置"),
    ("finance/position/list", "网点列表"),
    ("finance/cashKing/everydayBaseData", "每日基础数据"),
    ("operation/activity/promotion", "促销活动"),
    ("operation/activityMarketing/statistics", "营销活动统计"),
    ("operation/activityPromotion/statistics", "促销活动统计"),
    ("order/handle/order-query", "订单查询"),
    ("sys/dict", "数据字典"),
    ("sys/file/advertising", "广告文件列表"),
]


def main():
    print("=" * 70)
    print(f"Re-crawling {len(LOW_ELEMENT_PAGES)} low-element pages")
    print("=" * 70)

    # Init POKB
    from src.drivers.pokb import PageObjectKB
    pokb = PageObjectKB("data/pokb.db")

    from playwright.sync_api import sync_playwright

    stats = {"pages": 0, "elements": 0, "errors": 0}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False, args=["--start-maximized"])
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        # ── Login Phase ──
        login_url = f"{TIANXUAN_BASE}/#/auth/login"
        print(f"\n[*] Navigating to login page...")
        page.goto(login_url, wait_until="load", timeout=30000)
        page.wait_for_timeout(2000)

        if "/auth/login" not in page.url:
            print("[OK] Already logged in!")
        else:
            print(f"\n{'='*60}")
            print(f">>> PLEASE LOGIN MANUALLY (slide captcha + click login)")
            print(f">>> You have 20 seconds...")
            print(f"{'='*60}")

            logged_in = False
            for i in range(20, 0, -1):
                time.sleep(1)
                try:
                    cur = page.url
                    if "/auth/login" not in cur and "#/" in cur:
                        print(f"\n[OK] Login detected!")
                        logged_in = True
                        break
                except Exception:
                    pass
                if i % 5 == 0:
                    print(f"  {i}s remaining...")

            if not logged_in:
                print("\n[!] Login not detected. Waiting extra 20s...")
                for i in range(20, 0, -1):
                    time.sleep(1)
                    try:
                        cur = page.url
                        if "/auth/login" not in cur and "#/" in cur:
                            print(f"\n[OK] Login detected!")
                            logged_in = True
                            break
                    except Exception:
                        pass
                    if i % 5 == 0:
                        print(f"  {i}s remaining...")

            if not logged_in:
                print("[!] Login may have failed, trying anyway...")

        # Save auth
        auth_dir = _PROJECT_ROOT / "data"
        auth_dir.mkdir(parents=True, exist_ok=True)
        state = context.storage_state()
        (auth_dir / "auth_state.json").write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        print("[OK] Auth state saved.")

        # ── Re-crawl Phase ──
        print(f"\n{'='*60}")
        print(f"Re-crawling {len(LOW_ELEMENT_PAGES)} low-element pages...")
        print(f"{'='*60}")

        for i, (ppath, pname) in enumerate(LOW_ELEMENT_PAGES):
            purl = f"{TIANXUAN_BASE}/#/{ppath}"
            print(f"\n[{i+1}/{len(LOW_ELEMENT_PAGES)}] {pname}")
            print(f"    URL: {purl}")

            # Navigate
            try:
                page.goto(purl, wait_until="load", timeout=30000)
                page.wait_for_timeout(3000)  # Extra wait for SPA content
            except Exception as e:
                print(f"    [!] Nav failed: {e}")
                stats["errors"] += 1
                continue

            if "/auth/login" in page.url:
                print(f"    [!] Session expired! Please re-login...")
                time.sleep(20)
                if "/auth/login" in page.url:
                    print(f"    [!] Still on login, stopping")
                    break
                state = context.storage_state()
                (auth_dir / "auth_state.json").write_text(
                    json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

            # Extract elements
            try:
                elements = page.evaluate(EXTRACT_JS)
            except Exception as e:
                print(f"    [!] Extract failed: {e}")
                stats["errors"] += 1
                continue

            el_count = len(elements)
            print(f"    [*] Found {el_count} elements on page")

            if el_count <= 1:
                # Try clicking around to see if there's a menu or tabs
                print(f"    [*] Page seems empty, trying to explore...")
                # Try clicking menu items
                try:
                    menu_items = page.locator('.el-menu-item, .ant-menu-item, [role="menuitem"]').all()
                    for mi in menu_items[:5]:
                        try:
                            txt = mi.text_content() or ""
                            if txt.strip() and len(txt.strip()) > 1:
                                mi.click()
                                page.wait_for_timeout(1500)
                                print(f"    [*] Clicked menu: {txt.strip()[:30]}")
                        except Exception:
                            continue
                    # Re-extract
                    elements = page.evaluate(EXTRACT_JS)
                    el_count = len(elements)
                    print(f"    [*] After exploration: {el_count} elements")
                except Exception as e:
                    print(f"    [!] Exploration failed: {e}")

            # Delete old records for this page
            pokb._conn.execute(
                "DELETE FROM page_objects WHERE page_url=? AND source IN ('api_crawl', 'api_crawl_dialog')",
                ["/#/" + ppath])
            pokb._conn.commit()
            print(f"    [*] Cleared old records for this page")

            # Register new elements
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

            stats["pages"] += 1
            stats["elements"] += registered
            print(f"    [OK] {registered} registered")

            # ── Click some buttons to discover dialogs ──
            clickable = [e for e in elements
                         if e["element_type"] in ("button", "link", "tab")]
            if clickable:
                for btn in clickable[:6]:
                    btn_name = btn.get("element_name", "")
                    selectors_list = build_selectors(btn)
                    if not selectors_list:
                        continue
                    try:
                        el = page.locator(selectors_list[0]).first
                        if el.is_visible():
                            el.click()
                            page.wait_for_timeout(1000)
                            new_els = page.evaluate(EXTRACT_JS)
                            new_count = len(new_els) - el_count
                            if new_count > 0:
                                for nel in new_els:
                                    nsels = build_selectors(nel)
                                    if not nsels:
                                        continue
                                    nname = (nel.get("aria_label") or nel.get("text") or
                                             nel.get("placeholder") or "")
                                    if not nname:
                                        nname = f"dialog_{nel.get('tag','el')}"
                                    nname = nname[:60]
                                    try:
                                        pokb.insert(
                                            page_url="/#" + ppath,
                                            page_name=pname,
                                            element_name=nname,
                                            element_type=nel["element_type"],
                                            primary_selector=nsels[0],
                                            fallback_selectors=nsels[1:6],
                                            locator_strategy="aria-label > text > placeholder > name",
                                            source="api_crawl_dialog",
                                            remark=f"Dialog opened by: {btn_name}",
                                        )
                                        registered += 1
                                    except Exception:
                                        pass
                                stats["elements"] += len([e for e in new_els if build_selectors(e)])
                                print(f"    [D] '{btn_name}' → +{new_count} dialog elements")
                            page.keyboard.press("Escape")
                            page.wait_for_timeout(500)
                    except Exception:
                        continue

        print(f"\n{'='*60}")
        print(f"Re-crawl complete. Closing browser...")
        print(f"{'='*60}")
        context.close()
        browser.close()

    pokb.close()

    print(f"\nFINAL: {stats['pages']} pages, {stats['elements']} elements, {stats['errors']} errors")


if __name__ == "__main__":
    main()
