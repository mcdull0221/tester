"""Orchestrator - coordinates Explorer, Designer, Memory, and SiteMapper."""
from __future__ import annotations
import json
import base64
from loguru import logger


class ExplorerOrchestrator:
    """Coordinate the two-phase exploration workflow."""

    def __init__(self, headless: bool = True, max_pages: int = 50, max_depth: int = 3):
        self._headless = headless
        self._max_pages = max_pages
        self._max_depth = max_depth
        self._pw = None
        self._browser = None
        self._context = None
        self._page = None
        self._vision_explorer = None
        self._executor = None
        self._designer = None
        self._knowledge_store = None
        self._mapper = None

    def start(self):
        from playwright.sync_api import sync_playwright
        from src.explorers.vision_explorer import VisionExplorer
        from src.explorers.vision_action_executor import VisionActionExecutor
        from src.explorers.test_designer import TestDesigner
        from src.storage.knowledge_graph_store import KnowledgeGraphStore
        from src.explorers.site_mapper import SiteMapper

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self._headless)
        self._context = self._browser.new_context(viewport={"width": 1920, "height": 1080})
        self._page = self._context.new_page()
        self._vision_explorer = VisionExplorer(headless=self._headless)
        self._executor = VisionActionExecutor(page=self._page)
        self._designer = TestDesigner()
        self._knowledge_store = KnowledgeGraphStore()
        self._mapper = SiteMapper(self._vision_explorer, self._executor, self._knowledge_store)

    def stop(self):
        try:
            if self._browser:
                self._browser.close()
            if self._pw:
                self._pw.stop()
        except:
            pass

    def run_breadth_phase(self, start_url: str, max_pages: int = 50) -> dict:
        self._mapper.enqueue_url(start_url)
        pages_discovered = 0

        while pages_discovered < max_pages:
            url = self._mapper.get_next_url()
            if url is None:
                break
            logger.info(f"[Orchestrator] Discovering page {pages_discovered + 1}: {url}")
            try:
                self._page.goto(url, wait_until="load", timeout=30000)
                self._page.wait_for_timeout(3000)
                self._mapper.mark_visited(url)
                pages_discovered += 1

                screenshot = self._page.screenshot()
                screenshot_b64 = base64.b64encode(screenshot).decode("utf-8")
                prompt = self._vision_explorer.build_analysis_prompt(url, [])
                analysis = self._vision_explorer.call_vl(screenshot_b64, prompt)

                if analysis:
                    self._knowledge_store.add_page_node(
                        url=url,
                        title=analysis.get("page_title", ""),
                        page_type=analysis.get("page_type", "unknown"),
                        element_count=len(analysis.get("visible_elements", [])),
                        depth_score=self._vision_explorer.calculate_depth_score(
                            len(analysis.get("visible_elements", [])),
                            any(e.get("type") == "input" for e in analysis.get("visible_elements", [])),
                        ),
                    )
            except Exception as e:
                logger.error(f"[Orchestrator] Failed to discover {url}: {e}")

        return {"phase": "breadth", "pages_discovered": pages_discovered, "test_cases_designed": 0}

    def run_depth_phase(self, page_url: str, max_actions: int = 10) -> dict:
        actions_performed = 0
        cases_designed = 0

        try:
            self._page.goto(page_url, wait_until="load", timeout=30000)
            self._page.wait_for_timeout(3000)

            for _ in range(max_actions):
                screenshot = self._page.screenshot()
                screenshot_b64 = base64.b64encode(screenshot).decode("utf-8")
                prompt = self._vision_explorer.build_analysis_prompt(page_url, [])
                analysis = self._vision_explorer.call_vl(screenshot_b64, prompt)

                if not analysis:
                    break

                cases = self._designer.design_cases_from_snapshot(analysis)
                cases_designed += len(cases)

                for case in cases:
                    self._knowledge_store.add_test_case(
                        name=case.get("name", ""),
                        priority=case.get("priority", "P1"),
                        source="exploration",
                        steps_json=json.dumps(case.get("steps", []), ensure_ascii=False),
                        exploration_path=json.dumps([], ensure_ascii=False),
                        page_url=page_url,
                    )

                suggested = analysis.get("suggested_actions", [])
                if not suggested:
                    break

                action = suggested[0]
                result = self._executor.execute_action(action)
                actions_performed += 1
                self._designer.record_exploration_result(
                    page_url, action.get("action", ""), action.get("target", ""), result.get("success", False)
                )

                if action.get("action") == "stop":
                    break

        except Exception as e:
            logger.error(f"[Orchestrator] Depth exploration failed: {e}")

        return {"phase": "depth", "page_url": page_url, "actions_performed": actions_performed, "test_cases_designed": cases_designed}
