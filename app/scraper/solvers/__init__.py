"""
solvers/__init__.py — Unified CAPTCHA & Challenge Solving Subsystem.
Includes integrations for NopeCHA, CapSolver, 2Captcha, Anti-Captcha, AmazonCaptcha,
Slider Puzzle Solvers, Free Audio Solvers, FlareSolverr Sidecars,
Local OCR Solvers, Universal Interactive Solvers, and UniversalCaptchaSolver.
"""

from .nopecha_solver import NopeCHASolver, nopecha_solver
from .capsolver_service import CapSolver, capsolver
from .twocaptcha_service import TwoCaptchaSolver, twocaptcha_solver
from .anticaptcha_service import AntiCaptchaSolver, anticaptcha_solver
from .amazon_captcha_solver import AmazonCaptchaSolver, amazon_captcha_solver
from .puzzle_solver import (
    PuzzleCaptchaSolver,
    puzzle_solver,
    humanized_drag_and_drop,
    compute_puzzle_offset,
)
from .opencv_puzzle_solver import find_puzzle_piece_offset, find_notch_offset_canny
from .audio_solver import AudioCaptchaSolver, audio_captcha_solver
from .perimeterx_solver import PerimeterXSolver, perimeterx_solver
from .rotate_captcha_solver import RotateCaptchaSolver, rotate_captcha_solver
from .datadome_solver import DataDomeSolver, datadome_solver
from .sidecar_solver import SidecarCaptchaBridge, sidecar_bridge
from .captcha_manager import CaptchaManager, captcha_manager
from .local_ocr_solver import LocalOCRSolver, local_ocr_solver
from .universal_interactive_solver import (
    UniversalInteractiveSolver,
    universal_interactive_solver,
    InteractiveSolveResult,
)
from .turnstile_solver import (
    TurnstileSolver,
    turnstile_solver,
    TurnstileResult,
    TurnstileMode,
    clearance_store,
)
from .universal_captcha_solver import (
    UniversalCaptchaSolver,
    universal_captcha_solver,
    ChallengeType,
    ChallengeInspectionResult,
    SolveResult,
)

__all__ = [
    "TurnstileSolver",
    "turnstile_solver",
    "TurnstileResult",
    "TurnstileMode",
    "clearance_store",
    "NopeCHASolver",
    "nopecha_solver",
    "CapSolver",
    "capsolver",
    "TwoCaptchaSolver",
    "twocaptcha_solver",
    "AntiCaptchaSolver",
    "anticaptcha_solver",
    "AmazonCaptchaSolver",
    "amazon_captcha_solver",
    "PuzzleCaptchaSolver",
    "puzzle_solver",
    "humanized_drag_and_drop",
    "compute_puzzle_offset",
    "find_puzzle_piece_offset",
    "find_notch_offset_canny",
    "AudioCaptchaSolver",
    "audio_captcha_solver",
    "PerimeterXSolver",
    "perimeterx_solver",
    "RotateCaptchaSolver",
    "rotate_captcha_solver",
    "DataDomeSolver",
    "datadome_solver",
    "SidecarCaptchaBridge",
    "sidecar_bridge",
    "CaptchaManager",
    "captcha_manager",
    "LocalOCRSolver",
    "local_ocr_solver",
    "UniversalInteractiveSolver",
    "universal_interactive_solver",
    "InteractiveSolveResult",
    "UniversalCaptchaSolver",
    "universal_captcha_solver",
    "ChallengeType",
    "ChallengeInspectionResult",
    "SolveResult",
]
