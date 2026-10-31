from pathlib import Path

path = Path("app/scraper/cascade.py")
text = path.read_text(encoding="utf-8")

target1 = """        except Exception as e:
            _log_layer_error("L4A", f"Camoufox launch/run for {url}", e)
            return None"""

repl1 = """        except Exception as e:
            err_str = str(e).lower()
            if proxy and any(p_err in err_str for p_err in ["proxy", "net_reset", "connection_refused", "10061"]):
                logger.warning(f"[L4A] Proxy {proxy} failed ({e}); immediately retrying Camoufox directly...")
                proxy_manager.report_failure(proxy)
                return await self._layer_4_camoufox(url, None)
            _log_layer_error("L4A", f"Camoufox launch/run for {url}", e)
            return None"""

target2 = """        except Exception as e:
            _log_layer_error("L4B", f"Chromium launch/run for {url}", e)
            return None"""

repl2 = """        except Exception as e:
            err_str = str(e).lower()
            if proxy and any(p_err in err_str for p_err in ["proxy", "net_reset", "connection_refused", "10061"]):
                logger.warning(f"[L4B] Proxy {proxy} failed ({e}); immediately retrying Playwright directly...")
                proxy_manager.report_failure(proxy)
                return await self._layer_4_playwright(url, None)
            _log_layer_error("L4B", f"Chromium launch/run for {url}", e)
            return None"""

if target1 in text and target2 in text:
    text = text.replace(target1, repl1, 1).replace(target2, repl2, 1)
    path.write_text(text, encoding="utf-8")
    print("SUCCESS: Updated cascade.py with proxy retry fallbacks!")
else:
    print("FAIL: Targets not matched.", target1 in text, target2 in text)
