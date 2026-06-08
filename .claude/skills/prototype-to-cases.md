# 原型→测试用例生成技能

当用户提供产品原型（墨刀/HTML/文档）并要求生成测试用例时，按以下流程执行。

## 流程

```
1. 读取原型内容（浏览器/HTML文件/API文档）
2. 结构化提取：页面清单、UI组件、交互操作、业务规则
3. 设计用例大纲：覆盖正向/负向/边界/状态转换
4. 自评审：前置条件清晰度、步骤可执行性、预期结果明确性
5. 写入数据库：通过 CaseStore.insert()
```

## 用例格式规范

```python
TestCase(
    case_id="TC-YYYYMMDD-NNNN",     # 自动生成
    sub_function="模块-场景-具体目标",  # 如"新增网点-正向流程-完整提交"
    test_item="验证xxx行为",           # 一句话描述
    priority="P0/P1/P2/P3",
    scenario_type="positive/negative/boundary/state_transition",
    preconditions="1. xxx；2. xxx。",  # 序号列表
    expected_result="预期结果描述",
    test_steps=[TestStep(step=1, action="navigate", selector_hint="", action_type="navigate")],
    module_path="项目/平台/功能模块/页面",
    source_type="AI生成",
)
```

## 优先级规则

| 场景 | 优先级 | 说明 |
|------|--------|------|
| 核心正向流程 | P0 | 主路径，必须通过 |
| 输入校验（空值/格式） | P1 | 常见异常 |
| 状态切换 | P1 | 如"已回复→修改回复" |
| 边界值 | P2 | 超长/极值/空数据 |
| 统计/展示类 | P2 | 非功能性 |

## action_type 映射

| 操作 | action_type | selector_hint 示例 |
|------|-------------|-------------------|
| 导航到页面 | navigate | — |
| 点击按钮 | click | "新增网点" |
| 输入文本 | fill | "设备编号输入框" |
| 下拉选择 | select | "代理商下拉选择器" |
| 勾选复选框 | check | "选择用户A" |
| 上传文件 | upload | "上传模板" |
| API 调用 | act | "通过API插入测试数据" |
| 验证元素 | assert_visible | "统计卡片有值" |

## 原型读取方式

| 来源 | 方式 | 注意事项 |
|------|------|---------|
| 墨刀 (modao.cc) | Playwright 打开 URL | SPA 页面需 wait_for_timeout |
| HTML 文件 | 直接读取 | 静态内容可读，JS 动态内容需浏览器渲染 |
| Calicat | MCP 工具 | 仅限 Calicat 自己的原型 |
| Swagger/API 文档 | 读取 Markdown/JSON | 接口用例需要 API 地址 |

## 数据准备

用例执行前需要测试数据：
- **UI 可准备的数据**：通过页面表单创建
- **API 可准备的数据**：用例步骤中标注 `action_type="act"` 调用 API
- **需外部配合的数据**：在前置条件中标注"需xxx配合"

## 关键文件

| 文件 | 作用 |
|------|------|
| `src/storage/case_model.py` | TestCase + TestStep 数据结构 |
| `src/storage/case_store.py` | 用例 CRUD |
| `src/formatters/field_mapping.py` | 字段映射规则 |
| `tests/unit/test_midscene_yaml.py` | 用例格式参考 |
