"""
solvers/audio_solver.py — Zero-Cost Audio CAPTCHA Solver.
Solves reCAPTCHA v2 and hCaptcha audio challenges using free Google Speech Recognition / Whisper.
Zero API keys required.
"""

import os
import io
import time
import random
import asyncio
import logging
import tempfile
from typing import Optional
import httpx

try:
    import speech_recognition as sr
    HAS_SR = True
except ImportError:
    HAS_SR = False

try:
    import soundfile as sf
    HAS_SOUNDFILE = True
except ImportError:
    HAS_SOUNDFILE = False

try:
    from pydub import AudioSegment
    HAS_PYDUB = True
except ImportError:
    HAS_PYDUB = False

logger = logging.getLogger("scraper.solvers.audio")


class AudioCaptchaSolver:
    """
    Solves audio-based CAPTCHA challenges (e.g. reCAPTCHA v2 audio button)
    without third-party paid solver services.
    """

    def __init__(self):
        self.recognizer = sr.Recognizer() if HAS_SR else None

    def transcribe_audio_bytes(self, audio_data: bytes, format: str = "mp3") -> Optional[str]:
        """Convert MP3/WAV audio bytes to text via SpeechRecognition."""
        if not HAS_SR:
            logger.warning("[AudioSolver] speech_recognition not installed")
            return None

        wav_io = io.BytesIO()
        try:
            if format.lower() == "mp3" and HAS_SOUNDFILE:
                try:
                    data, samplerate = sf.read(io.BytesIO(audio_data))
                    sf.write(wav_io, data, samplerate, format="WAV")
                    wav_io.seek(0)
                except Exception:
                    if HAS_PYDUB:
                        sound = AudioSegment.from_mp3(io.BytesIO(audio_data))
                        sound.export(wav_io, format="wav")
                        wav_io.seek(0)
            elif format.lower() == "mp3" and HAS_PYDUB:
                sound = AudioSegment.from_mp3(io.BytesIO(audio_data))
                sound.export(wav_io, format="wav")
                wav_io.seek(0)
            else:
                wav_io = io.BytesIO(audio_data)

            with sr.AudioFile(wav_io) as source:
                audio = self.recognizer.record(source)
                text = self.recognizer.recognize_google(audio)
                logger.info(f"[AudioSolver] Transcribed audio challenge: '{text}'")
                return text.strip()
        except Exception as e:
            logger.debug(f"[AudioSolver] Transcription error: {e}")
            return None

    async def solve_playwright_recaptcha(self, page, timeout_seconds: float = 20.0) -> bool:
        """
        Attempts to click the reCAPTCHA anchor checkbox, and if escalated to a challenge,
        clicks the audio challenge icon, extracts the audio URL, transcribes it, and verifies.
        """
        try:
            # 0. Check anchor frame first if checkbox hasn't been clicked
            anchor_frame = None
            for frame in page.frames:
                if "recaptcha" in frame.url and "anchor" in frame.url:
                    anchor_frame = frame
                    break

            if anchor_frame:
                checkbox = await anchor_frame.query_selector("#recaptcha-anchor, [role='checkbox']")
                if checkbox:
                    aria_checked = await checkbox.get_attribute("aria-checked")
                    if aria_checked == "true":
                        logger.info("[AudioSolver] reCAPTCHA already cleared (aria-checked=true)")
                        return True
                    logger.info("[AudioSolver] Clicking reCAPTCHA anchor checkbox...")
                    await checkbox.click()
                    await asyncio.sleep(1.5)
                    aria_checked = await checkbox.get_attribute("aria-checked")
                    if aria_checked == "true":
                        logger.info("[AudioSolver] reCAPTCHA cleared immediately on anchor click!")
                        return True

            if not HAS_SR:
                return False

            # 1. Look for reCAPTCHA bframe / challenge frame
            challenge_frame = None
            for _ in range(6):
                for frame in page.frames:
                    if "recaptcha" in frame.url and "bframe" in frame.url:
                        challenge_frame = frame
                        break
                if challenge_frame:
                    break
                await asyncio.sleep(0.5)

            if not challenge_frame:
                return False

            # 2. Click audio challenge button
            audio_btn = await challenge_frame.query_selector("#recaptcha-audio-button, button[id*='audio']")
            if not audio_btn:
                return False

            logger.info("[AudioSolver] Clicking reCAPTCHA audio challenge button...")
            await audio_btn.click()
            await asyncio.sleep(1.5)

            # Check if Google blocked with DOS / automated queries header
            dos_el = await challenge_frame.query_selector(".rc-doscaptcha-header, .rc-audiochallenge-error-message")
            if dos_el:
                dos_text = (await dos_el.inner_text()).strip()
                if "try again later" in dos_text.lower() or "automated queries" in dos_text.lower():
                    logger.warning(f"[AudioSolver] reCAPTCHA audio blocked by Google: '{dos_text}'")
                    return False

            # 3. Locate audio download link or audio element
            audio_src_el = await challenge_frame.query_selector("#audio-source, .rc-audiochallenge-tdownload-link")
            if not audio_src_el:
                return False

            audio_url = await audio_src_el.get_attribute("src") or await audio_src_el.get_attribute("href")
            if not audio_url:
                return False

            if audio_url.startswith("//"):
                audio_url = "https:" + audio_url
            elif audio_url.startswith("/"):
                from urllib.parse import urljoin
                audio_url = urljoin(getattr(challenge_frame, "url", "https://www.google.com") or "https://www.google.com", audio_url)

            # 4. Download audio bytes
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(audio_url)
                if resp.status_code != 200:
                    return False
                audio_bytes = resp.content

            # 5. Transcribe
            text = self.transcribe_audio_bytes(audio_bytes, format="mp3")
            if not text:
                return False

            # 6. Fill input and submit
            input_box = await challenge_frame.query_selector("#audio-response")
            if input_box:
                await input_box.fill(text)
                await asyncio.sleep(0.5)
                verify_btn = await challenge_frame.query_selector("#recaptcha-verify-button")
                if verify_btn:
                    await verify_btn.click()
                    logger.info("[AudioSolver] Submitted audio verification token. Verifying resolution...")
                    for _ in range(8):
                        await page.wait_for_timeout(500)
                        if anchor_frame:
                            cb = await anchor_frame.query_selector("#recaptcha-anchor, [role='checkbox']")
                            if cb:
                                val = await cb.get_attribute("aria-checked")
                                if val == "true":
                                    logger.info("[AudioSolver] reCAPTCHA successfully verified (aria-checked=true)!")
                                    return True
                        err_el = await challenge_frame.query_selector(".rc-audiochallenge-error-message, .rc-doscaptcha-header")
                        if err_el:
                            err_text = (await err_el.inner_text()).strip()
                            if err_text:
                                logger.warning(f"[AudioSolver] reCAPTCHA audio rejected: '{err_text}'")
                                break
                    return False

        except Exception as e:
            logger.debug(f"[AudioSolver] solve_playwright_recaptcha error: {e}")

        return False

    async def solve_playwright_hcaptcha_audio(self, page, timeout_seconds: float = 20.0) -> bool:
        """
        Attempts to solve hCaptcha challenge via checkbox click or audio accessibility fallback.
        """
        try:
            # 1. Locate hCaptcha frame
            h_frame = None
            for frame in page.frames:
                if "hcaptcha.com" in frame.url and "checkbox" in frame.url:
                    h_frame = frame
                    break
            if not h_frame:
                for frame in page.frames:
                    if "hcaptcha.com" in frame.url:
                        h_frame = frame
                        break

            if h_frame:
                cb = await h_frame.query_selector("#checkbox, [role='checkbox'], div[id*='checkbox']")
                if cb:
                    aria_checked = await cb.get_attribute("aria-checked")
                    if aria_checked == "true":
                        return True
                    await cb.click()
                    await asyncio.sleep(1.5)
                    aria_checked = await cb.get_attribute("aria-checked")
                    if aria_checked == "true":
                        logger.info("[AudioSolver] hCaptcha cleared immediately on click!")
                        return True

            # 2. Look for challenge/popup frame
            challenge_frame = None
            for _ in range(6):
                for frame in page.frames:
                    if "hcaptcha.com" in frame.url and ("challenge" in frame.url or "modal" in frame.url or "captcha" in frame.url):
                        challenge_frame = frame
                        break
                if challenge_frame:
                    break
                await asyncio.sleep(0.5)

            if not challenge_frame:
                challenge_frame = h_frame

            if not challenge_frame or not HAS_SR:
                return False

            # 3. Locate audio challenge button
            audio_btn = await challenge_frame.query_selector(
                "button.accessibility-btn, button[aria-label*='audio'], button[aria-label*='Audio'], "
                ".audio-challenge-button, [title*='audio'], button[title*='Audio']"
            )
            if not audio_btn:
                return False

            logger.info("[AudioSolver] Clicking hCaptcha audio challenge button...")
            await audio_btn.click()
            await asyncio.sleep(1.5)

            # 4. Locate audio element or link
            audio_el = await challenge_frame.query_selector("audio, source, a[href*='audio'], a[href*='sound'], a[download]")
            audio_url = None
            if audio_el:
                audio_url = await audio_el.get_attribute("src") or await audio_el.get_attribute("href")

            if not audio_url:
                return False

            if audio_url.startswith("//"):
                audio_url = "https:" + audio_url
            elif audio_url.startswith("/"):
                from urllib.parse import urljoin
                audio_url = urljoin(getattr(challenge_frame, "url", "https://hcaptcha.com") or "https://hcaptcha.com", audio_url)

            # 5. Download audio bytes
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(audio_url)
                if resp.status_code != 200:
                    return False
                audio_bytes = resp.content

            # 6. Transcribe
            text = self.transcribe_audio_bytes(audio_bytes, format="wav" if ".wav" in audio_url.lower() else "mp3")
            if not text:
                return False

            # 7. Fill text into input
            input_el = await challenge_frame.query_selector("input[type='text'], input.input-text, input[placeholder*='response'], input[placeholder*='hear']")
            if input_el:
                await input_el.fill(text)
                await asyncio.sleep(0.5)
                submit_btn = await challenge_frame.query_selector("button.button-submit, button[type='submit'], .submit-button")
                if submit_btn:
                    await submit_btn.click()
                    logger.info("[AudioSolver] Submitted hCaptcha audio response. Verifying...")
                    for _ in range(8):
                        await page.wait_for_timeout(500)
                        if h_frame:
                            cb = await h_frame.query_selector("#checkbox, [role='checkbox']")
                            if cb:
                                val = await cb.get_attribute("aria-checked")
                                if val == "true":
                                    logger.info("[AudioSolver] hCaptcha successfully verified (aria-checked=true)!")
                                    return True
                    return False
        except Exception as e:
            logger.debug(f"[AudioSolver] solve_playwright_hcaptcha_audio error: {e}")

        return False


audio_captcha_solver = AudioCaptchaSolver()
