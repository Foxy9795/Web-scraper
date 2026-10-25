"""
engines/browser_use_engine.py — Multimodal AI Agent Browser Automation.
Powered by browser-use: controls browsers visually and autonomously using vision-language models.
"""

import os
import asyncio
import logging
from typing import Optional, Dict, Any, List
from pathlib import Path

try:
    from browser_use import Agent, Browser, Controller
    HAS_BROWSER_USE = True
except ImportError:
    HAS_BROWSER_USE = False

logger = logging.getLogger("scraper.engines.browser_use")


class BrowserUseEngine:
    """
    AI Agent engine that navigates websites, fills dynamic inputs, and extracts structured data.
    """

    def __init__(self, headless: bool = True, llm=None):
        if not HAS_BROWSER_USE:
            raise ImportError("browser-use is not installed. Run: pip install browser-use")
        self.headless = headless
        self.llm = llm

    def _get_default_llm(self):
        """Auto-detect available LLM provider from environment variables."""
        if self.llm:
            return self.llm

        if os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"):
            from browser_use import ChatGoogle
            return ChatGoogle(model="gemini-2.0-flash")
        elif os.getenv("OPENAI_API_KEY"):
            from browser_use import ChatOpenAI
            return ChatOpenAI(model="gpt-4o")
        elif os.getenv("ANTHROPIC_API_KEY"):
            from browser_use import ChatAnthropic
            return ChatAnthropic(model="claude-3-5-sonnet-20241022")
        elif os.getenv("GROQ_API_KEY"):
            from browser_use import ChatGroq
            return ChatGroq(model="llama-3.3-70b-versatile")
        else:
            # Fallback to local Ollama if available
            try:
                from browser_use import ChatOllama
                return ChatOllama(model="llama3.2")
            except Exception:
                return None

    async def execute_task(
        self,
        task: str,
        max_steps: int = 15,
    ) -> Dict[str, Any]:
        """Execute an autonomous AI browsing task (e.g. 'Search for shoes on amazon and return top 3 prices')."""
        llm = self._get_default_llm()
        if not llm:
            raise RuntimeError(
                "No LLM configured for browser-use. Set GEMINI_API_KEY, OPENAI_API_KEY, "
                "ANTHROPIC_API_KEY, or run local Ollama."
            )

        browser = Browser()
        agent = Agent(
            task=task,
            llm=llm,
            browser=browser,
            max_actions_per_step=3,
        )

        history = await agent.run(max_steps=max_steps)
        final_result = history.final_result() if hasattr(history, "final_result") else str(history)

        return {
            "engine": "browser_use",
            "task": task,
            "result": final_result,
            "steps": len(history.history) if hasattr(history, "history") else 0,
            "is_done": history.is_done() if hasattr(history, "is_done") else True,
        }

    async def fetch(
        self,
        url: str,
        wait_seconds: float = 3.0,
        screenshot_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Simple page fetch using browser-use infrastructure."""
        task = f"Navigate to {url}, wait {wait_seconds} seconds, and extract the page title and main text."
        try:
            res = await self.execute_task(task, max_steps=5)
            return {
                "engine": "browser_use",
                "title": "",
                "url": url,
                "content": res.get("result", ""),
                "status": 200,
                "screenshot": screenshot_path,
            }
        except Exception as e:
            logger.error(f"[BrowserUse] Task failed: {e}")
            raise


async def run_browser_agent(task: str, max_steps: int = 15, headless: bool = True) -> Dict[str, Any]:
    """Convenience helper to run an autonomous browser agent task."""
    engine = BrowserUseEngine(headless=headless)
    return await engine.execute_task(task, max_steps=max_steps)
