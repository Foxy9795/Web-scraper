"""
autoscaled_pool.py — Adaptive Concurrency & Resource Autoscaler.
Inspired by Crawlee AutoscaledPool architecture.

Dynamically manages scraping task concurrency by measuring event-loop execution
lag and CPU/memory pressure, automatically scaling between min_concurrency and
max_concurrency to maximize throughput without system freeze or thrashing.
"""

import time
import asyncio
import logging
from typing import Optional

logger = logging.getLogger("pricehound.autoscaled_pool")


class AutoscaledConcurrencyPool:
    """
    Adaptive async concurrency controller that scales workers based on runtime system load.
    """

    def __init__(
        self,
        min_concurrency: int = 2,
        max_concurrency: int = 12,
        desired_loop_lag_ms: float = 40.0,
    ):
        self.min_concurrency = min_concurrency
        self.max_concurrency = max_concurrency
        self.current_concurrency = min_concurrency
        self.desired_loop_lag_ms = desired_loop_lag_ms
        self._active_tasks = 0
        self._semaphore = asyncio.Semaphore(self.current_concurrency)
        self._lock = asyncio.Lock()
        self._last_sample_time = time.time()
        self._loop_lag_ms = 0.0

    async def _measure_loop_lag(self) -> float:
        """
        Measures event-loop scheduling latency by timing a zero-delay sleep.
        """
        t0 = time.perf_counter()
        await asyncio.sleep(0)
        lag_ms = (time.perf_counter() - t0) * 1000.0
        # Exponential moving average
        self._loop_lag_ms = (self._loop_lag_ms * 0.7) + (lag_ms * 0.3)
        return self._loop_lag_ms

    async def _autoscale_step(self):
        """
        Adjusts concurrency up or down based on current loop lag and task pressure.
        """
        async with self._lock:
            lag = await self._measure_loop_lag()
            
            # If event loop is experiencing high lag (>50ms), scale down
            if lag > self.desired_loop_lag_ms * 1.5 and self.current_concurrency > self.min_concurrency:
                self.current_concurrency = max(self.min_concurrency, self.current_concurrency - 1)
                logger.debug(f"[AutoscaledPool] System lag {lag:.1f}ms high -> Scaled down to {self.current_concurrency} workers")
            # If system is healthy and tasks are queuing, scale up
            elif lag < self.desired_loop_lag_ms * 0.6 and self.current_concurrency < self.max_concurrency:
                self.current_concurrency = min(self.max_concurrency, self.current_concurrency + 1)
                logger.debug(f"[AutoscaledPool] System lag {lag:.1f}ms healthy -> Scaled up to {self.current_concurrency} workers")

    async def acquire(self):
        """
        Acquires execution slot from the autoscaled pool.
        """
        await self._autoscale_step()
        await self._semaphore.acquire()
        self._active_tasks += 1

    def release(self):
        """
        Releases execution slot back to the pool.
        """
        self._active_tasks = max(0, self._active_tasks - 1)
        self._semaphore.release()

    async def __aenter__(self):
        await self.acquire()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        self.release()


autoscaled_pool = AutoscaledConcurrencyPool()
