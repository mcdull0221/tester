"""Quick re-crawl of low-element pages. Opens browser, waits, then crawls."""

from __future__ import annotations

import json, sys, time
from pathlib import Path

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

TIANXUAN_BASE = "https://app.example.com"

EXTRACT_JS = r"""() => {
    const SKIP_TEXTS = new Set(['dark','light']);
    const all = document.querySelectorAll(
        'button, a, input, select, textarea, [role="button"], [role="checkbox"], [role="radio"], ' +
        '[role="combobox"], [role="tab"], [role="menuitem"], [role="switch"], ' +
        '[role="treeitem"], [role="option"], [role="dialog"], ' +
        '.el-button, .ant-btn, .el-menu-item, .el-tabs__item, .ant-tabs-tab'
    );
    const seen = new Set(), results = [];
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
        if (SKIP_TEXTS.has(text) || SKIP_TEXTS.has(ariaLabel)) continue;
        if (ariaLabel && (ariaLabel.includes('fold')||ariaLabel.includes('fullscreen'))) continue;
        const key = `${tag}|${ariaLabel}|${text.substring(0,50)}|${name}`;
        if (seen.has(key)) continue;
        seen.add(key);
        let elType = tag;
        if (tag === 'input') elType = type==='checkbox'?'checkbox':type==='radio'?'radio':'input';
        else if (tag === 'a') elType = 'link';
        else if (tag === 'button' || role === 'button') elType = 'button';
        else if (tag === 'select') elType = 'select';
        else if (role === 'tab') elType = 'tab';
        else if (role === 'dialog') elType = 'dialog';
        let elName = ariaLabel || text || placeholder || name;
        if (!elName && tag === 'a' && href) elName = href;
        if (!elName) elName = tag + '_' + results.length;
        results.push({tag, text, aria_label:ariaLabel, placeholder, type, href, role, name,
                      element_name: elName.substring(0,60), element_type: elType});
    }
    return results;
}"""

def _esc(s): return s.replace("\\","\\\\").replace('"','\\"')

def build_selectors(el):
    sels = []
    t = el.get("text","") or ""
    al = el.get("aria_label","") or ""
    ph = el.get("placeholder","") or ""
    nm = el.get("name","") or ""
    rl = el.get("role","") or ""
    tg = el.get("tag","")
    if al and len(al)<100: sels.append(f'[aria-label="{_esc(al)}"]')
    if nm: sels.append(f'[name="{_esc(nm)}"]')
    if ph: sels.append(f'[placeholder*="{_esc(ph[:40])}"]')
    if t and len(t)<80:
        e = _esc(t)
        if tg=="button" or rl=="button": sels.append(f'button:has-text("{e}")')
        elif tg=="a": sels.append(f'a:has-text("{e}")')
        elif tg not in ("input","textarea","select"): sels.append(f':has-text("{e}")')
    if rl and rl not in ("button","link") and t:
        sels.append(f'[role="{rl}"]:has-text("{_esc(t[:40])}")')
    return sels

LOW_PAGES = [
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
    from src.drivers.pokb import PageObjectKB
    from playwright.sync_api import sync_playwright

    pokb = PageObjectKB("data/pokb.db")
    stats = {"pages": 0, "elements": 0, "errors": 0}

    with sync_playwright() as pw:
        # Load saved auth state if available
        auth_path = _PROJECT_ROOT / "data" / "auth_state.json"
        browser = pw.chromium.launch(headless=False, args=["--start-maximized"])

        if auth_path.exists():
            state = json.loads(auth_path.read_text(encoding="utf-8"))
            context = browser.new_context(viewport={"width": 1440, "height": 900}, storage_state=state)
            print("[*] Loaded cached auth state")
        else:
            context = browser.new_context(viewport={"width": 1440, "height": 900})

        page = context.new_page()

        # Login
        login_url = f"{TIANXUAN_BASE}/#/auth/login"
        page.goto(login_url, wait_until="load", timeout=30000)
        page.wait_for_timeout(2000)

        if "/auth/login" not in page.url:
            print("[OK] Already logged in!")
        else:
            print("\n" + "="*60)
            print(">>> PLEASE LOGIN NOW (slide captcha then click login)")
            print(">>> Script will wait 20 seconds then start crawling")
            print("="*60)
            time.sleep(20)

            if "/auth/login" in page.url:
                print("[!] Still on login page. Waiting 15 more seconds...")
                time.sleep(15)

        # Save auth
        auth_dir = _PROJECT_ROOT / "data"
        auth_dir.mkdir(parents=True, exist_ok=True)
        (auth_dir / "auth_state.json").write_text(
            json.dumps(context.storage_state(), ensure_ascii=False, indent=2), encoding="utf-8")

        # Crawl each page
        print(f"\n{'='*60}")
        print(f"Crawling {len(LOW_PAGES)} pages...")
        print(f"{'='*60}")

        for i, (ppath, pname) in enumerate(LOW_PAGES):
            purl = f"{TIANXUAN_BASE}/#/{ppath}"
            print(f"\n[{i+1}/{len(LOW_PAGES)}] {pname}  {purl}")

            try:
                page.goto(purl, wait_until="load", timeout=30000)
                page.wait_for_timeout(3000)
            except Exception as e:
                print(f"  [!] Nav: {e}")
                stats["errors"] += 1
                continue

            if "/auth/login" in page.url:
                print(f"  [!] Session expired! Re-login needed (waiting 20s)...")
                time.sleep(20)
                if "/auth/login" in page.url:
                    print("  [!] Still on login, stopping")
                    break
                (auth_dir / "auth_state.json").write_text(
                    json.dumps(context.storage_state(), ensure_ascii=False, indent=2), encoding="utf-8")
                # Retry navigation
                page.goto(purl, wait_until="load", timeout=30000)
                page.wait_for_timeout(3000)

            try:
                elements = page.evaluate(EXTRACT_JS)
            except Exception as e:
                print(f"  [!] Extract: {e}")
                stats["errors"] += 1
                continue

            el_count = len(elements)
            print(f"  [*] {el_count} elements found")

            # Clear old
            pokb._conn.execute(
                "DELETE FROM page_objects WHERE page_url=? AND source IN ('api_crawl','api_crawl_dialog')",
                ["/#/" + ppath])
            pokb._conn.commit()

            registered = 0
            for el in elements:
                sels = build_selectors(el)
                if not sels: continue
                ename = (el.get("aria_label") or el.get("text") or
                         el.get("placeholder") or el.get("name") or "")
                if not ename: ename = f"{el.get('tag','el')}_{registered}"
                ename = ename[:60]
                try:
                    pokb.insert(
                        page_url="/#" + ppath, page_name=pname,
                        element_name=ename, element_type=el["element_type"],
                        primary_selector=sels[0], fallback_selectors=sels[1:6],
                        locator_strategy="aria-label > text > placeholder > name",
                        source="api_crawl",
                        remark=f"Text={el.get('text','')[:80]}" if el.get("text") else "",
                    )
                    registered += 1
                except Exception:
                    stats["errors"] += 1

            stats["pages"] += 1
            stats["elements"] += registered
            print(f"  [OK] {registered} registered")

            # Try clicking buttons for dialogs
            clickable = [e for e in elements if e["element_type"] in ("button","link","tab")]
            for btn in clickable[:5]:
                sels = build_selectors(btn)
                if not sels: continue
                try:
                    el = page.locator(sels[0]).first
                    if el.is_visible():
                        el.click()
                        page.wait_for_timeout(800)
                        new_els = page.evaluate(EXTRACT_JS)
                        new_c = len(new_els) - el_count
                        if new_c > 0:
                            for ne in new_els:
                                ns = build_selectors(ne)
                                if not ns: continue
                                nn = (ne.get("aria_label") or ne.get("text") or
                                      ne.get("placeholder") or "")
                                if not nn: nn = f"dlg_{ne.get('tag','el')}"
                                try:
                                    pokb.insert(
                                        page_url="/#" + ppath, page_name=pname,
                                        element_name=nn[:60], element_type=ne["element_type"],
                                        primary_selector=ns[0], fallback_selectors=ns[1:6],
                                        locator_strategy="aria-label > text > placeholder > name",
                                        source="api_crawl_dialog",
                                        remark=f"Dialog: {btn.get('element_name','')}",
                                    )
                                except Exception: pass
                            print(f"  [D] +{new_c} dialog elements")
                        page.keyboard.press("Escape")
                        page.wait_for_timeout(300)
                except Exception: continue

        context.close()
        browser.close()

    pokb.close()
    print(f"\nDone: {stats['pages']} pages, {stats['elements']} elements, {stats['errors']} errors")


if __name__ == "__main__":
    main()
