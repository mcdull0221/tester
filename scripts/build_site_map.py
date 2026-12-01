#!/usr/bin/env python
"""
Build site map from pre-crawled page list (no browser needed).
Stores page structure in knowledge graph for later VL analysis.
"""
import json, os, sys
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from src.storage.knowledge_graph_store import KnowledgeGraphStore

PAGES_FILE = PROJECT_ROOT / "config" / "tianxuan_pages.json"
DB_PATH = str(PROJECT_ROOT / "data" / "site_map.db")


def run():
    print("=" * 70)
    print("  Build Site Map from Pre-crawled Data")
    print("=" * 70)

    pages = json.loads(PAGES_FILE.read_text(encoding="utf-8"))
    print(f"  Loaded {len(pages)} pages")

    store = KnowledgeGraphStore(db_path=DB_PATH)

    # Group by module
    modules = {}
    for p in pages:
        mod = p.get("module", "unknown")
        if mod not in modules:
            modules[mod] = []
        modules[mod].append(p)

    print(f"\n  Modules: {len(modules)}")
    for mod, ps in sorted(modules.items()):
        print(f"    {mod}: {len(ps)} pages")

    # Build graph
    print(f"\n  Building knowledge graph...")

    # Add root node for each module
    for mod in modules:
        root_url = f"https://app.example.com/#/{mod}"
        store.add_page_node(
            url=root_url,
            title=f"{mod} module root",
            page_type="module_root",
            element_count=0,
            depth_score=0.0,
        )

    # Add each page
    for p in pages:
        url = p["url"]
        title = p["title"]
        module = p.get("module", "unknown")
        path = p.get("path", "")

        # Infer page type from path
        page_type = "unknown"
        if "list" in path:
            page_type = "list"
        elif "create" in path or "add" in path:
            page_type = "form"
        elif "edit" in path or "update" in path:
            page_type = "form"
        elif "detail" in path or "info" in path:
            page_type = "detail"
        elif "dashboard" in path or "home" in path or "BigScreen" in path:
            page_type = "dashboard"

        store.add_page_node(
            url=url,
            title=title,
            page_type=page_type,
            element_count=0,
            depth_score=0.0,
        )

        # Add navigation edge from module root
        root_url = f"https://app.example.com/#/{mod}"
        store.add_navigation_edge(root_url, url, f"sidebar:{title}")

    # Add cross-module edges
    module_names = {
        "workbench": "工作台",
        "order": "订单中心",
        "finance": "财务中心",
        "device": "设备中心",
        "operation": "运营中心",
        "user": "用户中心",
        "scm": "供应链",
        "sys": "系统中心",
    }

    # Top-level navigation edges
    top_nav = ["workbench", "order", "finance", "device", "operation", "user", "scm", "sys"]
    for i in range(len(top_nav) - 1):
        src = f"https://app.example.com/#/{top_nav[i]}"
        tgt = f"https://app.example.com/#/{top_nav[i+1]}"
        store.add_navigation_edge(src, tgt, "top_nav")

    # Summary
    all_pages = store.list_all_pages()
    print(f"\n  Knowledge graph built: {len(all_pages)} nodes")

    # Page type distribution
    type_counts = {}
    for p in all_pages:
        t = p["page_type"]
        type_counts[t] = type_counts.get(t, 0) + 1

    print(f"\n  Page types:")
    for t, c in sorted(type_counts.items(), key=lambda x: -x[1]):
        print(f"    {t}: {c}")

    # Print full page list
    print(f"\n  All pages:")
    print(f"  {'#':<4} {'Title':<30} {'Type':<12} {'Module':<12} {'URL'}")
    print(f"  {'-'*4} {'-'*30} {'-'*12} {'-'*12} {'-'*40}")

    for i, p in enumerate(all_pages, 1):
        mod = p["url"].split("/#/")[1].split("/")[0] if "/#/" in p["url"] else "?"
        print(f"  {i:<4} {p['title'][:29]:<30} {p['page_type']:<12} {mod:<12} {p['url'][:40]}")

    store.close()
    print(f"\n  Done! Site map saved to {DB_PATH}")


if __name__ == "__main__":
    run()
