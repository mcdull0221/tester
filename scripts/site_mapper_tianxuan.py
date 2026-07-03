#!/usr/bin/env python
"""
Breadth-first site mapper for TianXuan SPA.
Discovers all pages via sidebar navigation, builds complete site map.
"""
import os, sys, json, time, base64
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from dotenv import load_dotenv
load_dotenv(override=True)

if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from playwright.sync_api import sync_playwright
from src.explorers.vision_explorer import VisionExplorer
from src.explorers.vision_action_executor import VisionActionExecutor
from src.explorers.test_designer import TestDesigner
from src.storage.knowledge_graph_store import KnowledgeGraphStore
from scripts.explore_utils import close_any_dialog, wait_for_page_stable

BASE_URL = "https://app.example.com"
OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
now_str = datetime.now().strftime("%Y%m%d_%H%M%S")


def ss(page, name):
    path = OUTPUT_DIR / f"{now_str}_{name}.png"
    page.screenshot(path=str(path), full_page=False)
    return path


def discover_sidebar_items(page):
    """Extract all sidebar menu items and their hierarchy."""
    js = """() => {
        const items = [];
        const seen = new Set();
        // Vben Admin menu items
        document.querySelectorAll('li.vben-menu-item, li.vben-sub-menu').forEach(el => {
            const text = el.innerText.trim().split('\\n')[0].trim();
            if (text && !seen.has(text) && text.length < 30) {
                seen.add(text);
                const isSubmenu = el.classList.contains('vben-sub-menu');
                items.push({
                    text: text,
                    is_submenu: isSubmenu,
                });
            }
        });
        return items;
    }"""
    return page.evaluate(js)


def discover_subnav_items(page):
    """Discover sub-navigation items within the current expanded menu."""
    js = """() => {
        const items = [];
        const seen = new Set();
        // Vben menu items that are visible
        document.querySelectorAll('li.vben-menu-item').forEach(el => {
            const text = el.innerText.trim().split('\\n')[0].trim();
            if (text && !seen.has(text) && text.length < 30 && el.offsetParent !== null) {
                seen.add(text);
                items.push({text, type: 'menu_item'});
            }
        });
        return items;
    }"""
    return page.evaluate(js)


def get_top_nav_items(page):
    """Get the top-level navigation tabs (dark menu items)."""
    js = """() => {
        const items = [];
        const seen = new Set();
        document.querySelectorAll('li.dark.vben-menu-item').forEach(el => {
            const text = el.innerText.trim().split('\\n')[0].trim();
            if (text && !seen.has(text) && text.length < 20) {
                seen.add(text);
                items.push(text);
            }
        });
        return items;
    }"""
    return page.evaluate(js)


def get_page_url_from_menu(page, menu_text):
    """Click a menu item and return the resulting URL."""
    try:
        loc = page.get_by_text(menu_text, exact=False).first
        if loc.is_visible():
            loc.click()
            page.wait_for_timeout(2500)
            return page.url
    except:
        pass
    return None


def run():
    print("=" * 70)
    print("  TianXuan SPA - Breadth-First Site Mapper")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    vision = VisionExplorer(headless=False)
    designer = TestDesigner()
    store = KnowledgeGraphStore(db_path=str(PROJECT_ROOT / "data" / "site_map.db"))

    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)
    auth_path = PROJECT_ROOT / "data" / "auth_state.json"
    ctx_kw = {"viewport": {"width": 1920, "height": 1080}}
    if auth_path.exists():
        try: ctx_kw["storage_state"] = json.loads(auth_path.read_text("utf-8"))
        except: pass
    context = browser.new_context(**ctx_kw)
    page = context.new_page()

    # Navigate to main page
    page.goto(f"{BASE_URL}/", wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # Login check
    if '/auth/login' in page.url or '/auth/qrcode-login' in page.url:
        page.goto(f"{BASE_URL}/#/auth/login", wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)
        print("\n  >>> Please LOGIN (60s) <<<\n")
        t0 = time.time()
        while time.time() - t0 < 60:
            if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
                try:
                    auth_path.write_text(json.dumps(context.storage_state(), ensure_ascii=False, indent=2), encoding='utf-8')
                except: pass
                break
            time.sleep(2)

    # Navigate to working area - use a known working page
    page.goto(f"{BASE_URL}/#/operation/activityMaterial/list", wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)
    print(f"  Page: {page.title()}")

    # ================================================================
    # PHASE 1: Discover top-level navigation
    # ================================================================
    print("\n" + "=" * 70)
    print("  PHASE 1: Top-Level Navigation Discovery")
    print("=" * 70)

    ss(page, "01_initial")

    top_nav = get_top_nav_items(page)
    print(f"  Top-level navigation: {top_nav}")

    # ================================================================
    # PHASE 2: For each top-nav, discover sidebar items
    # ================================================================
    print("\n" + "=" * 70)
    print("  PHASE 2: Sidebar Menu Discovery per Module")
    print("=" * 70)

    all_pages = {}  # url -> info

    for nav_text in top_nav:
        print(f"\n  --- Module: {nav_text} ---")

        # Click top nav
        try:
            nav_loc = page.get_by_text(nav_text, exact=False).first
            if nav_loc.is_visible():
                nav_loc.click()
                page.wait_for_timeout(2000)
        except:
            continue

        # Discover sidebar items in this module
        sidebar = discover_sidebar_items(page)
        print(f"  Sidebar items: {[s['text'] for s in sidebar]}")

        # Separate submenus and leaf items
        submenus = [s for s in sidebar if s['is_submenu']]
        leaf_items = [s for s in sidebar if not s['is_submenu']]

        # Click each leaf item and record URL
        for item in leaf_items:
            item_text = item['text']
            url = get_page_url_from_menu(page, item_text)
            if url and url not in all_pages:
                all_pages[url] = {
                    'title': item_text,
                    'parent_menu': nav_text,
                    'page_type': 'unknown',
                    'depth': 1,
                }
                print(f"    + {item_text}: {url}")

        # For each submenu, expand and discover children
        for sub in submenus:
            sub_text = sub['text']
            print(f"\n    Expanding submenu: {sub_text}")
            try:
                sub_loc = page.get_by_text(sub_text, exact=False).first
                if sub_loc.is_visible():
                    sub_loc.click()
                    page.wait_for_timeout(1500)

                    children = discover_subnav_items(page)
                    # Filter to only items under this submenu
                    child_texts = [c['text'] for c in children if c['text'] != sub_text]
                    print(f"      Children: {child_texts}")

                    for child in child_texts:
                        url = get_page_url_from_menu(page, child)
                        if url and url not in all_pages:
                            all_pages[url] = {
                                'title': child,
                                'parent_menu': f"{nav_text} > {sub_text}",
                                'page_type': 'unknown',
                                'depth': 2,
                            }
                            print(f"      + {child}: {url}")

                    # Collapse
                    sub_loc.click()
                    page.wait_for_timeout(500)
            except Exception as e:
                print(f"      Error: {e}")

    print(f"\n  Total pages discovered: {len(all_pages)}")

    # ================================================================
    # PHASE 3: VL analyze each page
    # ================================================================
    print("\n" + "=" * 70)
    print("  PHASE 3: VL Analysis of Each Page")
    print("=" * 70)

    for i, (url, info) in enumerate(all_pages.items(), 1):
        print(f"\n  [{i}/{len(all_pages)}] {info['title']}")
        print(f"    URL: {url}")

        try:
            page.goto(url, wait_until="load", timeout=30000)
            page.wait_for_timeout(3000)
            close_any_dialog(page, timeout=1000)

            # Screenshot
            screenshot = page.screenshot()
            screenshot_b64 = base64.b64encode(screenshot).decode("utf-8")
            ss(page, f"page_{i:02d}_{info['title'][:10]}")

            # VL analyze
            prompt = vision.build_analysis_prompt(url, [])
            analysis = vision.call_vl(screenshot_b64, prompt)

            if analysis:
                page_type = analysis.get("page_type", "unknown")
                elements = analysis.get("visible_elements", [])
                nav_links = analysis.get("navigation_links", [])
                anomalies = analysis.get("anomalies", [])
                actions = analysis.get("suggested_actions", [])

                info['page_type'] = page_type
                info['element_count'] = len(elements)
                info['anomalies'] = anomalies

                # Store page node
                store.add_page_node(
                    url=url,
                    title=info['title'],
                    page_type=page_type,
                    element_count=len(elements),
                    depth_score=vision.calculate_depth_score(
                        len(elements),
                        has_form=any(e.get("type") == "input" for e in elements),
                        has_modal=any(e.get("type") == "modal" for e in elements),
                    ),
                )

                # Design test cases
                cases = designer.design_cases_from_snapshot(analysis)
                for case in cases:
                    store.add_test_case(
                        name=case.get("name", ""),
                        priority=case.get("priority", "P1"),
                        source="exploration",
                        steps_json=json.dumps(case.get("steps", []), ensure_ascii=False),
                        exploration_path=json.dumps([info['parent_menu'], info['title']], ensure_ascii=False),
                        page_url=url,
                    )

                # Record anomalies as bugs
                for anomaly in anomalies:
                    store.add_bug(
                        title=anomaly,
                        severity="minor",
                        page_url=url,
                        description=f"Discovered during site mapping",
                    )

                print(f"    type={page_type}, elements={len(elements)}, cases={len(cases)}, anomalies={len(anomalies)}")

                # Add navigation edges from subnav
                for link in nav_links:
                    link_text = link.get("text", "")
                    # Try to find corresponding URL
                    for other_url, other_info in all_pages.items():
                        if other_info['title'] == link_text:
                            store.add_navigation_edge(url, other_url, f"link:{link_text}")
            else:
                print(f"    VL analysis failed")
                store.add_page_node(url=url, title=info['title'], page_type="unknown")

        except Exception as e:
            print(f"    Error: {e}")
            store.add_page_node(url=url, title=info['title'], page_type="error")

    # ================================================================
    # PHASE 4: Build and display site map
    # ================================================================
    print("\n" + "=" * 70)
    print("  PHASE 4: Site Map Summary")
    print("=" * 70)

    pages = store.list_all_pages()
    total_cases = 0
    total_bugs = 0

    print(f"\n  Pages: {len(pages)}")
    print(f"  {'Title':<30} {'Type':<12} {'Elements':<10} {'URL'}")
    print(f"  {'-'*30} {'-'*12} {'-'*10} {'-'*40}")

    for p in pages:
        cases = store.get_test_cases_for_page(p['url'])
        bugs = store.get_bugs_for_page(p['url'])
        total_cases += len(cases)
        total_bugs += len(bugs)
        print(f"  {p['title'][:29]:<30} {p['page_type']:<12} {p['element_count']:<10} {p['url'][:40]}")

    # Page type distribution
    type_counts = {}
    for p in pages:
        t = p['page_type']
        type_counts[t] = type_counts.get(t, 0) + 1

    print(f"\n  Page type distribution:")
    for t, c in sorted(type_counts.items(), key=lambda x: -x[1]):
        print(f"    {t}: {c}")

    print(f"\n  Total test cases: {total_cases}")
    print(f"  Total anomalies: {total_bugs}")

    # Save final report
    report = {
        "timestamp": datetime.now().isoformat(),
        "base_url": BASE_URL,
        "pages_discovered": len(pages),
        "pages": [{"url": p["url"], "title": p["title"], "type": p["page_type"],
                   "elements": p["element_count"]} for p in pages],
        "page_types": type_counts,
        "total_test_cases": total_cases,
        "total_anomalies": total_bugs,
    }
    report_path = OUTPUT_DIR / f"{now_str}_site_map_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    browser.close()
    pw.stop()
    store.close()


if __name__ == "__main__":
    run()
