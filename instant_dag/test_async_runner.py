import asyncio
import unittest

from . import Graph, Task, Status
from .async_runner import ExecutionOptions, execute_async


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_dependency_values(self):
        async def root(_):
            return 7
        async def child(inputs):
            return inputs["a"] * 3
        report = await execute_async(
            Graph([Task("b", ("a",)), Task("a")]),
            {"a": root, "b": child},
        )
        self.assertTrue(report.ok)
        self.assertEqual(report.results["b"].value, 21)

    async def test_concurrency_bound(self):
        running = peak = 0
        gate = asyncio.Event()
        async def handler(_):
            nonlocal running, peak
            running += 1
            peak = max(peak, running)
            if running == 2:
                gate.set()
            try:
                await gate.wait()
                await asyncio.sleep(0)
            finally:
                running -= 1
        names = ["a", "b", "c", "d"]
        report = await asyncio.wait_for(execute_async(
            Graph(Task(n) for n in names),
            {n: handler for n in names}, ExecutionOptions(concurrency=2)
        ), 2)
        self.assertTrue(report.ok)
        self.assertEqual(peak, 2)

    async def test_timeout_and_blocking(self):
        async def slow(_):
            await asyncio.Event().wait()
        async def forbidden(_):
            self.fail("Blocked task executed")
        async def independent(_):
            return 9
        report = await execute_async(
            Graph([Task("a", retries=1), Task("b", ("a",)), Task("c")]),
            {"a": slow, "b": forbidden, "c": independent},
            ExecutionOptions(timeout=0.01),
        )
        self.assertEqual(report.results["a"].attempts, 2)
        self.assertEqual(report.results["a"].status, Status.FAILED)
        self.assertEqual(report.results["b"].status, Status.BLOCKED)
        self.assertEqual(report.results["c"].value, 9)

    async def test_retry_recovery(self):
        attempts = 0
        async def flaky(_):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise RuntimeError("temporary")
            return "ok"
        report = await execute_async(
            Graph([Task("a", retries=1)]), {"a": flaky}
        )
        self.assertTrue(report.ok)
        self.assertEqual(report.results["a"].attempts, 2)

    async def test_cancellation_cleans_up(self):
        started = asyncio.Event()
        stopped = asyncio.Event()
        async def handler(_):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()
        future = asyncio.create_task(execute_async(
            Graph([Task("a")]), {"a": handler}
        ))
        await asyncio.wait_for(started.wait(), 2)
        future.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await future
        self.assertTrue(stopped.is_set())

    async def test_preflight(self):
        async def handler(_):
            self.fail("Invalid configuration executed")
        with self.assertRaises(ValueError):
            await execute_async(Graph([Task("a")]), {"a": handler, "b": handler})

    async def test_empty(self):
        self.assertTrue((await execute_async(Graph([]), {})).ok)

    def test_options_validation(self):
        for kwargs in ({"concurrency": 0}, {"concurrency": True},
                       {"timeout": float("nan")}, {"timeout": 0},
                       {"retry_delay": -1}, {"retry_delay": None}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                ExecutionOptions(**kwargs)
