import io
import math
import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch
import numpy as np

from app.scraper.solvers.universal_captcha_solver import (
    UniversalCaptchaSolver,
    universal_captcha_solver,
    ChallengeType,
    ChallengeInspectionResult,
    SolveResult,
)
from app.scraper.solvers.captcha_manager import captcha_manager


# =============================================================================
# 1. Challenge Detection & Classification Tests
# =============================================================================

def test_challenge_detection_amazon_waf():
    solver = UniversalCaptchaSolver()
    html = """
    <html>
        <body>
            <h4>Enter the characters you see below</h4>
            <p>Sorry, we just need to make sure you're not a robot.</p>
            <form action="/errors/validateCaptcha">
                <img src="https://images-na.ssl-images-amazon.com/images/G/01/captcha/12345/abcdef.jpg" />
                <input name="amzn" value="token_amzn_123" />
                <input name="amzn-r" value="token_amzn_r_456" />
                <input name="field-keywords" />
            </form>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.AMAZON_CAPTCHA
    assert res.confidence >= 0.95
    assert res.is_blocking is True
    assert "validateCaptcha" in res.form_action
    assert res.img_url is not None and "abcdef.jpg" in res.img_url


def test_challenge_detection_cloudflare_turnstile():
    solver = UniversalCaptchaSolver()
    html = """
    <html>
        <head><title>Verify you are human</title></head>
        <body>
            <div class="cf-turnstile" data-sitekey="0x4AAAAAAAB123456789"></div>
            <script src="https://challenges.cloudflare.com/turnstile/v0/api.js"></script>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.CLOUDFLARE_TURNSTILE
    assert res.sitekey == "0x4AAAAAAAB123456789"
    assert res.is_blocking is True


def test_challenge_detection_cloudflare_iuam():
    solver = UniversalCaptchaSolver()
    html = """
    <html>
        <head><title>Just a moment...</title></head>
        <body>
            <div class="cf-browser-verification">Checking your browser before accessing site.</div>
            <p>DDoS protection by Cloudflare</p>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.CLOUDFLARE_IUAM
    assert res.is_blocking is True


def test_challenge_detection_datadome():
    solver = UniversalCaptchaSolver()
    html = """
    <html>
        <head><title>DataDome</title></head>
        <body>
            <iframe src="https://geo.captcha-delivery.com/captcha/?cid=AHrlqAAAAAMA123"></iframe>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.DATADOME
    assert res.is_blocking is True


def test_challenge_detection_perimeterx():
    solver = UniversalCaptchaSolver()
    html = """
    <html>
        <head><title>Access to this page has been denied</title></head>
        <body>
            <script>window._pxAppId = "PX12345";</script>
            <div id="px-captcha">Please verify you are human</div>
            <p>Access Denied by PerimeterX</p>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.PERIMETERX
    assert res.is_blocking is True


def test_challenge_detection_awswaf():
    solver = UniversalCaptchaSolver()
    html = """
    <html>
        <head>
            <script src="https://12345.token.awswaf.com/challenge.js"></script>
        </head>
        <body>
            <div id="aws-waf-token">Amazon WAF Challenge</div>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.AWSWAF
    assert res.is_blocking is True


def test_challenge_detection_geetest_slider():
    solver = UniversalCaptchaSolver()
    html = """
    <html>
        <body>
            <div class="geetest_slider">Slide to complete the puzzle</div>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.GEETEST_SLIDER
    assert res.is_blocking is True


def test_challenge_detection_geetest_rotate():
    solver = UniversalCaptchaSolver()
    html = """
    <html>
        <body>
            <div class="geetest_rotate">Rotate to correct orientation</div>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.GEETEST_ROTATE
    assert res.is_blocking is True


def test_challenge_detection_generic_slider():
    solver = UniversalCaptchaSolver()
    html = """
    <html>
        <body>
            <div class="slider-handle">Drag to verify</div>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.SLIDER_PUZZLE
    assert res.is_blocking is True


def test_challenge_detection_hcaptcha():
    solver = UniversalCaptchaSolver()
    html = """
    <html>
        <body>
            <div class="h-captcha" data-sitekey="hcap-key-998877"></div>
            <script src="https://hcaptcha.com/1/api.js"></script>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.HCAPTCHA
    assert res.sitekey == "hcap-key-998877"
    assert res.is_blocking is True


def test_challenge_detection_recaptcha():
    solver = UniversalCaptchaSolver()
    html = """
    <html>
        <body>
            <div class="g-recaptcha" data-sitekey="6Ld-recaptcha-key-123"></div>
            <script src="https://www.google.com/recaptcha/api.js"></script>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.RECAPTCHA
    assert res.sitekey == "6Ld-recaptcha-key-123"
    assert res.is_blocking is True


def test_challenge_detection_clean_page():
    solver = UniversalCaptchaSolver()
    html = """
    <!DOCTYPE html>
    <html>
        <head><title>Apple iPhone 15 Pro Max 256GB</title></head>
        <body>
            <h1>Apple iPhone 15 Pro Max 256GB Natural Titanium</h1>
            <span class="price">$1,199.00</span>
            <button id="add-to-cart">Add to Cart</button>
        </body>
    </html>
    """
    res = solver.inspect_html(html)
    assert res.challenge_type == ChallengeType.NONE
    assert res.is_blocking is False
    assert res.confidence >= 0.99


def test_challenge_detection_empty_and_none_html():
    solver = UniversalCaptchaSolver()
    assert solver.inspect_html("").challenge_type == ChallengeType.NONE
    assert solver.inspect_html("   \n\t  ").challenge_type == ChallengeType.NONE
    assert solver.inspect_html(None).challenge_type == ChallengeType.NONE


# =============================================================================
# 2. Local OCR & Computer Vision Algorithms Tests
# =============================================================================

def test_amazon_captcha_bytes_error_handling():
    solver = UniversalCaptchaSolver()
    # 0 bytes
    assert solver.solve_amazon_captcha(b"") is None
    # corrupted / random header bytes
    assert solver.solve_amazon_captcha(b"\x00\x01\x02\x03\x04\x05") is None
    # non-URL string
    assert solver.solve_amazon_captcha("not-a-valid-url") is None


def test_slider_cv_piece_offset_opencv():
    """
    Creates a synthetic background and piece image with an artificial notch
    shifted by exactly 120 pixels; verifies OpenCV normalized cross-correlation matches it.
    """
    solver = UniversalCaptchaSolver()

    # Generate textured background
    np.random.seed(42)
    bg = np.random.randint(50, 220, (150, 300, 3), dtype=np.uint8)

    # Target notch placed at X=120, Y=40, size 40x40
    notch_x, notch_y = 120, 40
    piece = bg[notch_y:notch_y+40, notch_x:notch_x+40].copy()

    import cv2
    _, bg_encoded = cv2.imencode(".png", bg)
    _, piece_encoded = cv2.imencode(".png", piece)

    computed_offset = solver.solve_slider_puzzle(bg_encoded.tobytes(), piece_encoded.tobytes())
    assert abs(computed_offset - notch_x) <= 5


def test_slider_notch_offset_background_only():
    """
    Tests finding the slider notch when only the background image is provided.
    """
    solver = UniversalCaptchaSolver()

    bg = np.zeros((150, 300, 3), dtype=np.uint8)
    bg[:, :] = [240, 240, 240]
    # Place high contrast notch at X=140
    bg[30:90, 140:170] = [10, 10, 10]

    import cv2
    _, bg_encoded = cv2.imencode(".png", bg)

    offset = solver.solve_slider_puzzle(bg_encoded.tobytes())
    assert 50 <= offset <= 250


def test_humanized_bezier_drag_trajectory_physics():
    solver = UniversalCaptchaSolver()
    start_x = 50.0
    start_y = 200.0
    target_offset_x = 160.0

    trajectory = solver.generate_humanized_drag_path(
        start_x=start_x,
        start_y=start_y,
        target_offset_x=target_offset_x
    )

    # 1. Trajectory length
    assert len(trajectory) >= 20

    # 2. Starts at initial position
    first_pt = trajectory[0]
    assert first_pt[0] > start_x  # First move step
    assert abs(first_pt[1] - start_y) < 5.0  # Y remains near start

    # 3. Ends at exact target offset
    final_pt = trajectory[-1]
    assert abs(final_pt[0] - (start_x + target_offset_x)) < 1.0

    # 4. Human step timings
    delays = [pt[2] for pt in trajectory]
    assert all(0.005 <= d <= 0.25 for d in delays)
    total_time = sum(delays)
    assert 0.4 <= total_time <= 2.5  # Realistic slide duration

    # 5. Intentional overshoot was reached during flight
    max_x = max(pt[0] for pt in trajectory)
    assert max_x > (start_x + target_offset_x)


def test_rotate_captcha_angle_solver():
    solver = UniversalCaptchaSolver()
    # Empty or small bytes
    assert solver.solve_rotate_angle(b"") == 0.0
    assert solver.solve_rotate_angle(b"short") == 0.0

    # Valid image bytes with horizontal line
    img = np.zeros((100, 100), dtype=np.uint8)
    img[48:52, 10:90] = 255
    import cv2
    _, encoded = cv2.imencode(".png", img)

    angle = solver.solve_rotate_angle(encoded.tobytes())
    assert 0.0 <= angle <= 360.0


# =============================================================================
# 3. Third-Party Service Failover Tests
# =============================================================================

@pytest.mark.asyncio
async def test_external_service_cascading_failover():
    """
    Verifies that if the first provider raises an error, the pipeline
    automatically falls through to the next configured provider.
    """
    mock_nopecha = MagicMock()
    mock_nopecha.is_configured = True
    mock_nopecha.solve_turnstile = AsyncMock(side_effect=Exception("NopeCHA 401 Invalid Key"))

    mock_capsolver = MagicMock()
    mock_capsolver.is_configured = True
    mock_capsolver.solve_turnstile = AsyncMock(side_effect=Exception("CapSolver 429 Rate Limit"))

    mock_twocaptcha = MagicMock()
    mock_twocaptcha.is_configured = True
    mock_twocaptcha.solve_turnstile = AsyncMock(return_value="0.turnstile_token_from_2captcha_success_xyz")

    solver = UniversalCaptchaSolver(
        nopecha=mock_nopecha,
        capsolver_inst=mock_capsolver,
        twocaptcha=mock_twocaptcha
    )

    token = await solver.solve_external_token(
        challenge_type=ChallengeType.CLOUDFLARE_TURNSTILE,
        page_url="https://example.com",
        sitekey="0x4AAAAAAAB123456789"
    )

    assert token == "0.turnstile_token_from_2captcha_success_xyz"
    assert mock_nopecha.solve_turnstile.called
    assert mock_capsolver.solve_turnstile.called
    assert mock_twocaptcha.solve_turnstile.called


@pytest.mark.asyncio
async def test_external_service_all_failing_graceful_recovery():
    """
    Verifies that if all external services fail, it returns None safely without unhandled crashes.
    """
    mock_nopecha = MagicMock()
    mock_nopecha.is_configured = True
    mock_nopecha.solve_turnstile = AsyncMock(side_effect=Exception("Timeout"))

    mock_capsolver = MagicMock()
    mock_capsolver.is_configured = True
    mock_capsolver.solve_turnstile = AsyncMock(side_effect=Exception("Insufficient balance"))

    solver = UniversalCaptchaSolver(
        nopecha=mock_nopecha,
        capsolver_inst=mock_capsolver
    )

    token = await solver.solve_external_token(
        challenge_type=ChallengeType.CLOUDFLARE_TURNSTILE,
        page_url="https://example.com",
        sitekey="0x4AAAAAAAB123456789"
    )

    assert token is None


# =============================================================================
# 4. Interactive Page Solving Integration Tests
# =============================================================================

@pytest.mark.asyncio
async def test_playwright_page_solve_clean_page():
    mock_page = AsyncMock()
    mock_page.content.return_value = "<html><body><h1>Store Product</h1><span class='price'>$20</span></body></html>"
    mock_page.url = "https://example.com/p/1"
    mock_page.frames = []
    mock_page.query_selector = AsyncMock(return_value=None)

    solver = UniversalCaptchaSolver()
    result = await solver.solve_page(mock_page)

    assert result.success is True
    assert result.challenge_type == "none"
    assert result.method_used == "none"
    assert result.error is None


@pytest.mark.asyncio
async def test_playwright_page_solve_amazon_success():
    mock_page = AsyncMock()
    mock_page.content.return_value = "<html><form action='/errors/validateCaptcha'><img src='https://images-na.ssl-images-amazon.com/captcha.jpg'/></form></html>"
    mock_page.url = "https://www.amazon.com/errors/validateCaptcha"
    mock_page.frames = []
    mock_page.query_selector = AsyncMock(return_value=None)

    solver = UniversalCaptchaSolver()
    with patch.object(solver.amazon, "solve_playwright_page", AsyncMock(return_value=True)):
        result = await solver.solve_page(mock_page)

        assert result.success is True
        assert result.challenge_type == ChallengeType.AMAZON_CAPTCHA.value
        assert result.method_used == "local_amazoncaptcha"
        assert result.duration_seconds >= 0.0


@pytest.mark.asyncio
async def test_playwright_page_solve_perimeterx_success():
    mock_page = AsyncMock()
    mock_page.content.return_value = "<html><head><title>Access Denied</title></head><body><div id='px-captcha'>Hold</div></body></html>"
    mock_page.url = "https://www.target.com"
    mock_page.frames = []
    mock_page.query_selector = AsyncMock(return_value=None)

    solver = UniversalCaptchaSolver()
    with patch.object(solver.perimeterx, "solve_playwright_page", AsyncMock(return_value=True)):
        result = await solver.solve_page(mock_page)

        assert result.success is True
        assert result.challenge_type == ChallengeType.PERIMETERX.value
        assert result.method_used == "perimeterx_press_hold"


@pytest.mark.asyncio
async def test_playwright_page_solve_recaptcha_audio_success():
    mock_page = AsyncMock()
    mock_page.content.return_value = "<html><body><div class='g-recaptcha' data-sitekey='abc'></div><script src='https://google.com/recaptcha/api.js'></script></body></html>"
    mock_page.url = "https://store.example.com"
    mock_page.frames = []
    mock_page.query_selector = AsyncMock(return_value=None)

    solver = UniversalCaptchaSolver()
    with patch.object(solver.audio, "solve_playwright_recaptcha", AsyncMock(return_value=True)):
        result = await solver.solve_page(mock_page)

        assert result.success is True
        assert result.challenge_type == ChallengeType.RECAPTCHA.value
        assert result.method_used == "audio_speech_recaptcha"


# =============================================================================
# 5. Telemetry & Manager Integration Tests
# =============================================================================

def test_telemetry_and_stats_tracking():
    solver = UniversalCaptchaSolver()
    solver.stats["inspections"] = 10
    solver.stats["solves_attempted"] = 4
    solver.stats["solves_succeeded"] = 3
    solver.stats["solves_failed"] = 1

    t = solver.get_telemetry()
    assert t["inspections"] == 10
    assert t["solves_attempted"] == 4
    assert t["success_rate_pct"] == 75.0


def test_universal_captcha_solver_singleton_and_exports():
    assert universal_captcha_solver is not None
    assert isinstance(universal_captcha_solver, UniversalCaptchaSolver)
    assert hasattr(universal_captcha_solver, "inspect_html")
    assert hasattr(universal_captcha_solver, "solve_page")
    assert hasattr(universal_captcha_solver, "solve_amazon_captcha")
    assert hasattr(universal_captcha_solver, "solve_slider_puzzle")


def test_captcha_manager_integration():
    """Verify CaptchaManager directly integrates UniversalCaptchaSolver."""
    assert hasattr(captcha_manager, "universal")
    assert isinstance(captcha_manager.universal, UniversalCaptchaSolver)


# =============================================================================
# 6. Local / Zero-API Solver Subsystem Tests
# =============================================================================

from app.scraper.solvers.local_ocr_solver import local_ocr_solver
from app.scraper.solvers.universal_interactive_solver import universal_interactive_solver
from app.scraper.solvers.audio_solver import audio_captcha_solver


def test_local_math_captcha_evaluator():
    """Verify local arithmetic CAPTCHA evaluator computes mathematical solutions."""
    assert local_ocr_solver.solve_math_text("12 + 5 = ?") == 17
    assert local_ocr_solver.solve_math_text("20 - 8 =") == 12
    assert local_ocr_solver.solve_math_text("6 * 7") == 42
    assert local_ocr_solver.solve_math_text("15 / 3 = ?") == 5
    assert local_ocr_solver.solve_math_text("What is 8 plus 9?") == 17
    assert local_ocr_solver.solve_math_text("What is 14 minus 6?") == 8
    assert local_ocr_solver.solve_math_text("invalid string") is None


def test_local_ocr_image_preprocessing():
    """Verify local OpenCV morphology and noise reduction cleans images."""
    # Create noisy synthetic image
    img = np.ones((60, 200, 3), dtype=np.uint8) * 255
    # Add text-like shapes
    img[20:40, 30:50] = 0
    # Add salt-and-pepper noise lines
    img[25:27, :] = 120

    import cv2
    _, encoded = cv2.imencode(".png", img)
    cleaned = local_ocr_solver.preprocess_image_bytes(encoded.tobytes())
    assert cleaned is not None and len(cleaned) > 32


def test_universal_interactive_solver_mouse_path():
    """Verify Cubic Bezier human mouse trajectory generation."""
    path = universal_interactive_solver.generate_human_mouse_path(
        start_x=100.0,
        start_y=200.0,
        target_x=450.0,
        target_y=550.0
    )
    assert len(path) >= 15
    # Step coordinates are continuous
    for x, y, delay in path:
        assert 0.005 <= delay <= 0.03
        assert 50.0 <= x <= 500.0
        assert 150.0 <= y <= 600.0


@pytest.mark.asyncio
async def test_universal_interactive_solver_page_interaction():
    """Verify universal interactive solver clicks verification checkbox and confirms state."""
    mock_page = AsyncMock()
    mock_page.url = "https://example.com/login"

    mock_el = AsyncMock()
    mock_el.bounding_box.return_value = {"x": 200, "y": 300, "width": 30, "height": 30}
    mock_el.is_visible.return_value = True

    # query_selector finds element on checkbox selector
    mock_page.query_selector = AsyncMock(side_effect=lambda sel: mock_el if sel == ".recaptcha-checkbox" else None)
    mock_page.frames = []
    mock_page.content.return_value = "<html><body>Verification passed</body></html>"
    mock_page.mouse = AsyncMock()

    res = await universal_interactive_solver.solve_interactive_challenge(mock_page, timeout_seconds=5.0)
    assert res.target_selector == ".recaptcha-checkbox"
    assert res.method in ("humanized_organic_click", "frame_humanized_click")


# =============================================================================
# 7. Advanced Local Solvers & Engine Wiring Tests
# =============================================================================

@pytest.mark.asyncio
async def test_local_ocr_playwright_image_captcha_flow():
    """Verify LocalOCRSolver finds image, transcribes via neural OCR, types into input, and submits."""
    from app.scraper.solvers.local_ocr_solver import local_ocr_solver
    import cv2

    mock_page = AsyncMock()
    mock_page.url = "https://example.com/login"

    # Synthetic image bytes
    synth_img = np.ones((40, 120, 3), dtype=np.uint8) * 255
    _, enc = cv2.imencode(".png", synth_img)
    fake_png = enc.tobytes()

    mock_img = AsyncMock()
    mock_img.is_visible.return_value = True
    mock_img.screenshot.return_value = fake_png

    mock_input = AsyncMock()
    mock_input.is_visible.return_value = True

    mock_btn = AsyncMock()
    mock_btn.is_visible.return_value = True

    def query_selector_mock(sel):
        if "img[src*='captcha']" in sel:
            return mock_img
        if "input[name*='captcha']" in sel:
            return mock_input
        if "button[type='submit']" in sel:
            return mock_btn
        return None

    mock_page.query_selector = AsyncMock(side_effect=query_selector_mock)
    mock_page.wait_for_timeout = AsyncMock()

    with patch.object(local_ocr_solver, "solve_image", return_value="AB12CD"):
        solved = await local_ocr_solver.solve_playwright_image_captcha(mock_page)
        assert solved is True
        mock_img.screenshot.assert_awaited_once()
        mock_input.click.assert_awaited_once()
        assert mock_input.type.await_count == 6  # 6 characters typed
        mock_btn.click.assert_awaited_once()


@pytest.mark.asyncio
async def test_audio_solver_recaptcha_anchor_and_bframe():
    """Verify AudioCaptchaSolver checks anchor checkbox first and uses audio fallback when escalated."""

    mock_page = AsyncMock()
    mock_page.url = "https://example.com/contact"

    # Anchor frame with unchecked checkbox
    mock_anchor_frame = MagicMock()
    mock_anchor_frame.url = "https://www.google.com/recaptcha/api2/anchor"
    mock_checkbox = AsyncMock()
    mock_checkbox.get_attribute = AsyncMock(side_effect=["false", "false", "true"])  # unchecked, then still unchecked -> opens bframe, then checked once the answer was accepted
    mock_anchor_frame.query_selector = AsyncMock(return_value=mock_checkbox)

    # bframe
    mock_bframe = MagicMock()
    mock_bframe.url = "https://www.google.com/recaptcha/api2/bframe"
    mock_audio_btn = AsyncMock()
    mock_audio_src = AsyncMock()
    mock_audio_src.get_attribute = AsyncMock(return_value="https://www.google.com/recaptcha/api2/payload/audio.mp3")
    mock_input = AsyncMock()
    mock_verify_btn = AsyncMock()

    def bframe_query_selector(sel):
        if "recaptcha-audio-button" in sel:
            return mock_audio_btn
        if "audio-source" in sel:
            return mock_audio_src
        if "audio-response" in sel:
            return mock_input
        if "recaptcha-verify-button" in sel:
            return mock_verify_btn
        return None

    mock_bframe.query_selector = AsyncMock(side_effect=bframe_query_selector)
    mock_page.frames = [mock_anchor_frame, mock_bframe]
    mock_page.wait_for_timeout = AsyncMock()

    # Mock audio HTTP get and transcription
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.content = b"fake_mp3_data"

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=fake_resp)
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    mock_stt = MagicMock(return_value="12345")
    with patch("httpx.AsyncClient", return_value=mock_client), \
         patch.object(audio_captcha_solver, "transcribe_audio_bytes", new=mock_stt):
        solved = await audio_captcha_solver.solve_playwright_recaptcha(mock_page)
        assert solved is True
        mock_checkbox.click.assert_awaited_once()
        mock_audio_btn.click.assert_awaited_once()
        mock_input.fill.assert_awaited_once_with("12345")
        mock_verify_btn.click.assert_awaited_once()


@pytest.mark.asyncio
async def test_audio_solver_hcaptcha_playwright():
    """Verify AudioCaptchaSolver handles hCaptcha checkbox and audio challenge."""

    mock_page = AsyncMock()
    mock_page.url = "https://example.com/signup"

    mock_hframe = MagicMock()
    mock_hframe.url = "https://newassets.hcaptcha.com/captcha/v1/checkpoint"
    mock_cb = AsyncMock()
    mock_cb.get_attribute = AsyncMock(side_effect=["false", "false", "true"])      # the last read happens after the answer was submitted: checked
    mock_audio_btn = AsyncMock()
    mock_audio_el = AsyncMock()
    mock_audio_el.get_attribute = AsyncMock(return_value="https://hcaptcha.com/audio/sample.wav")
    mock_input = AsyncMock()
    mock_submit_btn = AsyncMock()

    def hframe_query_selector(sel):
        if "accessibility-btn" in sel:
            return mock_audio_btn
        if "audio," in sel or "source" in sel:
            return mock_audio_el
        if "checkbox" in sel:
            return mock_cb
        if "input" in sel:
            return mock_input
        if "button-submit" in sel:
            return mock_submit_btn
        return None

    mock_hframe.query_selector = AsyncMock(side_effect=hframe_query_selector)
    mock_page.frames = [mock_hframe]
    mock_page.wait_for_timeout = AsyncMock()

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.content = b"fake_wav_data"

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=fake_resp)
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    mock_stt = MagicMock(return_value="coffee cup")
    with patch("httpx.AsyncClient", return_value=mock_client), \
         patch.object(audio_captcha_solver, "transcribe_audio_bytes", new=mock_stt):
        solved = await audio_captcha_solver.solve_playwright_hcaptcha_audio(mock_page)
        assert solved is True
        mock_cb.click.assert_awaited_once()
        mock_audio_btn.click.assert_awaited_once()
        mock_input.fill.assert_awaited_once_with("coffee cup")
        mock_submit_btn.click.assert_awaited_once()


@pytest.mark.asyncio
async def test_universal_captcha_solver_routes_generic_image():
    """Verify UniversalCaptchaSolver routes GENERIC_IMAGE challenge to local_ocr_solver."""
    solver = UniversalCaptchaSolver()
    mock_page = AsyncMock()
    mock_page.url = "https://example.com/forum"

    inspection = ChallengeInspectionResult(
        challenge_type=ChallengeType.GENERIC_IMAGE,
        confidence=0.92
    )

    with patch.object(solver, "inspect_page", return_value=inspection), \
         patch.object(solver.ocr, "solve_playwright_image_captcha", AsyncMock(return_value=True)):
        res = await solver.solve_page(mock_page)
        assert res.success is True
        assert res.challenge_type == "generic_image"
        assert res.method_used == "local_image_ocr"


@pytest.mark.asyncio
async def test_universal_captcha_solver_routes_hcaptcha():
    """Verify UniversalCaptchaSolver routes HCAPTCHA challenge to audio_solver."""
    solver = UniversalCaptchaSolver()
    mock_page = AsyncMock()
    mock_page.url = "https://example.com/verify"

    inspection = ChallengeInspectionResult(
        challenge_type=ChallengeType.HCAPTCHA,
        confidence=0.95
    )

    with patch.object(solver, "inspect_page", return_value=inspection), \
         patch.object(solver.audio, "solve_playwright_hcaptcha_audio", AsyncMock(return_value=True)):
        res = await solver.solve_page(mock_page)
        assert res.success is True
        assert res.challenge_type == "hcaptcha"
        assert res.method_used == "audio_speech_hcaptcha"


@pytest.mark.asyncio
async def test_captcha_manager_delegation_to_universal():
    """Verify CaptchaManager.solve_page delegates to UniversalCaptchaSolver."""
    from app.scraper.solvers.captcha_manager import CaptchaManager
    cm = CaptchaManager()
    mock_page = AsyncMock()
    mock_page.url = "https://example.com/test"

    mock_result = SolveResult(
        success=True,
        challenge_type="slider_puzzle",
        method_used="cv_bezier_slider",
        duration_seconds=1.2
    )

    with patch.object(cm.universal, "solve_page", AsyncMock(return_value=mock_result)) as mock_solve:
        solved = await cm.solve_page(mock_page)
        assert solved is True
        mock_solve.assert_awaited_once_with(mock_page, timeout_seconds=30.0, prefer_solver=None)


def test_config_enable_captcha_solving_default_true():
    """Verify ENABLE_CAPTCHA_SOLVING is enabled (True) by default in app settings."""
    from app.core.config import Settings
    cfg = Settings()
    assert cfg.ENABLE_CAPTCHA_SOLVING is True

