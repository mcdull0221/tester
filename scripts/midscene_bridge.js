#!/usr/bin/env node
/**
 * Midscene.js Bridge Service — Standalone Browser Edition
 *
 * Launches its own Playwright browser and exposes Midscene PlaywrightAgent
 * via HTTP. Python drives all navigation + actions through this bridge.
 *
 * Why standalone: Python Playwright uses PipeTransport (not WebSocket),
 * so we can't share the same browser via CDP. The bridge manages its own
 * browser, with authentication passed via storage state JSON.
 *
 * Endpoints:
 *   POST /api/start      — Launch browser, optionally load auth state
 *   POST /api/navigate   — Navigate to a URL
 *   POST /api/action     — Single-step AI action
 *   POST /api/act        — Complex natural-language instruction
 *   POST /api/query      — Query page content via AI
 *   POST /api/screenshot — Take screenshot, return base64
 *   POST /api/destroy    — Clean up everything
 *   GET  /api/health     — Health check
 */

import http from 'node:http';
import { chromium } from 'playwright';
import { PlaywrightAgent } from '@midscene/web/playwright';

// ── State ─────────────────────────────────────────────────────────────────────
let agent = null;
let browser = null;
let context = null;
let page = null;

// ── Request Helpers ───────────────────────────────────────────────────────────

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf-8')));
    req.on('error', reject);
  });
}

function sendJSON(res, status, data) {
  const body = data === null ? '' : JSON.stringify(data);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Access-Control-Allow-Origin': '*',
  });
  res.end(body);
}

// ── Route Handlers ────────────────────────────────────────────────────────────

/**
 * POST /api/start
 * Launch a new browser with optional storage state for authentication.
 */
async function handleStart(body) {
  const { storageState, headless = true, viewport, baseUrl } = body;

  // Close previous
  if (agent) { try { await agent.destroy(); } catch (_) {} agent = null; }
  if (browser) { try { await browser.close(); } catch (_) {} browser = null; }

  browser = await chromium.launch({
    headless,
    args: ['--no-sandbox', '--disable-setuid-sandbox'],
  });

  const ctxOptions = {};
  if (viewport) {
    ctxOptions.viewport = { width: viewport.width || 1920, height: viewport.height || 1080 };
  }
  if (storageState) {
    ctxOptions.storageState = storageState;
    console.log(`[bridge] Loaded storage state: ${storageState.cookies?.length || 0} cookies, ${storageState.origins?.length || 0} origins`);
  } else {
    console.warn('[bridge] No storage state provided — browser will not be authenticated');
  }

  context = await browser.newContext(ctxOptions);
  page = await context.newPage();

  // Navigate to base URL only if explicitly provided AND not about:blank
  if (baseUrl && !baseUrl.includes('about:blank')) {
    console.log(`[bridge] Navigating to: ${baseUrl}`);
    await page.goto(baseUrl, { waitUntil: 'load', timeout: 30000 });
    await page.waitForTimeout(2500);
    console.log(`[bridge] Landed on: ${page.url()}`);
  } else {
    console.log(`[bridge] Skipping initial navigation (no baseUrl or about:blank)`);
  }

  // Build model config: prefer env vars, fallback to body.modelConfig
  const mc = {};
  const envKeys = ['MIDSCENE_MODEL_NAME', 'MIDSCENE_MODEL_BASE_URL', 'MIDSCENE_MODEL_API_KEY', 'MIDSCENE_MODEL_FAMILY'];
  for (const k of envKeys) {
    if (process.env[k]) mc[k] = process.env[k];
  }
  // Also merge from body if provided (body keys are lowercase: model_name → MIDSCENE_MODEL_NAME)
  if (body.modelConfig) {
    const m = body.modelConfig;
    if (m.model_name && !mc.MIDSCENE_MODEL_NAME) mc.MIDSCENE_MODEL_NAME = m.model_name;
    if (m.base_url && !mc.MIDSCENE_MODEL_BASE_URL) mc.MIDSCENE_MODEL_BASE_URL = m.base_url;
    if (m.api_key && !mc.MIDSCENE_MODEL_API_KEY) mc.MIDSCENE_MODEL_API_KEY = m.api_key;
    if (m.model_family && !mc.MIDSCENE_MODEL_FAMILY) mc.MIDSCENE_MODEL_FAMILY = m.model_family;
  }

  console.log(`[bridge] Model config: name=${mc.MIDSCENE_MODEL_NAME || 'MISSING'}, family=${mc.MIDSCENE_MODEL_FAMILY || 'MISSING'}`);

  // Create Midscene agent
  agent = new PlaywrightAgent(page, {
    generateReport: true,
    reportFileName: `midscene_${Date.now()}`,
    forceSameTabNavigation: true,
    autoPrintReportMsg: true,
    modelConfig: Object.keys(mc).length > 0 ? mc : undefined,
  });

  return {
    ok: true,
    url: page.url(),
    title: await page.title(),
  };
}

/**
 * POST /api/navigate
 * Navigate to a URL on the current page.
 */
async function handleNavigate(body) {
  ensureAgent();
  const { url, waitUntil = 'load', timeout = 30000 } = body;

  await page.goto(url, { waitUntil, timeout });
  // Wait for SPA render
  await page.waitForTimeout(2000);

  return { ok: true, url: page.url(), title: await page.title() };
}

/**
 * POST /api/action
 * Single-step AI action.
 */
async function handleAction(body) {
  ensureAgent();
  const { actionType, target, value, scrollParam, timeoutMs } = body;

  switch (actionType) {
    case 'tap':
      await agent.aiTap(target);
      break;
    case 'input':
      await agent.aiInput(value, target);
      break;
    case 'hover':
      await agent.aiHover(target);
      break;
    case 'scroll':
      await agent.aiScroll(scrollParam || { scrollType: 'down' }, target);
      break;
    case 'clearInput':
      await agent.aiClearInput(target);
      break;
    case 'keyboardPress':
      await agent.aiKeyboardPress(target);
      break;
    case 'waitFor':
      await agent.aiWaitFor(target, { timeoutMs: timeoutMs || 10000 });
      break;
    case 'assert':
      await agent.aiAssert(target);
      break;
    default:
      throw new Error(`Unknown actionType: "${actionType}"`);
  }

  return { ok: true };
}

/**
 * POST /api/act
 * Complex natural-language instruction with auto-planning.
 */
async function handleAct(body) {
  ensureAgent();
  const { prompt, deepThink } = body;
  const result = await agent.aiAct(prompt, { ...(deepThink ? { deepThink: true } : {}) });
  return { ok: true, result: result || null };
}

/**
 * POST /api/query
 * Query page content using AI.
 */
async function handleQuery(body) {
  ensureAgent();
  const result = await agent.aiQuery(body.prompt);
  return { ok: true, result };
}

/**
 * POST /api/go-back
 * Navigate back one page (deterministic, no AI).
 */
async function handleGoBack() {
  ensureAgent();
  await page.goBack();
  await page.waitForTimeout(1000);
  return { ok: true, url: page.url() };
}

/**
 * POST /api/page-info
 * Get current page URL and title (deterministic, no AI).
 */
async function handlePageInfo() {
  ensureAgent();
  return { ok: true, url: page.url(), title: await page.title() };
}

/**
 * POST /api/slider-drag
 * Drag slider captcha to the right end using Playwright DOM (deterministic, no AI).
 * Params: selector (CSS selector for slider handle), optional trackSelector
 */
async function handleSliderDrag(body) {
  ensureAgent();
  const { selector, trackSelector } = body;

  // Find slider handle
  const sliderSel = selector || '[name="captcha-action"], .slider-btn, .captcha-slider';
  const slider = await page.locator(sliderSel).first();
  if (!(await slider.isVisible({ timeout: 3000 }).catch(() => false))) {
    return { ok: false, error: 'Slider handle not found' };
  }

  const sliderBox = await slider.boundingBox();
  if (!sliderBox) return { ok: false, error: 'Cannot get slider bounding box' };

  // Find track: use the parent element of the slider (the track container)
  let trackBox = null;
  try {
    const parent = await slider.locator('..').first();
    trackBox = await parent.boundingBox();
  } catch (_) {}

  // Fallback: find by track selector
  if (!trackBox) {
    try {
      const trackSel = trackSelector || '[id*="captcha"], [class*="captcha"]';
      const track = await page.locator(trackSel).first();
      trackBox = await track.boundingBox();
    } catch (_) {}
  }

  // Final fallback: estimate track extends 400px right of slider
  if (!trackBox) {
    trackBox = { x: sliderBox.x - 10, width: sliderBox.width + 400, y: sliderBox.y };
  }

  const startX = sliderBox.x + sliderBox.width / 2;
  const startY = sliderBox.y + sliderBox.height / 2;
  // End at track right edge minus half slider width (slider center at track end)
  const endX = trackBox.x + trackBox.width - sliderBox.width / 2;

  // Slow human-like drag
  await page.mouse.move(startX, startY);
  await page.waitForTimeout(200);
  await page.mouse.down();
  await page.waitForTimeout(100);
  const steps = 25;
  for (let i = 0; i < steps; i++) {
    const progress = (i + 1) / steps;
    const eased = progress * progress * (3 - 2 * progress); // ease-in-out
    const curX = startX + (endX - startX) * eased;
    await page.mouse.move(curX, startY);
    await page.waitForTimeout(15 + (i % 5) * 8);
  }
  await page.mouse.up();
  await page.waitForTimeout(2500);

  return { ok: true, startX: Math.round(startX), endX: Math.round(endX) };
}

/**
 * POST /api/screenshot
 * Take a screenshot and return as base64 (or save to file path).
 */
async function handleScreenshot(body) {
  ensureAgent();
  const { filepath } = body || {};

  if (filepath) {
    await page.screenshot({ path: filepath, fullPage: false });
    return { ok: true, filepath };
  } else {
    const buf = await page.screenshot({ fullPage: false });
    return { ok: true, base64: buf.toString('base64') };
  }
}

/**
 * POST /api/destroy
 * Close everything and clean up.
 */
async function handleDestroy() {
  if (agent) { try { await agent.destroy(); } catch (_) {} agent = null; }
  if (page) { try { await page.close(); } catch (_) {} page = null; }
  if (context) { try { await context.close(); } catch (_) {} context = null; }
  if (browser) { try { await browser.close(); } catch (_) {} browser = null; }
  return { ok: true };
}

/**
 * GET /api/health
 */
async function handleHealth() {
  let currentUrl = null;
  try { currentUrl = page?.url?.() || null; } catch (_) {}
  return {
    ok: true,
    hasAgent: agent !== null,
    hasBrowser: browser !== null,
    url: currentUrl,
  };
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function ensureAgent() {
  if (!agent || !page) {
    throw new Error('Not initialized. Call /api/start first.');
  }
}

// Route map
const routes = {
  'POST /api/start': handleStart,
  'POST /api/navigate': handleNavigate,
  'POST /api/action': handleAction,
  'POST /api/act': handleAct,
  'POST /api/query': handleQuery,
  'POST /api/go-back': handleGoBack,
  'POST /api/page-info': handlePageInfo,
  'POST /api/slider-drag': handleSliderDrag,
  'POST /api/screenshot': handleScreenshot,
  'POST /api/destroy': handleDestroy,
  'GET /api/health': handleHealth,
};

// ── HTTP Server ───────────────────────────────────────────────────────────────

const PORT = parseInt(process.env.BRIDGE_PORT || '9325', 10);

const server = http.createServer(async (req, res) => {
  const routeKey = `${req.method} ${req.url}`;
  if (req.method === 'OPTIONS') { sendJSON(res, 204, null); return; }

  const handler = routes[routeKey];
  if (!handler) { sendJSON(res, 404, { error: `Not found: ${routeKey}` }); return; }

  try {
    const rawBody = req.method === 'GET' ? '{}' : await readBody(req);
    const body = JSON.parse(rawBody || '{}');
    const result = await handler(body);
    sendJSON(res, 200, result);
  } catch (e) {
    const msg = e?.message || String(e);
    console.error(`[bridge] Error on ${routeKey}: ${msg}`);
    sendJSON(res, 500, { error: msg });
  }
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`Midscene bridge listening on http://127.0.0.1:${PORT}`);
});

process.on('SIGTERM', async () => {
  console.log('[bridge] Shutting down...');
  if (agent) { try { await agent.destroy(); } catch (_) {} }
  if (browser) { try { await browser.close(); } catch (_) {} }
  server.close();
  process.exit(0);
});
