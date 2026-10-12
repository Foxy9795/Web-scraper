"""wreq: BoringSSL HTTP client with browser emulation (the library rnet is a sibling of)."""
import asyncio

from _emit import arg, emit

url, proxy = arg("--url"), arg("--proxy")


def _status(r):
    s = getattr(r, "status", 0)
    for attr in ("as_int", "as_u16"):
        if hasattr(s, attr):
            return int(getattr(s, attr)())
    try:
        return int(s)
    except Exception:
        return int(str(s).split()[0]) if str(s).split() and str(s).split()[0].isdigit() else 0


async def main():
    import wreq
    emu = None
    for name in ("Chrome", "Chrome137", "Chrome136", "Chrome135"):
        emu = getattr(getattr(wreq, "Emulation", None), name, None)
        if emu is not None:
            break
    kw = {"emulation": emu} if emu is not None else {}
    if proxy:
        kw["proxy"] = wreq.Proxy.all(proxy)
    client = wreq.Client(**kw)
    r = await client.get(url)
    text = await r.text()
    emit(text, str(getattr(r, "url", url)), _status(r))


try:
    asyncio.run(main())
except Exception as exc:
    emit("", url, 0, error=f"{type(exc).__name__}: {exc}"[:300])
