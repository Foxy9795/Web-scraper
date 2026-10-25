"""
solvers/captcha_manager.py — Master CAPTCHA & Challenge Orchestrator.
Intelligently inspects active pages (Playwright, Patchright, Camoufox, DrissionPage)
or HTML responses, identifies the challenge type, and dispatches the optimal solver:
  - NopeCHA (Turnstile, reCAPTCHA, hCaptcha, AWS WAF, GeeTest)
  - CapSolver (Turnstile, reCAPTCHA Enterprise, hCaptcha, DataDome, GeeTest)
  - 2Captcha (Turnstile, reCAPTCHA, hCaptcha, Amazon)
  - Anti-Captcha (Turnstile, reCAPTCHA, hCaptcha)
  - AmazonCaptcha (100% precision local OCR for Amazon WAF)
  - PuzzleCaptchaSolver (Humanized Bezier drag for slider challenges)
  - AudioCaptchaSolver (Free Google Speech Recognition for reCAPTCHA)
  - FlareSolverr / Sidecar (Local HTTP challenge resolution)
"""

import os
import re
import asyncio
import logging
from typing import Optional, Dict, Any, List, Union

from .nopecha_solver import nopecha_solver, NopeCHASolver
from .capsolver_service import capsolver, CapSolver
from .twocaptcha_service import twocaptcha_solver, TwoCaptchaSolver
from .anticaptcha_service import anticaptcha_solver, AntiCaptchaSolver
from .amazon_captcha_solver import amazon_captcha_solver, AmazonCaptchaSolver
from .puzzle_solver import puzzle_solver, humanized_drag_and_drop
from .audio_solver import audio_captcha_solver, AudioCaptchaSolver
from .perimeterx_solver import perimeterx_solver, PerimeterXSolver
from .rotate_captcha_solver import rotate_captcha_solver, RotateCaptchaSolver
from .datadome_solver import datadome_solver, DataDomeSolver
from .sidecar_solver import sidecar_bridge, SidecarCaptchaBridge
from .turnstile_solver import turnstile_solver, TurnstileSolver
from .universal_captcha_solver import universal_captcha_solver, UniversalCaptchaSolver

logger = logging.getLogger("scraper.solvers.manager")


class CaptchaManager:
    """
    Unified manager that auto-detects and coordinates all CAPTCHA solving engines.
    """

    def __init__(
        self,
        nopecha: Optional[NopeCHASolver] = None,
        capsolver_inst: Optional[CapSolver] = None,
        twocaptcha: Optional[TwoCaptchaSolver] = None,
        anticaptcha: Optional[AntiCaptchaSolver] = None,
    ):
        self.nopecha = nopecha or nopecha_solver
        self.capsolver = capsolver_inst or capsolver
        self.twocaptcha = twocaptcha or twocaptcha_solver
        self.anticaptcha = anticaptcha or anticaptcha_solver
        self.amazon = amazon_captcha_solver
        self.puzzle = puzzle_solver
        self.audio = audio_captcha_solver
        self.perimeterx = perimeterx_solver
        self.rotate = rotate_captcha_solver
        self.datadome = datadome_solver
        self.sidecar = sidecar_bridge
        self.turnstile = turnstile_solver
        self.universal = universal_captcha_solver

    def detect_challenge_in_html(self, html: str) -> Optional[str]:
        """Classify challenge type from HTML text using UniversalCaptchaSolver."""
        if not html:
            return None
        from .universal_captcha_solver import ChallengeType
        res = self.universal.inspect_html(html)
        if res.challenge_type != ChallengeType.NONE:
            return res.challenge_type.value
        return None

    async def detect_challenge_in_page(self, page) -> Optional[str]:
        """Inspects active Playwright / Patchright DOM for challenge signatures."""
        try:
            from .universal_captcha_solver import ChallengeType
            res = await self.universal.inspect_page(page)
            if res.challenge_type != ChallengeType.NONE:
                return res.challenge_type.value
            return None
        except Exception as e:
            logger.debug(f"[CaptchaManager] detect_challenge error: {e}")
            return None

    async def solve_page(
        self,
        page,
        prefer_solver: Optional[str] = None,
        timeout_seconds: float = 30.0
    ) -> bool:
        """
        Auto-detects challenge on an active browser page and dispatches the optimal solver:
        Prioritizes 100% local, zero-API universal solvers first (OCR, CV slider, audio STT,
        humanized Bezier interactions), falling back to configured third-party solver APIs if needed.
        """
        result = await self.universal.solve_page(
            page,
            timeout_seconds=timeout_seconds,
            prefer_solver=prefer_solver
        )
        if result.success:
            return True

        # Fallback to configured third-party solver services if any exist
        pref = (prefer_solver or os.getenv("CAPTCHA_SOLVER_PREFER", "")).lower().strip()
        providers = [
            ("nopecha", self.nopecha),
            ("capsolver", self.capsolver),
            ("twocaptcha", self.twocaptcha),
            ("anticaptcha", self.anticaptcha),
        ]
        if pref:
            providers.sort(key=lambda p: 0 if p[0] == pref else 1)

        for name, solver in providers:
            if getattr(solver, "is_configured", False):
                try:
                    logger.info(f"[CaptchaManager] Local solver unverified, trying configured {name}...")
                    if hasattr(solver, "solve_playwright_page"):
                        if await solver.solve_playwright_page(page, timeout_seconds=timeout_seconds):
                            return True
                except Exception as e:
                    logger.debug(f"[CaptchaManager] Fallback {name} error: {e}")

        logger.warning(f"[CaptchaManager] Challenge resolution finished: {result.error or 'unresolved'}")
        return False


captcha_manager = CaptchaManager()
