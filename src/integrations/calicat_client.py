"""Calicat MCP client — read design data from Calicat via HTTP API."""
from __future__ import annotations
import json
import os
from pathlib import Path
from loguru import logger

try:
    from urllib import request as url_request
except ImportError:
    import urllib.request as url_request


MCP_ENDPOINT = "https://www.calicat.cn/mcp"
MCP_AUTH_DIR = Path.home() / ".mcp-auth" / "mcp-remote-0.1.37"


def _find_token() -> str:
    """Find Calicat access token from mcp-remote auth files."""
    # Search multiple possible locations
    search_dirs = [
        MCP_AUTH_DIR,
        Path.home() / ".mcp-auth" / "mcp-remote-0.1.37",
        Path.home() / ".mcp-auth",
    ]

    for auth_dir in search_dirs:
        if not auth_dir.exists():
            continue
        for token_file in auth_dir.glob("*_tokens.json"):
            try:
                data = json.loads(token_file.read_text(encoding="utf-8"))
                token = data.get("access_token", "")
                if token:
                    logger.debug(f"[Calicat] Found token in {token_file}")
                    return token
            except:
                pass
        # Also check subdirectories
        for subdir in auth_dir.iterdir():
            if subdir.is_dir():
                for token_file in subdir.glob("*_tokens.json"):
                    try:
                        data = json.loads(token_file.read_text(encoding="utf-8"))
                        token = data.get("access_token", "")
                        if token:
                            logger.debug(f"[Calicat] Found token in {token_file}")
                            return token
                    except:
                        pass
    return ""


def _call_mcp(method: str, params: dict, token: str) -> dict:
    """Call Calicat MCP endpoint."""
    payload = json.dumps({
        "jsonrpc": "2.0", "id": 1,
        "method": method,
        "params": params,
    }).encode("utf-8")

    req = url_request.Request(MCP_ENDPOINT, data=payload, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    })
    resp = url_request.urlopen(req, timeout=60)
    data = json.loads(resp.read().decode("utf-8"))
    # Ensure result is always a dict
    if "result" not in data or data["result"] is None:
        data["result"] = {}
    return data


def get_meta_data(file_id: str, token: str = "") -> dict:
    """Get design meta data (XML skeleton) for a Calicat file."""
    t = token or _find_token()
    if not t:
        raise ValueError("No Calicat token found. Run: npx -y mcp-remote@latest https://www.calicat.cn/mcp")

    result = _call_mcp("tools/call", {
        "name": "get_meta_data",
        "arguments": {"file_id": file_id}
    }, t)

    content = result.get("result", {}).get("content", [])
    for c in content:
        text = c.get("text", "")
        if text:
            try:
                return json.loads(text)
            except:
                return {"raw": text}
    return {}


def get_design_data(file_id: str, layer_id: str, token: str = "") -> dict:
    """Get complete design data for a specific layer."""
    t = token or _find_token()
    if not t:
        raise ValueError("No Calicat token found")

    result = _call_mcp("tools/call", {
        "name": "get_design_data",
        "arguments": {"file_id": file_id, "selected_layer_id": layer_id}
    }, t)

    content = result.get("result", {}).get("content", [])
    for c in content:
        text = c.get("text", "")
        if text:
            try:
                return json.loads(text)
            except:
                return {"raw": text}
    return {}


def get_screenshots(file_id: str, layer_ids: list[str], token: str = "") -> list[str]:
    """Get screenshot URLs for specified layers."""
    t = token or _find_token()
    if not t:
        raise ValueError("No Calicat token found")

    result = _call_mcp("tools/call", {
        "name": "get_screenshots",
        "arguments": {"file_id": file_id, "layer_ids": layer_ids}
    }, t)

    content = result.get("result", {}).get("content", [])
    for c in content:
        text = c.get("text", "")
        if text:
            try:
                data = json.loads(text)
                urls = data.get("result", [])
                if isinstance(urls, str):
                    urls = [urls]
                return urls
            except:
                pass
    return []


def get_page_list(file_id: str, token: str = "") -> list[dict]:
    """Get list of design pages in a file."""
    t = token or _find_token()
    if not t:
        logger.warning("[Calicat] No token found for get_page_list")
        return []

    result = _call_mcp("tools/call", {
        "name": "get_design_page_list",
        "arguments": {"file_id": file_id}
    }, t)

    content = result.get("result", {}).get("content", [])
    for c in content:
        text = c.get("text", "")
        if text:
            try:
                data = json.loads(text)
                inner = data.get("result") or {}
                pages = inner.get("page_list", [])
                logger.info(f"[Calicat] get_page_list: {len(pages)} pages")
                return pages
            except Exception as e:
                logger.error(f"[Calicat] get_page_list parse error: {e}")
    logger.warning(f"[Calicat] get_page_list: no content in response")
    return []


def extract_requirements_from_design(design_data: dict) -> dict:
    """Extract test requirements from Calicat design data.

    Parses the JSON design structure to identify:
    - UI elements (buttons, inputs, selects)
    - Layout structure
    - Navigation paths
    - Form fields with labels
    """
    elements = []
    navigation = []
    form_fields = []

    def walk_node(node, depth=0):
        if node is None:
            return
        node_type = node.get("type", "")
        name = node.get("name", "")
        content = node.get("content", "")

        # Collect UI elements
        if node_type in ("paragraph", "text-rect") and content:
            elements.append({
                "type": "text",
                "content": content,
                "position": f"x={node.get('x', 0)}, y={node.get('y', 0)}",
            })

        if node_type == "frame" and name:
            # Check if it's a navigation item
            if any(kw in name for kw in ["工作台", "订单", "财务", "设备", "运营", "用户", "系统"]):
                navigation.append(name)

            # Check if it's a form field
            if any(kw in name for kw in ["输入", "选择", "搜索", "填写"]):
                form_fields.append(name)

        # Recurse into children
        children = node.get("children", []) or []
        for child in children:
            if child is not None:
                walk_node(child, depth + 1)

    # Walk the design tree
    result = design_data.get("result", [])
    if isinstance(result, list):
        for item in result:
            layer_data = item.get("layer_data", item)
            walk_node(layer_data)
    elif isinstance(result, dict):
        walk_node(result)

    return {
        "elements": elements,
        "navigation": navigation,
        "form_fields": form_fields,
        "element_count": len(elements),
        "navigation_count": len(navigation),
    }


def parse_file_id_from_url(url: str) -> str:
    """Extract file_id from Calicat URL."""
    import re
    match = re.search(r'/design/(\d+)', url)
    return match.group(1) if match else ""


def parse_layer_id_from_url(url: str) -> str:
    """Extract layer_id from Calicat URL."""
    import re
    match = re.search(r'node-id=([a-f0-9-]+)', url)
    return match.group(1) if match else ""
