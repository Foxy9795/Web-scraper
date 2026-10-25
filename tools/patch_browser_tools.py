from pathlib import Path

fp = Path(r"C:\Users\siddh\Desktop\Sid Project\Python\Antigravity\scraper\app\scraper\browser_tools.py")
content = fp.read_text(encoding="utf-8")

target_fragment = "_REQUIRES = {"

injection = '''async def _seleniumbase(url, proxy, is_challenge) -> ToolResult:
    import asyncio
    from engines.seleniumbase_uc_engine import SeleniumBaseUCEngine
    engine = SeleniumBaseUCEngine(headless=True)
    res = await asyncio.to_thread(engine.fetch, url)
    return ToolResult(
        html=res.get("content", ""),
        final_url=res.get("url", url),
        status=res.get("status", 200)
    )


async def _botright(url, proxy, is_challenge) -> ToolResult:
    from engines.botright_engine import BotrightEngine
    engine = BotrightEngine(headless=True)
    res = await engine.fetch(url)
    return ToolResult(
        html=res.get("content", ""),
        final_url=res.get("url", url),
        status=res.get("status", 200)
    )

'''

if target_fragment in content and "_seleniumbase" not in content:
    idx = content.find("# ---- registry")
    if idx != -1:
        new_content = content[:idx] + injection + content[idx:]
        new_content = new_content.replace(
            '"edge": "playwright",\n}',
            '"edge": "playwright", "seleniumbase": "seleniumbase", "botright": "botright",\n}'
        )
        new_content = new_content.replace(
            '"edge": _edge,\n}',
            '"edge": _edge, "seleniumbase": _seleniumbase, "botright": _botright,\n}'
        )
        fp.write_text(new_content, encoding="utf-8")
        print("[+] Injected seleniumbase and botright into browser_tools.py!")
    else:
        print("[-] Registry marker not found")
else:
    print("[*] Already patched or target not found")
