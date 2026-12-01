#!/usr/bin/env python
"""
Analyze device module via API data (no browser needed).
Fetches device data via TianXuan API, analyzes structure, stores in knowledge graph.
"""
import json, os, sys
from pathlib import Path
from datetime import datetime
from urllib import request as url_request

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from src.storage.knowledge_graph_store import KnowledgeGraphStore

API_BASE = "https://api.example.com/star_tian_xuan"
PAGES_FILE = PROJECT_ROOT / "config" / "tianxuan_pages.json"


def get_token():
    payload = json.dumps({"username": os.getenv("TEST_USERNAME", ""), "password": os.getenv("TEST_PASSWORD", "")}).encode("utf-8")
    req = url_request.Request(f"{API_BASE}/sys/auth/login", data=payload,
        headers={"Content-Type": "application/json", "Origin": "https://app.example.com"})
    resp = url_request.urlopen(req, timeout=10)
    return json.loads(resp.read().decode("utf-8"))["data"]["access_token"]


def api_call(endpoint, token, params=None):
    url = f"{API_BASE}{endpoint}"
    if params:
        url += "?" + "&".join(f"{k}={v}" for k, v in params.items())
    req = url_request.Request(url)
    req.add_header("Authorization", token)
    req.add_header("Origin", "https://app.example.com")
    try:
        resp = url_request.urlopen(req, timeout=10)
        return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return {"ok": 0, "error": str(e)}


def run():
    print("=" * 70)
    print("  Device Module Analysis via API")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    token = get_token()
    print(f"  Token: {token[:10]}...")

    store = KnowledgeGraphStore(db_path=str(PROJECT_ROOT / "data" / "site_map.db"))

    # Test various device API endpoints
    endpoints = [
        ("/device/list/iot", "IOT设备列表", "GET", {"page": "1", "pageSize": "10"}),
        ("/device/customer/list", "客户列表", "GET", {"page": "1", "pageSize": "10"}),
        ("/device/warehouse/list", "仓库列表", "GET", {"page": "1", "pageSize": "10"}),
        ("/device/monitor/cabinet", "智能监控", "GET", {}),
        ("/device/factory/brandFactory", "品牌列表", "GET", {"page": "1", "pageSize": "10"}),
        ("/device/test/recordList", "设备测试记录", "GET", {"page": "1", "pageSize": "10"}),
    ]

    results = []
    for path, title, method, params in endpoints:
        print(f"\n  [{title}] {path}")
        data = api_call(path, token, params)

        if data.get("ok") == 1:
            resp_data = data.get("data", {})
            # Analyze the response structure
            if isinstance(resp_data, dict):
                keys = list(resp_data.keys())
                items = resp_data.get("items", resp_data.get("list", resp_data.get("records", [])))
                total = resp_data.get("total", resp_data.get("totalCount", 0))

                print(f"    OK | keys={keys[:5]} | items={len(items) if isinstance(items, list) else '?'} | total={total}")

                # Analyze first item's structure
                if items and isinstance(items, list) and len(items) > 0:
                    first_item = items[0]
                    fields = list(first_item.keys()) if isinstance(first_item, dict) else []
                    print(f"    Fields: {fields[:10]}")

                    # Store in knowledge graph
                    url = f"https://app.example.com/#/{path.lstrip('/')}"
                    store.add_page_node(
                        url=url, title=title, page_type="list",
                        element_count=len(fields),
                        depth_score=min(len(fields) / 20, 1.0),
                    )

                    results.append({
                        "path": path, "title": title, "status": "ok",
                        "fields": fields, "total": total,
                        "sample": first_item if isinstance(first_item, dict) else None,
                    })
                else:
                    results.append({"path": path, "title": title, "status": "ok", "keys": keys})
            else:
                print(f"    Data type: {type(resp_data)}")
                results.append({"path": path, "title": title, "status": "ok", "data_type": str(type(resp_data))})
        else:
            print(f"    FAILED: {data.get('error', data.get('msg', 'unknown'))}")
            results.append({"path": path, "title": title, "status": "failed", "error": data.get("error", "")})

    # Summary
    print("\n" + "=" * 70)
    print("  SUMMARY")
    print("=" * 70)

    ok = [r for r in results if r.get("status") == "ok"]
    print(f"\n  Endpoints: {len(results)} | OK: {len(ok)} | Failed: {len(results) - len(ok)}")

    for r in ok:
        fields = r.get("fields", [])
        total = r.get("total", "?")
        print(f"\n  {r['title']} ({r['path']}):")
        print(f"    Fields: {fields[:10]}")
        print(f"    Total records: {total}")
        if r.get("sample"):
            print(f"    Sample: {json.dumps(r['sample'], ensure_ascii=False)[:200]}")

    # Knowledge graph
    pages = store.list_all_pages()
    print(f"\n  Knowledge graph: {len(pages)} pages")

    store.close()
    print("\n  Done!")


if __name__ == "__main__":
    run()
