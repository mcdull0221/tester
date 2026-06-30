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

# MCP session state
_initialized = False
_request_id = 0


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
    """Call Calicat MCP endpoint with automatic initialization."""
    global _initialized, _request_id
    
    def _send_request(method: str, params: dict, req_id: int) -> dict:
        payload = json.dumps({
            "jsonrpc": "2.0",
            "id": req_id,
            "method": method,
            "params": params,
        }).encode("utf-8")
        
        req = url_request.Request(MCP_ENDPOINT, data=payload, headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        })
        resp = url_request.urlopen(req, timeout=60)
        return json.loads(resp.read().decode("utf-8"))
    
    # Ensure MCP session is initialized
    if not _initialized and method != "initialize":
        try:
            _request_id += 1
            init_result = _send_request("initialize", {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "calicat-client",
                    "version": "1.0.0"
                }
            }, _request_id)
            
            # Send initialized notification
            _request_id += 1
            _send_request("notifications/initialized", {}, _request_id)
            
            _initialized = True
            logger.debug("[Calicat] MCP session initialized")
        except Exception as e:
            logger.warning(f"[Calicat] MCP initialization failed: {e}")
            # Continue anyway, might work without init for some servers
    
    # Make the actual call
    _request_id += 1
    data = _send_request(method, params, _request_id)
    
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

    # Check for error response
    if result.get("result", {}).get("isError"):
        content = result.get("result", {}).get("content", [])
        for c in content:
            text = c.get("text", "")
            if text:
                try:
                    error_data = json.loads(text)
                    error_msg = error_data.get("error_message", "Unknown error")
                    logger.error(f"[Calicat] get_meta_data error: {error_msg}")
                    return {"error": error_msg}
                except:
                    logger.error(f"[Calicat] get_meta_data error: {text}")
                    return {"error": text}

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

    # Check for error response
    if result.get("result", {}).get("isError"):
        content = result.get("result", {}).get("content", [])
        for c in content:
            text = c.get("text", "")
            if text:
                try:
                    error_data = json.loads(text)
                    error_msg = error_data.get("error_message", "Unknown error")
                    logger.error(f"[Calicat] get_design_data error: {error_msg}")
                    return {"error": error_msg}
                except:
                    logger.error(f"[Calicat] get_design_data error: {text}")
                    return {"error": text}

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

    # Check for error response
    if result.get("result", {}).get("isError"):
        content = result.get("result", {}).get("content", [])
        for c in content:
            text = c.get("text", "")
            if text:
                try:
                    error_data = json.loads(text)
                    error_msg = error_data.get("error_message", "Unknown error")
                    logger.error(f"[Calicat] get_screenshots error: {error_msg}")
                    return []
                except:
                    logger.error(f"[Calicat] get_screenshots error: {text}")
                    return []

    content = result.get("result", {}).get("content", [])
    for c in content:
        text = c.get("text", "")
        if text:
            try:
                data = json.loads(text)
                status = data.get("status", "")
                urls = data.get("result", [])
                
                # Check for error in response
                if status == "error" or (isinstance(urls, str) and "失败" in urls):
                    logger.error(f"[Calicat] get_screenshots failed: {urls}")
                    return []
                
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

    # Check for error response
    if result.get("result", {}).get("isError"):
        content = result.get("result", {}).get("content", [])
        for c in content:
            text = c.get("text", "")
            if text:
                try:
                    error_data = json.loads(text)
                    error_msg = error_data.get("error_message", "Unknown error")
                    logger.error(f"[Calicat] get_page_list error: {error_msg}")
                    return {"error": error_msg}
                except:
                    logger.error(f"[Calicat] get_page_list error: {text}")
                    return {"error": text}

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
    - UI elements (buttons, inputs, selects, text labels)
    - Layout structure
    - Navigation paths
    - Form fields with labels
    """
    elements = []
    navigation = []
    form_fields = []
    all_text = []

    def walk_node(node, depth=0, parent_name=""):
        if node is None:
            return
        node_type = node.get("type", "")
        name = node.get("name", "")
        content = node.get("content", "")

        # Collect text content from paragraph nodes
        if node_type == "paragraph" and content and content.strip():
            text = content.strip()
            all_text.append(text)
            elements.append({
                "type": "text",
                "content": text,
                "position": f"x={node.get('x', 0)}, y={node.get('y', 0)}",
            })

        # Collect named frame elements
        if node_type == "frame" and name:
            elements.append({
                "type": "frame",
                "name": name,
                "children_count": len(node.get("children", []) or []),
            })

            # Navigation detection: frames with navigation-related names
            nav_keywords = [
                "导航", "菜单", "菜单项", "侧边栏", "sidebar",
                "工作台", "订单", "财务", "设备", "运营", "用户", "系统",
                "中心", "管理", "供应链",
            ]
            if any(kw in name for kw in nav_keywords):
                navigation.append(name)

            # Form field detection: frames with input-related names
            form_keywords = [
                "输入", "选择", "搜索", "填写", "表单", "表单项",
                "input", "select", "search", "form", "field",
                "按钮", "button", "提交", "重置", "查询",
            ]
            if any(kw in name for kw in form_keywords):
                form_fields.append(name)

        # Recurse into children
        children = node.get("children", []) or []
        for child in children:
            if child is not None:
                walk_node(child, depth + 1, name or parent_name)

    # Walk the design tree
    result = design_data.get("result", [])
    if isinstance(result, list):
        for item in result:
            layer_data = item.get("layer_data", item)
            walk_node(layer_data)
    elif isinstance(result, dict):
        walk_node(result)

    # Deduplicate navigation and form_fields while preserving order
    seen_nav = set()
    unique_nav = []
    for n in navigation:
        if n not in seen_nav:
            seen_nav.add(n)
            unique_nav.append(n)

    seen_form = set()
    unique_form = []
    for f in form_fields:
        if f not in seen_form:
            seen_form.add(f)
            unique_form.append(f)

    return {
        "elements": elements,
        "navigation": unique_nav,
        "form_fields": unique_form,
        "all_text": all_text,
        "element_count": len(elements),
        "navigation_count": len(unique_nav),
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
