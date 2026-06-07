"""Convert Swagger/OpenAPI v3 JSON to Markdown for RAG ingestion."""
import json
from collections import defaultdict


def main():
    spec_path = "E:/vibe coding/智能体自动化测试平台/data/swagger_v3.txt"
    with open(spec_path, "r", encoding="utf-8") as f:
        spec = json.load(f)

    info = spec.get("info", {})
    paths = spec.get("paths", {})
    schemas = spec.get("components", {}).get("schemas", {})

    by_tag = defaultdict(list)
    for p, methods in paths.items():
        for method, detail in methods.items():
            if method not in ("get", "post", "put", "delete", "patch"):
                continue
            tags = detail.get("tags", ["未分类"])
            for tag in tags:
                by_tag[tag].append({
                    "method": method.upper(),
                    "path": p,
                    "summary": detail.get("summary", ""),
                    "description": detail.get("description", ""),
                    "request_body": detail.get("requestBody", {}),
                    "parameters": detail.get("parameters", []),
                    "responses": detail.get("responses", {}),
                })

    out_path = "E:/vibe coding/智能体自动化测试平台/data/rag_swagger_api.md"
    with open(out_path, "w", encoding="utf-8") as out:
        out.write(f"# {info.get('title', 'API')} v{info.get('version', '?')}\n\n")
        out.write(f"> 自动从 Swagger/OpenAPI 文档生成 | 服务地址: http://192.0.2.11:8080\n\n")
        out.write(f"共 **{len(paths)}** 个 API 端点，分属 **{len(by_tag)}** 个功能模块。\n\n")
        out.write("---\n\n")

        # TOC
        out.write("## 目录\n\n")
        for i, tag in enumerate(sorted(by_tag.keys()), 1):
            anchor = tag.replace(" ", "-")
            out.write(f"{i}. [{tag}](#{anchor}) ({len(by_tag[tag])}个接口)\n")
        out.write("\n---\n\n")

        for tag in sorted(by_tag.keys()):
            ops = by_tag[tag]
            out.write(f"## {tag}\n\n")
            out.write(f"**{len(ops)} 个接口**\n\n")

            for op in ops:
                out.write(f"### {op['method']} {op['path']}\n\n")
                out.write(f"**{op['summary']}**\n\n")
                if op["description"]:
                    out.write(f"{op['description']}\n\n")

                # Parameters
                params = op.get("parameters", [])
                if params:
                    out.write("| 参数 | 位置 | 类型 | 必填 | 说明 |\n")
                    out.write("|------|------|------|------|------|\n")
                    for pm in params:
                        pschema = pm.get("schema", {})
                        ptype = pschema.get("type", "")
                        ref = pschema.get("$ref", "")
                        if ref:
                            ptype = ref.split("/")[-1]
                        out.write(
                            f"| {pm.get('name','')} | {pm.get('in','')} | {ptype} | "
                            f"{'是' if pm.get('required') else '否'} | {pm.get('description','')} |\n"
                        )
                    out.write("\n")

                # Request body
                rb = op.get("request_body", {})
                if rb:
                    for ct, ct_detail in rb.get("content", {}).items():
                        schema_ref = ct_detail.get("schema", {}).get("$ref", "")
                        if schema_ref:
                            schema_name = schema_ref.split("/")[-1]
                            out.write(f"**请求体**: `{schema_name}`\n\n")
                            if schema_name in schemas:
                                s = schemas[schema_name]
                                props = s.get("properties", {})
                                if props:
                                    out.write("| 字段 | 类型 | 说明 |\n")
                                    out.write("|------|------|------|\n")
                                    for pname, pdetail in list(props.items())[:30]:
                                        ptype = pdetail.get("type", "object")
                                        pref = pdetail.get("$ref", "")
                                        if pref:
                                            ptype = pref.split("/")[-1]
                                        out.write(
                                            f"| {pname} | {ptype} | {pdetail.get('description','')} |\n"
                                        )
                                    if len(props) > 30:
                                        out.write(f"| ... | ... | (共{len(props)}个字段) |\n")
                                    out.write("\n")

                # Response 200
                resp200 = op.get("responses", {}).get("200", {})
                if resp200:
                    for ct, ct_detail in resp200.get("content", {}).items():
                        schema = ct_detail.get("schema", {})
                        data_props = schema.get("properties", {}).get("data", {})
                        data_ref = data_props.get("$ref", "")
                        items = data_props.get("items", {})
                        items_ref = items.get("$ref", "")
                        if data_ref:
                            schema_name = data_ref.split("/")[-1]
                            out.write(f"**响应**: `R[{schema_name}]`\n\n")
                        elif items_ref:
                            schema_name = items_ref.split("/")[-1]
                            out.write(f"**响应**: `R[List[{schema_name}]]`\n\n")
                        else:
                            for ao in schema.get("allOf", []):
                                a_ref = ao.get("$ref", "")
                                if a_ref:
                                    out.write(f"**响应**: `{a_ref.split('/')[-1]}`\n\n")

                out.write("---\n\n")

    print(f"Generated: {out_path}")
    print(f"Modules: {len(by_tag)}, Endpoints: {sum(len(v) for v in by_tag.values())}")


if __name__ == "__main__":
    main()
