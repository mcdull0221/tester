#!/usr/bin/env python
"""Phase 2 Demo Script — seed knowledge base + generate cases.

Creates sample knowledge documents, imports them, generates test cases,
and prints a demo summary.

Usage:
    python scripts/seed_phase2_demo.py
"""
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.knowledge.ingestion_pipeline import IngestionPipeline
from src.knowledge.embedding_provider import StubEmbeddingProvider
from src.knowledge.rag_engine import RAGEngine
from src.knowledge.knowledge_store import KnowledgeStore
from src.knowledge.doc_index_store import DocIndexStore
from src.agents.case_generator import CaseGenerationAgent
from src.drivers.pokb import PageObjectKB
from src.storage.case_store import CaseStore


SAMPLE_DOCS = {
    "login_requirements.md": """# 登录功能需求文档

## 账号密码登录

### 正常流程
1. 用户打开登录页面 (/auth/login)
2. 输入正确的用户名和密码
3. 点击"登录"按钮
4. 系统验证通过，跳转到首页仪表盘

### 异常流程
- **用户名或密码错误**: 显示红色错误提示 "用户名或密码错误"
- **连续登录失败**: 5次失败后锁定账号30分钟，显示 "账号已锁定，请30分钟后重试"
- **空表单提交**: 用户名或密码为空时，登录按钮置灰不可点击
- **网络异常**: 显示 "网络连接失败，请检查网络" 提示

### 页面元素说明
- 用户名输入框: input[name='username'], placeholder="请输入用户名"
- 密码输入框: input[name='password'], placeholder="请输入密码"
- 登录按钮: button[type='submit'], 文字:"登录"
- 忘记密码链接: a:has-text('忘记密码')
- 注册链接: a:has-text('注册新账号')

## 验证码登录
- 支持手机号+验证码登录
- 点击"获取验证码"按钮后60秒倒计时
- 验证码6位数字

## 第三方登录
- 微信扫码登录
- 支付宝登录
- 首次第三方登录需绑定手机号
""",

    "order_requirements.md": """# 订单管理需求文档

## 创建订单

### 基本流程
1. 进入订单列表页，点击"新建订单"按钮
2. 填写客户信息：客户名称、联系电话、收货地址
3. 添加商品：搜索商品SKU，输入数量
4. 系统自动计算订单金额
5. 点击"提交订单"
6. 订单创建成功，跳转到订单详情页

### 校验规则
- 客户名称为必填，最大50字符
- 联系电话为必填，格式验证
- 至少包含一个商品
- 商品数量必须大于0且不超过库存

### 订单状态流转
待支付 → 已支付 → 已发货 → 已签收 → 已完成
可取消 (待支付/已支付状态)
可退款 (已支付/已发货状态)

## 订单查询
- 支持按订单号精确搜索
- 支持按状态筛选：待支付、已支付、已发货、已签收、已完成、已取消
- 支持按日期范围筛选
- 支持按客户名称模糊搜索
- 列表默认按创建时间倒序
""",

    "user_profile_requirements.md": """# 用户中心需求文档

## 个人资料管理

### 查看资料
- 显示用户头像、昵称、手机号、邮箱
- 显示账号创建时间和最后登录时间

### 修改资料
- 支持修改昵称（2-20字符）
- 支持修改头像（上传图片，最大5MB，支持jpg/png）
- 支持修改手机号（需短信验证）
- 修改邮箱（需邮箱验证）

### 安全设置
- 修改密码：需输入旧密码+新密码+确认新密码
- 新密码要求：8-32位，包含字母和数字
- 修改成功后强制重新登录

## 收货地址管理
- 最多添加20个收货地址
- 支持设置默认地址
- 地址信息：收货人、联系电话、省市区、详细地址
""",
}


def main():
    print("=" * 60)
    print("  Phase 2 Demo: Knowledge Base + AI Case Generation")
    print("=" * 60)

    # 1. Setup stores
    db_path = "data/platform.db"
    case_store = CaseStore(db_path)
    pokb = PageObjectKB()

    embedder = StubEmbeddingProvider()
    kb = KnowledgeStore(embedding_provider=embedder)
    doc_index = DocIndexStore()
    pipeline = IngestionPipeline(
        knowledge_store=kb,
        doc_index_store=doc_index,
        embedder=embedder,
    )
    rag = RAGEngine(kb, top_k=8, similarity_threshold=0.0)

    # 2. Ingest sample documents
    print("\n[Step 1] Ingesting sample knowledge documents...")
    tmp_dir = Path(tempfile.gettempdir()) / "phase2_demo_docs"
    tmp_dir.mkdir(exist_ok=True)

    for filename, content in SAMPLE_DOCS.items():
        doc_path = tmp_dir / filename
        doc_path.write_text(content, encoding='utf-8')
        result = pipeline.ingest_file(doc_path, project_name="demo")
        icon = "+" if result["status"] == "ingested" else "~"
        print(f"  {icon} {filename}: {result['chunk_count']} chunks ({result['status']})")

    # 3. Show KB stats
    print("\n[Step 2] Knowledge Base Statistics:")
    stats = pipeline.get_stats()
    print(f"  Documents: {stats.get('document_count', 0)}")
    print(f"  Chunks: {stats.get('chunk_count', 0)}")
    print(f"  Embedding dim: {stats.get('embedding_dim', '?')}")

    # 4. Test search
    print("\n[Step 3] Testing KB search...")
    search_queries = ["用户登录流程", "订单创建", "密码修改"]
    for query in search_queries:
        results = rag.search(query, top_k=3)
        print(f"  '{query}': {len(results)} results")
        if results:
            print(f"    Top: [{results[0].hybrid_score:.3f}] {results[0].content[:60]}...")

    # 5. Generate test cases
    print("\n[Step 4] Generating test cases...")
    agent = CaseGenerationAgent(
        case_store=case_store,
        rag_engine=rag,
        pokb=pokb,
    )

    modules_to_generate = ["登录模块", "订单模块", "用户中心"]
    all_case_ids = []

    for module in modules_to_generate:
        result = agent.generate(module_name=module, max_cases=2)
        print(f"  {module}: {len(result.case_ids)} cases generated")
        for cid in result.case_ids:
            case = case_store.get(cid)
            if case:
                print(f"    {cid}: [{case.priority}] {case.test_item}")
        all_case_ids.extend(result.case_ids)
        if result.pokb_ids:
            print(f"    POKB bindings: {len(result.pokb_ids)} selectors")

    # 6. Summary
    print(f"\n{'=' * 60}")
    print(f"  Demo Complete Summary")
    print(f"  {'─' * 40}")
    print(f"  KB Documents:  {stats.get('document_count', 0)}")
    print(f"  KB Chunks:     {stats.get('chunk_count', 0)}")
    print(f"  Cases in DB:   {case_store.count()}")
    print(f"  POKB entries:  {pokb.get_health_summary()['active_entries']}")
    print(f"  Generated:     {len(all_case_ids)} cases")
    print(f"{'=' * 60}")

    # 7. Cleanup
    case_store.close()
    pokb.close()
    pipeline.close()

    # Cleanup temp docs
    for f in tmp_dir.glob("*.md"):
        f.unlink()
    tmp_dir.rmdir()

    print("\nPhase 2 Demo completed successfully!")


if __name__ == "__main__":
    main()
