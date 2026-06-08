#!/usr/bin/env node
/**
 * Midscene.js Runner — Node.js 执行引擎
 *
 * 由 Python 平台通过子进程调用，支持三种模式：
 *   - bridge: 连接用户已打开的 Chrome（通过 Midscene Chrome 插件）
 *   - playwright: Playwright 启动无头浏览器
 *   - playwright-headed: Playwright 启动可视浏览器
 *
 * 用法：
 *   npx tsx midscene_runner.ts --yaml /path/to/case.yaml --mode bridge
 *   npx tsx midscene_runner.ts --yaml /path/to/case.yaml --mode playwright
 *   npx tsx midscene_runner.ts --env /path/to/.env --yaml /path/to/case.yaml
 *
 * 输入：YAML 文件（标准 Midscene 格式）
 * 输出：JSON 逐行输出到 stdout（Python 解析）
 *   { type: "step_result", step: 1, result: "pass", duration: 1234 }
 *   { type: "step_result", step: 2, result: "fail", error: "..." }
 *   { type: "complete", result: "pass", passed: 5, failed: 0, total: 5 }
 */

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { chromium } from 'playwright';
import { PlaywrightAgent } from '@midscene/web/playwright';
import { AgentOverChromeBridge } from '@midscene/web/bridge-mode';

// Load .env if --env flag provided
const args = process.argv.slice(2);

function getArg(name: string): string | undefined {
  const idx = args.indexOf(name);
  return idx !== -1 && args[idx + 1] ? args[idx + 1] : undefined;
}

function hasFlag(name: string): boolean {
  return args.includes(name);
}

// ── Load environment ────────────────────────────────────────────────────────

const envFile = getArg('--env');
if (envFile) {
  // Load env file manually (dotenv not guaranteed to be available)
  try {
    const content = readFileSync(resolve(envFile), 'utf-8');
    for (const line of content.split('\n')) {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith('#')) continue;
      const eqIdx = trimmed.indexOf('=');
      if (eqIdx === -1) continue;
      const key = trimmed.slice(0, eqIdx).trim();
      let val = trimmed.slice(eqIdx + 1).trim();
      // Remove surrounding quotes
      if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
        val = val.slice(1, -1);
      }
      process.env[key] = val;
    }
  } catch (e) {
    console.error(`[runner] Failed to load env file: ${envFile}`);
  }
}

// ── Output helpers ──────────────────────────────────────────────────────────

function outputLine(data: Record<string, unknown>) {
  console.log(JSON.stringify(data));
}

function logToStderr(msg: string) {
  process.stderr.write(`[midscene-runner] ${msg}\n`);
}

// ── Parse YAML (simple parser) ──────────────────────────────────────────────
// We parse the YAML ourselves to avoid adding a YAML dependency.
// Supports the subset needed for Midscene test cases.

interface FlowStep {
  aiTap?: string;
  aiInput?: [string, string] | string[];
  aiAct?: string;
  aiAssert?: string;
  aiQuery?: { prompt: string; name?: string };
  aiScroll?: Record<string, unknown>;
  sleep?: number;
  [key: string]: unknown;
}

interface Task {
  name: string;
  flow: FlowStep[];
}

interface CaseYaml {
  target?: { url?: string; bridgeMode?: string; output?: string };
  tasks: Task[];
}

function parseSimpleYaml(content: string): CaseYaml {
  const lines = content.split('\n');
  const result: CaseYaml = { tasks: [] };
  let currentTask: Task | null = null;
  let currentFlow: FlowStep[] = [];
  let inTarget = false;
  let inFlow = false;
  let flowIndent = 0;

  for (const line of lines) {
    if (line.trim().startsWith('#') || line.trim() === '') continue;

    const indent = line.length - line.trimStart().length;
    const trimmed = line.trim();

    // Top-level keys
    if (indent === 0 || (indent < 2 && !inTarget && !inFlow)) {
      if (trimmed.startsWith('target:')) {
        inTarget = true;
        inFlow = false;
        continue;
      }
      if (trimmed.startsWith('tasks:')) {
        inTarget = false;
        inFlow = false;
        continue;
      }
    }

    // Target section
    if (inTarget && indent >= 2) {
      if (trimmed.startsWith('url:')) {
        result.target = result.target || {};
        result.target.url = trimmed.replace('url:', '').trim();
      } else if (trimmed.startsWith('bridgeMode:')) {
        result.target = result.target || {};
        result.target.bridgeMode = trimmed.replace('bridgeMode:', '').trim();
      } else if (trimmed.startsWith('output:')) {
        result.target = result.target || {};
        result.target.output = trimmed.replace('output:', '').trim();
      }
      if (indent < 2) inTarget = false;
    }

    // Task section
    if (trimmed.startsWith('- name:')) {
      // Save previous task
      if (currentTask) {
        currentTask.flow = currentFlow;
        result.tasks.push(currentTask);
      }
      currentTask = { name: trimmed.replace('- name:', '').trim(), flow: [] };
      currentFlow = [];
      inFlow = false;
      flowIndent = 0;
      continue;
    }

    if (trimmed === 'flow:' && currentTask) {
      inFlow = true;
      flowIndent = indent;
      continue;
    }

    // Flow steps
    if (inFlow && indent > flowIndent && currentTask) {
      // Strip YAML list marker "- " before matching step types
      const stepLine = trimmed.startsWith('- ') ? trimmed.slice(2).trim() : trimmed;
      const step: FlowStep = {};

      if (stepLine.startsWith('aiTap:')) {
        step.aiTap = extractQuoted(stepLine, 'aiTap:');
      } else if (stepLine.startsWith('aiInput:')) {
        const val = extractQuoted(stepLine, 'aiInput:');
        try { step.aiInput = JSON.parse(val); } catch { step.aiInput = [val]; }
      } else if (stepLine.startsWith('aiAct:')) {
        step.aiAct = extractQuoted(stepLine, 'aiAct:');
      } else if (stepLine.startsWith('aiAssert:')) {
        step.aiAssert = extractQuoted(stepLine, 'aiAssert:');
      } else if (stepLine.startsWith('aiQuery:')) {
        step.aiQuery = { prompt: extractQuoted(stepLine, 'aiQuery:') };
      } else if (stepLine.startsWith('aiScroll:')) {
        try { step.aiScroll = JSON.parse(extractQuoted(stepLine, 'aiScroll:')); } catch { step.aiScroll = { scrollType: 'down' }; }
      } else if (stepLine.startsWith('sleep:')) {
        step.sleep = parseInt(stepLine.replace('sleep:', '').trim()) || 3000;
      }

      if (Object.keys(step).length > 0) currentFlow.push(step);
    }
  }

  // Push last task
  if (currentTask) {
    currentTask.flow = currentFlow;
    result.tasks.push(currentTask);
  }

  return result;
}

function parseFlowStep(line: string): FlowStep | null {
  // aiTap: "text"
  if (line.startsWith('aiTap:')) {
    return { aiTap: extractQuoted(line, 'aiTap:') };
  }

  // aiInput: "text" or aiInput: ["text", "target"]
  if (line.startsWith('aiInput:')) {
    const val = extractQuoted(line, 'aiInput:');
    // Try JSON array first
    try {
      const arr = JSON.parse(val);
      return { aiInput: Array.isArray(arr) ? arr : [arr] };
    } catch {
      return { aiInput: [val] };
    }
  }

  // aiAssert: "text"
  if (line.startsWith('aiAssert:')) {
    return { aiAssert: extractQuoted(line, 'aiAssert:') };
  }

  // aiAct: "text"
  if (line.startsWith('aiAct:')) {
    return { aiAct: extractQuoted(line, 'aiAct:') };
  }

  // aiQuery: "text" or aiQuery: >
  if (line.startsWith('aiQuery:')) {
    const prompt = extractQuoted(line, 'aiQuery:');
    // Check for name: on next line (handled in multi-line support)
    return { aiQuery: { prompt } };
  }

  // aiScroll: { ... }
  if (line.startsWith('aiScroll:')) {
    try {
      const json = JSON.parse(extractQuoted(line, 'aiScroll:'));
      return { aiScroll: json };
    } catch {
      return { aiScroll: { scrollType: 'down' } };
    }
  }

  // sleep: 3000
  if (line.startsWith('sleep:')) {
    return { sleep: parseInt(line.replace('sleep:', '').trim()) || 3000 };
  }

  // name: output_var (for aiQuery, handled separately)
  if (line.startsWith('name:')) {
    return null; // Will be attached to previous aiQuery step
  }

  return null;
}

function extractQuoted(line: string, prefix: string): string {
  let val = line.slice(prefix.length).trim();
  // Remove surrounding quotes (single or double)
  if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
    val = val.slice(1, -1);
  }
  return val;
}

// ── Execute flow steps ──────────────────────────────────────────────────────

async function executeStep(
  agent: PlaywrightAgent | AgentOverChromeBridge,
  step: FlowStep,
  stepNum: number,
  totalSteps: number,
  debugMode: boolean,
): Promise<{ result: 'pass' | 'fail'; error?: string; duration: number }> {
  const t0 = Date.now();
  const t = step as Record<string, unknown>;

  try {
    if (t.aiTap) {
      logToStderr(`  Step ${stepNum}/${totalSteps}: aiTap("${t.aiTap}")`);
      await agent.aiTap(t.aiTap as string);

    } else if (t.aiInput) {
      const args = t.aiInput as string[];
      const target = args[1] || args[0];
      const value = args.length > 1 ? args[0] : '';
      logToStderr(`  Step ${stepNum}/${totalSteps}: aiInput("${value}", "${target}")`);
      await agent.aiInput(value, target);

    } else if (t.aiAct) {
      logToStderr(`  Step ${stepNum}/${totalSteps}: aiAct("${t.aiAct}")`);
      await agent.aiAct(t.aiAct as string);

    } else if (t.aiAssert) {
      logToStderr(`  Step ${stepNum}/${totalSteps}: aiAssert("${t.aiAssert}")`);
      await agent.aiAssert(t.aiAssert as string);

    } else if (t.aiQuery) {
      const q = t.aiQuery as { prompt: string; name?: string };
      logToStderr(`  Step ${stepNum}/${totalSteps}: aiQuery("${q.prompt}")`);
      const result = await agent.aiQuery(q.prompt);
      outputLine({ type: 'query_result', name: q.name || `step${stepNum}`, result });

    } else if (t.aiScroll) {
      logToStderr(`  Step ${stepNum}/${totalSteps}: aiScroll`);
      await agent.aiScroll(t.aiScroll as Record<string, unknown>);

    } else if (t.sleep) {
      logToStderr(`  Step ${stepNum}/${totalSteps}: sleep(${t.sleep}ms)`);
      await new Promise(r => setTimeout(r, t.sleep as number));

    } else {
      logToStderr(`  Step ${stepNum}/${totalSteps}: unknown step type, skipping`);
    }

    const duration = Date.now() - t0;
    // Cache hit heuristic: steps under 200ms likely used cached XPath (no AI call).
    // Known limitations:
    //   - Network errors return fast → misclassified as cache hit
    //   - Slow DOM verification on cache hit → misclassified as AI call
    //   - Midscene has no cache-hit callback; file mtime check is a possible future improvement
    const cached = duration < 200 && !t.sleep;
    outputLine({ type: 'step_result', step: stepNum, result: 'pass', duration, cached });

    // Debug mode: pause between steps
    if (debugMode && stepNum < totalSteps) {
      logToStderr('  Press Enter to continue...');
      await new Promise<void>(resolve => {
        process.stdin.once('data', () => resolve());
      });
    }

    return { result: 'pass', duration };

  } catch (error) {
    const duration = Date.now() - t0;
    const msg = error instanceof Error ? error.message : String(error);
    logToStderr(`  Step ${stepNum}/${totalSteps}: FAILED - ${msg}`);
    outputLine({ type: 'step_result', step: stepNum, result: 'fail', error: msg, duration, cached: false });
    return { result: 'fail', error: msg, duration };
  }
}

// ── Main ────────────────────────────────────────────────────────────────────

async function main() {
  const yamlPath = getArg('--yaml');
  if (!yamlPath) {
    console.error('Usage: npx tsx midscene_runner.ts --yaml <case.yaml> [--mode bridge|playwright|playwright-headed] [--debug]');
    process.exit(1);
  }

  const mode = getArg('--mode') || 'playwright';
  const debugMode = hasFlag('--debug');
  const cacheId = getArg('--cache-id') || 'default';

  // Parse YAML
  const yamlContent = readFileSync(resolve(yamlPath), 'utf-8');
  const caseYaml = parseSimpleYaml(yamlContent);

  if (!caseYaml.tasks.length) {
    console.error('No tasks found in YAML file');
    process.exit(1);
  }

  // Log parsed tasks for debugging
  for (const task of caseYaml.tasks) {
    logToStderr(`Task: ${task.name} (${task.flow.length} steps)`);
    task.flow.forEach((step, i) => {
      const t = step as Record<string, unknown>;
      const desc = t.aiTap ? `aiTap("${t.aiTap}")`
        : t.aiInput ? `aiInput(..., "${(t.aiInput as string[])[1] || (t.aiInput as string[])[0]}")`
        : t.aiAct ? `aiAct("${String(t.aiAct).substring(0, 40)}")`
        : t.aiAssert ? `aiAssert("${String(t.aiAssert).substring(0, 40)}")`
        : t.sleep ? `sleep(${t.sleep}ms)`
        : 'unknown';
      logToStderr(`  Step ${i + 1}: ${desc}`);
    });
  }

  const modelConfig = {
    MIDSCENE_MODEL_NAME: process.env.MIDSCENE_MODEL_NAME,
    MIDSCENE_MODEL_BASE_URL: process.env.MIDSCENE_MODEL_BASE_URL,
    MIDSCENE_MODEL_API_KEY: process.env.MIDSCENE_MODEL_API_KEY,
    MIDSCENE_MODEL_FAMILY: process.env.MIDSCENE_MODEL_FAMILY,
  };

  logToStderr(`Mode: ${mode}`);
  logToStderr(`Model: ${modelConfig.MIDSCENE_MODEL_NAME} (${modelConfig.MIDSCENE_MODEL_FAMILY})`);
  logToStderr(`Tasks: ${caseYaml.tasks.length}`);

  // ── Connect agent based on mode ──
  let agent: PlaywrightAgent | AgentOverChromeBridge;
  let cleanup: (() => Promise<void>) | null = null;

  if (mode === 'bridge') {
    // Bridge Mode — connect to user's Chrome via extension
    const bridge = new AgentOverChromeBridge({
      closeNewTabsAfterDisconnect: false,
    });

    const targetUrl = caseYaml.target?.url || 'about:blank';
    if (caseYaml.target?.bridgeMode === 'currentTab') {
      logToStderr('Connecting to current tab...');
      await bridge.connectCurrentTab();
    } else {
      logToStderr(`Opening new tab: ${targetUrl}`);
      await bridge.connectNewTabWithUrl(targetUrl);
    }
    logToStderr('Connected to Chrome!');
    agent = bridge;
    cleanup = async () => { await bridge.destroy(); };

  } else if (mode === 'cdp') {
    // CDP Mode — connect to an existing browser via CDP
    let cdpUrl = getArg('--cdp');
    if (!cdpUrl) {
      throw new Error('--cdp requires a URL (HTTP or WebSocket)');
    }

    // If HTTP URL, convert to WebSocket by querying /json/version
    if (cdpUrl.startsWith('http')) {
      logToStderr(`Querying CDP WebSocket URL from ${cdpUrl}...`);
      try {
        const resp = await fetch(`${cdpUrl}/json/version`);
        const data = await resp.json();
        if (data.webSocketDebuggerUrl) {
          cdpUrl = data.webSocketDebuggerUrl;
          logToStderr(`Got WebSocket URL: ${cdpUrl.substring(0, 60)}...`);
        }
      } catch (e) {
        logToStderr(`Warning: Failed to get WebSocket URL from /json/version: ${e}`);
      }
    }

    logToStderr(`Connecting via CDP: ${cdpUrl.substring(0, 60)}...`);

    // Add timeout for CDP connection
    const cdpTimeout = setTimeout(() => {
      logToStderr('ERROR: CDP connection timed out after 15s');
      process.exit(1);
    }, 15000);

    let browser;
    try {
      browser = await chromium.connectOverCDP(cdpUrl);
    } catch (e) {
      clearTimeout(cdpTimeout);
      throw new Error(`CDP connection failed: ${e}`);
    }
    clearTimeout(cdpTimeout);

    const context = browser.contexts()[0];
    if (!context) {
      throw new Error('No browser context found via CDP');
    }
    const pages = context.pages();
    logToStderr(`Found ${pages.length} page(s), URLs: ${pages.map(p => p.url()).join(', ')}`);

    let page;
    if (pages.length > 0) {
      page = pages[0];
    } else {
      // Fallback: no existing pages via CDP — create new and navigate
      logToStderr('No existing pages found via CDP — creating new page');
      page = await context.newPage();
    }
    logToStderr(`Connected! Page: ${page.url().substring(0, 80)}`);

    // Navigate to target URL in CDP mode
    const targetUrl = caseYaml.target?.url;
    if (targetUrl) {
      logToStderr(`Navigating to: ${targetUrl}`);
      await page.goto(targetUrl, { waitUntil: 'load', timeout: 30000 });
      await page.waitForTimeout(3000);
      logToStderr(`Now on: ${page.url().substring(0, 80)}`);
    }

    agent = new PlaywrightAgent(page, {
      cache: { id: cacheId, strategy: 'read-write', dir: './midscene_cache' },
      modelConfig,
      forceChromeSelectRendering: true,
    });
    // CDP mode: do NOT close browser — Python manages it
    cleanup = async () => { logToStderr('CDP mode: skipping browser close (managed by Python)'); };

  } else {
    // Playwright mode — launch own browser (with optional storage state)
    const headless = mode === 'playwright';
    logToStderr(`Launching browser (headless: ${headless})...`);

    const browser = await chromium.launch({
      headless,
      args: ['--no-sandbox', '--disable-setuid-sandbox'],
    });

    // Load storage state if provided (for auth transfer from Python)
    const storageStateFile = getArg('--storage-state');
    const ctxOptions: Record<string, unknown> = {};
    if (storageStateFile) {
      try {
        const stateContent = readFileSync(resolve(storageStateFile), 'utf-8');
        ctxOptions.storageState = JSON.parse(stateContent);
        logToStderr(`Loaded storage state: ${ctxOptions.storageState.cookies?.length || 0} cookies`);
      } catch (e) {
        logToStderr(`Warning: Failed to load storage state: ${e}`);
      }
    }

    ctxOptions.viewport = { width: 1920, height: 1080 };
    const context = await browser.newContext(ctxOptions);
    const page = await context.newPage();

    // Navigate to target URL
    const targetUrl = caseYaml.target?.url;
    if (targetUrl) {
      logToStderr(`Navigating to: ${targetUrl}`);
      await page.goto(targetUrl, { waitUntil: 'load', timeout: 30000 });
      await page.waitForTimeout(3000);
    }

    const pwAgent = new PlaywrightAgent(page, {
      cache: { id: cacheId, strategy: 'read-write', dir: './midscene_cache' },
      modelConfig,
      forceChromeSelectRendering: true,
    });

    agent = pwAgent;
    cleanup = async () => {
      await pwAgent.destroy();
      await browser.close();
    };
  }

  // ── Execute tasks ──
  let allPassed = true;
  let totalPassed = 0;
  let totalFailed = 0;
  let totalSteps = 0;

  for (const task of caseYaml.tasks) {
    logToStderr(`\nTask: ${task.name} (${task.flow.length} steps)`);
    outputLine({ type: 'task_start', name: task.name, steps: task.flow.length });

    for (let i = 0; i < task.flow.length; i++) {
      totalSteps++;
      const stepStart = Date.now();
      logToStderr(`  [${i + 1}/${task.flow.length}] 开始执行...`);
      const stepResult = await executeStep(agent, task.flow[i], i + 1, task.flow.length, debugMode);
      const stepDuration = Date.now() - stepStart;
      logToStderr(`  [${i + 1}/${task.flow.length}] 完成: ${stepResult.result} (${stepDuration}ms)`);
      if (stepDuration > 60000) {
        logToStderr(`  ⚠️ 警告: 步骤 ${i + 1} 耗时 ${Math.round(stepDuration / 1000)}s，可能卡在元素定位`);
      }
      if (stepResult.result === 'pass') {
        totalPassed++;
      } else {
        totalFailed++;
        allPassed = false;
      }
    }
  }

  // ── Complete ──
  outputLine({
    type: 'complete',
    result: allPassed ? 'pass' : 'fail',
    passed: totalPassed,
    failed: totalFailed,
    total: totalSteps,
  });

  logToStderr(`\nComplete: ${totalPassed}/${totalSteps} passed`);

  // ── Cleanup ──
  if (cleanup) {
    try { await cleanup(); } catch (e) {
      logToStderr(`Cleanup error: ${e}`);
    }
  }
}

main().catch((error) => {
  logToStderr(`Fatal error: ${error}`);
  outputLine({ type: 'complete', result: 'error', error: String(error) });
  process.exit(1);
});
