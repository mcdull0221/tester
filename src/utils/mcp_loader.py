"""MCP content loader — fetch design data from configured MCP servers.

Each MCP platform has a different URL format and tool API. This loader
parses user input, calls the appropriate MCP endpoint, and returns plain
text content suitable for LLM consumption.

Supported:
  - Stitch:  copy-pasted project/screen export block
  - Figma:    figma.com/design/{fileKey}/...?node-id={nodeId}
  - Calicat:  calicat.cn/design/{fileId}?node-id={layerId}
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Optional


# ──────────────────────────────────────────────────────────────
# MCP server registry
# ──────────────────────────────────────────────────────────────

def _discover_mcp_configs() -> dict[str, dict]:
    """Scan .mcp.json (project) and ~/.claude.json (user) for MCP entries.

    Returns a dict like {name: {type, url, headers}} for http/sse servers.
    Content-generation-only servers (modao-proto-mcp) are excluded.
    """
    result: dict[str, dict] = {}

    # Project config — resolve from src/utils/ up to project root
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    project_mcp = os.path.join(project_root, ".mcp.json")
    try:
        with open(project_mcp, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            for name, entry in cfg.get("mcpServers", {}).items():
                if entry.get("type") in ("http", "sse"):
                    result[name] = entry
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    # User config
    user_mcp = os.path.expanduser("~/.claude.json")
    try:
        with open(user_mcp, "r", encoding="utf-8") as f:
            cfg = json.load(f)
            for name, entry in cfg.get("mcpServers", {}).items():
                if entry.get("type") in ("http", "sse") and name not in result:
                    result[name] = entry
    except (FileNotFoundError, json.JSONDecodeError):
        pass

    # Exclude generation-only servers
    result.pop("modao-proto-mcp", None)
    result.pop("gitnexus", None)

    return result


# ──────────────────────────────────────────────────────────────
# URL / input parsers
# ──────────────────────────────────────────────────────────────

def _parse_figma_url(url: str) -> tuple[str, str] | None:
    """Extract (fileKey, nodeId) from a Figma URL.

    Examples:
      figma.com/design/ABC123/Name?node-id=1-2      → ('ABC123', '1:2')
      figma.com/design/ABC123/Name?node-id=1:2      → ('ABC123', '1:2')
    """
    m = re.search(r"figma\.com/design/([^/?]+)", url)
    if not m:
        return None
    file_key = m.group(1)
    node_m = re.search(r"node-id=([^&]+)", url)
    node_id = node_m.group(1).replace("-", ":") if node_m else "0:1"
    return file_key, node_id


def _parse_stitch_text(text: str) -> list[tuple[str, str]]:
    """Extract (project_id, screen_id) pairs from Stitch export text.

    Expected format:
      ## Project
      ID: 8378472124343132833

      ## Screens:
      1. Screen Name
          ID: 9eb33e8de0614d96a3ecfbb4625c2138
    """
    pairs: list[tuple[str, str]] = []
    project_m = re.search(r"ID:\s*(\d+)", text)
    if not project_m:
        project_m = re.search(r"(?:projects/|projectId[\"']?\s*[:=]\s*['\"]?)(\d+)", text, re.IGNORECASE)
    if not project_m:
        return pairs
    project_id = project_m.group(1)

    screen_ids = re.findall(r"ID:\s*([a-f0-9]{32})", text)
    if not screen_ids:
        screen_ids = re.findall(r"screens/([a-f0-9]{32})", text, re.IGNORECASE)
        if not screen_ids:
            s_m = re.search(r"([a-f0-9]{32})", text)
            if s_m:
                screen_ids = [s_m.group(1)]

    for sid in screen_ids:
        pairs.append((project_id, sid))
    return pairs


def _parse_calicat_url(url: str) -> tuple[str, str | None] | None:
    """Extract (file_id, layer_id) from a Calicat or modao URL.

    Examples:
      calicat.cn/design/2051914164513374208?node-id=uuid
      modao.cc/proto/Hr9qOjb8tfn5pgiTwDIdre
    """
    m = re.search(r"(?:calicat\.cn/design/|modao\.cc/proto/)([^/?]+)", url)
    if not m:
        return None
    file_id = m.group(1)
    node_m = re.search(r"node-id=([^&]+)", url)
    layer_id = node_m.group(1) if node_m else None
    return file_id, layer_id


def _parse_stitch_resource_name(text: str) -> str | None:
    """Extract a Stitch resource name: projects/{id}/screens/{id}."""
    m = re.search(r"projects/\d+/screens/[a-f0-9]{32}", text, re.IGNORECASE)
    return m.group(0) if m else None


# ──────────────────────────────────────────────────────────────
# MCP protocol helpers
# ──────────────────────────────────────────────────────────────

def _mcp_call(url: str, method: str, params: dict, headers: dict | None = None, rid: int = 1) -> dict:
    """Call an MCP tool via JSON-RPC over HTTP POST.

    Returns the full JSON response dict, or {'_error': message} on failure.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {"name": method, "arguments": params},
        "id": rid,
    }
    req_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if headers:
        req_headers.update(headers)

    try:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
        resp = urllib.request.urlopen(req, timeout=30)
        return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return {"_error": str(e)}


def _extract_text(result: dict) -> str:
    """Extract text content from an MCP tool call result."""
    if "_error" in result:
        return f"[MCP 错误] {result['_error']}"
    if result.get("isError"):
        content = result.get("content", [])
        if content:
            return content[0].get("text", str(result))
        return str(result)
    content = result.get("result", {}).get("content", [])
    if not content:
        # structuredContent fallback
        sc = result.get("result", {}).get("structuredContent", {})
        if sc:
            return json.dumps(sc, ensure_ascii=False, indent=2)
        return ""
    texts = []
    for item in content:
        if isinstance(item, dict) and item.get("type") == "text":
            texts.append(item["text"])
    return "\n".join(texts)


# ──────────────────────────────────────────────────────────────
# Main loader
# ──────────────────────────────────────────────────────────────

class MCPContentLoader:
    """Load design content from configured MCP servers."""

    AUTO_MCP_SERVERS = {
        "stitch",
        "figma",
        "calicat",
    }

    @staticmethod
    def available_platforms() -> list[str]:
        """Return sorted list of available MCP platforms."""
        configs = _discover_mcp_configs()
        available = []
        for name in sorted(configs):
            if name in MCPContentLoader.AUTO_MCP_SERVERS:
                available.append(name)
        return available

    def load(self, mcp_name: str, user_input: str) -> str:
        """Load content from an MCP server based on user input.

        Args:
            mcp_name: Platform name (stitch, figma, calicat).
            user_input: URL, resource name, or Stitch export block.

        Returns:
            Plain text content, or an error message string.
        """
        configs = _discover_mcp_configs()
        cfg = configs.get(mcp_name)
        if not cfg:
            return f"[MCP 不可用] '{mcp_name}' 未配置或未连接"

        url = cfg.get("url", "")
        headers = cfg.get("headers", {})

        if mcp_name == "stitch":
            return self._load_stitch(url, headers, user_input)
        elif mcp_name == "figma":
            return self._load_figma(url, headers, user_input)
        elif mcp_name == "calicat":
            return self._load_calicat(url, headers, user_input)
        else:
            return f"[MCP 未知平台] {mcp_name}"

    def _load_stitch(self, url: str, headers: dict, text: str) -> str:
        parsed = _parse_stitch_text(text)
        if not parsed:
            resource = _parse_stitch_resource_name(text)
            if resource:
                m = re.search(r"projects/(\d+)/screens/([a-f0-9]{32})", resource)
                if m:
                    parsed = [(m.group(1), m.group(2))]
        if not parsed:
            return "[Stitch 解析失败] 无法从输入中提取 Project ID 和 Screen ID。请粘贴 Stitch 导出的完整项目信息。"

        results: list[str] = []
        for project_id, screen_id in parsed:
            resource = f"projects/{project_id}/screens/{screen_id}"
            result = _mcp_call(url, "get_screen", {"name": resource}, headers)
            text_content = _extract_text(result)

            if text_content.startswith("[MCP 错误]"):
                results.append(f"[Stitch {screen_id[:8]}...] {text_content}")
                continue

            # Parse structured response
            try:
                data = json.loads(text_content)
            except json.JSONDecodeError:
                results.append(f"[Stitch {screen_id[:8]}...]\n{text_content[:2000]}")
                continue

            title = data.get("title", "未命名")
            dev_type = data.get("deviceType", "")
            lines = [f"### {title} ({dev_type})"]

            # Try to extract meaningful structure from the HTML/MCP response
            screenshot_url = ""
            html_url = ""
            if "screenshot" in data:
                screenshot_url = data["screenshot"].get("downloadUrl", "")
            if "htmlCode" in data:
                html_url = data["htmlCode"].get("downloadUrl", "")

            if html_url:
                try:
                    req = urllib.request.Request(html_url)
                    html_body = urllib.request.urlopen(req, timeout=15).read().decode("utf-8")
                    # Extract text from HTML
                    text_only = re.sub(r"<[^>]+>", " ", html_body)
                    text_only = re.sub(r"\s+", " ", text_only).strip()
                    lines.append(text_only[:5000])
                except Exception:
                    lines.append(f"(HTML 代码可访问: {html_url})")
            elif screenshot_url:
                lines.append(f"(截图: {screenshot_url})")
            else:
                lines.append(json.dumps(data, ensure_ascii=False, indent=2)[:5000])

            results.append("\n".join(lines))

        return "\n\n---\n\n".join(results) if results else "[Stitch] 未找到可解析的屏幕"

    def _load_figma(self, url: str, _headers: dict, text: str) -> str:
        parsed = _parse_figma_url(text)
        if not parsed:
            # Try raw fileKey:nodeId format
            m = re.match(r"([A-Za-z0-9]+)[:/](.+)", text.strip())
            if m:
                parsed = (m.group(1), m.group(2).replace("-", ":"))
        if not parsed:
            return "[Figma 解析失败] 无法从输入中提取 fileKey 和 nodeId。请粘贴完整的 Figma 链接 (figma.com/design/...?node-id=...)。"

        file_key, node_id = parsed
        result = _mcp_call(url, "get_design_context", {"fileKey": file_key, "nodeId": node_id})
        text_content = _extract_text(result)

        if text_content.startswith("[MCP 错误]"):
            return text_content

        # Return the design context (React+Tailwind code) as-is — the LLM can understand it
        return f"[Figma: {file_key} / {node_id}]\n\n{text_content}"

    def _load_calicat(self, url: str, _headers: dict, text: str) -> str:
        parsed = _parse_calicat_url(text)
        if not parsed:
            return "[Calicat 解析失败] 无法从输入中提取 file_id。请粘贴完整的 Calicat 链接。"

        file_id, layer_id = parsed

        results: list[str] = []
        # Get meta data first to understand structure
        result = _mcp_call(url, "get_meta_data", {"file_id": file_id})
        meta_text = _extract_text(result)
        results.append(f"### Calicat 页面结构\n{meta_text[:5000]}")

        # Get design data for the layer if specified
        if layer_id:
            result = _mcp_call(url, "get_design_data", {
                "file_id": file_id,
                "selected_layer_id": layer_id,
            })
            design_text = _extract_text(result)
            if not design_text.startswith("[MCP 错误]"):
                results.append(f"### Calicat 设计详情\n{design_text[:8000]}")

        return "\n\n---\n\n".join(results)


# Module-level singleton
mcp_loader = MCPContentLoader()
