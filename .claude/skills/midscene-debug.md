# Midscene 执行调试技能

当用户报告 Midscene 执行失败时，按以下步骤排查。

## 执行链路

```
用户点击执行
  → execute.py (_run_single_case)
    → run_midscene_subprocess() [midscene_yaml.py]
      → case_to_midscene_yaml() 生成 YAML
      → subprocess.Popen() 启动 Node.js
        → midscene_runner.ts 解析 YAML + 执行步骤
      → parse_runner_output() 解析 stdout JSON
      → build_step_results() + build_midscene_stats()
    → 返回 ExecutionResult
```

## 排查清单

### 1. 检查 YAML 内容

```bash
# 查看生成的 YAML 文件
cat /tmp/midscene_TC-XXXX.yaml
# 确认：
# - target.url 是否正确
# - flow 步骤是否完整
# - aiTap/aiInput 的描述是否精确
```

### 2. 检查 Node.js stderr 日志

stderr 日志在 Python 的 `logger.info("[midscene:node] ...")` 输出中。寻找：

| 日志关键词 | 含义 |
|-----------|------|
| `Step N/M: aiTap("xxx")` | 正在执行 aiTap |
| `⚠️ 警告: 步骤 N 耗时 Xs` | 该步骤卡住了，检查 AI 是否找不到元素 |
| `FAILED - xxx` | 步骤执行失败，错误信息在后面 |
| `Found 0 page(s)` | CDP 模式连接后没有找到页面 |
| `No tasks found in YAML` | YAML 解析失败，检查 YAML 格式 |

### 3. 常见失败原因

| 症状 | 可能原因 | 解决方向 |
|------|---------|---------|
| 超时 300s | Midscene AI 找不到元素，无限重试 | 检查 selector_hint 描述是否精确 |
| 0 步骤 | CDP 连接后 pages 为空 | 检查 CDP endpoint，确认 Python 侧浏览器已启动 |
| `ENOENT: midscene_XXX.yaml` | YAML 文件被清理后又被访问 | 通常是 stop 按钮导致的 rerun，检查 session_state |
| 全部步骤 fail | 页面未正确导航 | 检查 target.url 和 hash 路由 |
| Bridge 连接失败 | Midscene Chrome 插件未安装/未授权 | 提示用户安装插件并点 Allow |

### 4. CDP 模式特殊检查

```python
# 确认 CDP endpoint 有效
session_mgr.cdp_endpoint  # 应该是 ws://... 或 http://...
```

Node.js runner 日志会输出：
```
Found N page(s), URLs: https://...
```
如果 `Found 0 page(s)`，说明 CDP 连接成功但没有枚举到页面——常见于 Python 侧刚启动浏览器时。

### 5. Bridge 模式特殊检查

Node.js runner 日志会输出：
```
waiting for bridge to connect...
one client connected
Bridge connected, cli-side version v1.9.1
```
如果卡在 `waiting for bridge to connect...`，用户需要在 Chrome 中点 Allow。

## 关键文件

| 文件 | 作用 |
|------|------|
| `src/ui/pages/execute.py` | UI 入口，runner 分发逻辑 |
| `src/drivers/midscene_yaml.py` | YAML 转换 + subprocess 执行 |
| `scripts/midscene_runner.ts` | Node.js 执行引擎 |
| `.env.midscene` | 模型配置（API key, model name） |
| `midscene_run/report/` | Midscene HTML 报告（调试用） |
