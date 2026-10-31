from pathlib import Path

path = Path("app/scraper/solvers/datadome_solver.py")
text = path.read_text(encoding="utf-8")

old_block = """        # 1. Check if slider element exists inside the frame
        try:
            slider_btn = await frame.query_selector(".slider, div[class*='slider-button'], div[role='slider']")
            bg_img = await frame.query_selector("img[class*='bg'], img.background, canvas")
            piece_img = await frame.query_selector("img[class*='piece'], img.fragment")

            if slider_btn and bg_img and piece_img:
                logger.info("[DataDomeSolver] Found DataDome slider elements. Attempting CV puzzle match...")
                bg_bytes = await bg_img.screenshot()
                piece_bytes = await piece_img.screenshot()

                from .opencv_puzzle_solver import find_puzzle_piece_offset
                offset = find_puzzle_piece_offset(bg_bytes, piece_bytes)

                if offset > 0:
                    from .puzzle_solver import humanized_drag_and_drop
                    box = await slider_btn.bounding_box()
                    if box:
                        await humanized_drag_and_drop(page, slider_btn, int(offset))
                        await asyncio.sleep(3.0)
                        return not await self.detect_datadome_frame(page)

        except Exception as e:
            logger.debug(f"[DataDomeSolver] Local puzzle error: {e}")"""

new_block = """        # 1. Broadened Local Computer Vision & Slider Puzzle Matching
        try:
            slider_btn = None
            for s_sel in [
                ".slider",
                "div[class*='slider-button']",
                "div[role='slider']",
                "#slider",
                ".geetest_slider_button",
                "div[class*='slider']",
                "button[class*='slider']",
                ".secsdk_drag_button",
                "div[id*='slider']",
                "[role='button'][aria-label*='slide' i]",
            ]:
                slider_btn = await frame.query_selector(s_sel)
                if slider_btn and await slider_btn.is_visible():
                    break

            bg_el = None
            for bg_sel in [
                "canvas",
                "img[class*='bg']",
                "img.background",
                "div[class*='bg']",
                "#captcha__frame__canvas",
                "#captcha__frame",
                "div.captcha-bg",
            ]:
                bg_el = await frame.query_selector(bg_sel)
                if bg_el and await bg_el.is_visible():
                    break

            piece_el = None
            for p_sel in [
                "img[class*='piece']",
                "img.fragment",
                "canvas[class*='piece']",
                "div[class*='piece']",
                "div[class*='fragment']",
            ]:
                piece_el = await frame.query_selector(p_sel)
                if piece_el and await piece_el.is_visible():
                    break

            if slider_btn and bg_el:
                logger.info("[DataDomeSolver] Found DataDome slider elements. Computing puzzle notch offset...")
                bg_bytes = await bg_el.screenshot()
                offset = 0

                if piece_el:
                    try:
                        piece_bytes = await piece_el.screenshot()
                        from .opencv_puzzle_solver import find_puzzle_piece_offset
                        offset = find_puzzle_piece_offset(bg_bytes, piece_bytes)
                    except Exception as pe:
                        logger.debug(f"[DataDomeSolver] Template matching exception: {pe}")

                if offset <= 0:
                    from .opencv_puzzle_solver import find_notch_offset_canny
                    offset = find_notch_offset_canny(bg_bytes)

                if offset > 0:
                    from .puzzle_solver import humanized_drag_and_drop
                    logger.info(f"[DataDomeSolver] Dispatching humanized drag by {offset}px...")
                    await humanized_drag_and_drop(page, slider_btn, int(offset))
                    await asyncio.sleep(4.0)
                    still_active = await self.detect_datadome_frame(page)
                    if not still_active:
                        logger.info("[DataDomeSolver] DataDome challenge successfully cleared!")
                        return True
                    logger.warning("[DataDomeSolver] DataDome frame still present after CV drag attempt.")

        except Exception as e:
            logger.debug(f"[DataDomeSolver] Local puzzle error: {e}")"""

if old_block in text:
    text = text.replace(old_block, new_block, 1)
    path.write_text(text, encoding="utf-8")
    print("SUCCESS: Updated datadome_solver.py with robust local CV matching!")
else:
    print("FAIL: Target block not found in datadome_solver.py")
