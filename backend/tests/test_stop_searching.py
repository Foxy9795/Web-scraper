import asyncio

from app.services import cross_store_discovery as csd


def test_cancel_background_stops_registered_tasks():
    async def go():
        started = asyncio.Event()

        async def work():
            started.set()
            await asyncio.sleep(30)

        t = asyncio.ensure_future(work())
        csd._BACKGROUND_BY_PRODUCT.setdefault(777, set()).add(t)
        await started.wait()
        assert csd.cancel_background(777) == 1
        try:
            await t
        except asyncio.CancelledError:
            pass
        assert t.cancelled()
        assert csd.cancel_background(777) == 0

    asyncio.run(go())
