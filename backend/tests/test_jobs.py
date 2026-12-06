"""Background jobs run in one place, and the worker reports stalled jobs."""
import asyncio
import os
import unittest
from unittest.mock import patch

import jobs


class JobSwitchTests(unittest.TestCase):
    def test_api_runs_jobs_unless_switched_off(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("RUN_BACKGROUND_JOBS", None)
            self.assertTrue(jobs.enabled_in_api())
        for off in ("false", "FALSE", "0", "no"):
            with patch.dict(os.environ, {"RUN_BACKGROUND_JOBS": off}):
                self.assertFalse(jobs.enabled_in_api(), off)

    def test_every_job_is_registered(self):
        self.assertEqual(set(jobs.JOBS), {"medication_monitor", "panic_delivery", "panic_email",
                                          "appointment_reminders", "progress_video_retention"})


class JobStatusTests(unittest.TestCase):
    def setUp(self):
        self.saved = (dict(jobs._last_success), jobs._started_at)

    def tearDown(self):
        jobs._last_success.clear()
        jobs._last_success.update(self.saved[0])
        jobs._started_at = self.saved[1]

    def test_not_running_before_start(self):
        jobs._started_at = None
        self.assertFalse(jobs.status()["running"])

    def test_fresh_jobs_are_healthy_and_a_stalled_one_is_flagged(self):
        jobs._started_at = 1000.0
        jobs._last_success.clear()
        jobs._last_success.update({name: 1000.0 for name in jobs.JOBS})
        state = jobs.status(now=1060.0)
        self.assertTrue(state["running"])
        self.assertFalse(any(job["stale"] for job in state["jobs"].values()))
        # Panic delivery runs every 2 s; five minutes without success is a stall.
        state = jobs.status(now=1300.0)
        self.assertTrue(state["jobs"]["panic_delivery"]["stale"])
        self.assertFalse(state["jobs"]["progress_video_retention"]["stale"])

    def test_a_job_that_never_succeeds_goes_stale(self):
        jobs._started_at = 1000.0
        jobs._last_success.clear()
        self.assertTrue(jobs.status(now=1000.0 + 600)["jobs"]["medication_monitor"]["stale"])


class LoopTests(unittest.TestCase):
    def test_a_failing_job_is_retried_and_not_marked_successful(self):
        calls = []

        def flaky():
            calls.append(1)
            raise RuntimeError("storage down")

        async def run():
            with patch.dict(jobs.JOBS, {"probe": (flaky, 0, None)}):
                task = asyncio.create_task(jobs._loop("probe", None))
                for _ in range(300):  # up to 3 s on a slow machine
                    if len(calls) > 1:
                        break
                    await asyncio.sleep(0.01)
                task.cancel()

        jobs._last_success.pop("probe", None)
        asyncio.run(run())
        self.assertGreater(len(calls), 1)
        self.assertNotIn("probe", jobs._last_success)


class WorkerHealthTests(unittest.TestCase):
    def test_health_is_503_when_a_job_is_stale(self):
        from fastapi.testclient import TestClient
        with patch("firebase_admin_init.init_firebase"):
            import worker
        client = TestClient(worker.app)  # no context manager: lifespan (jobs) not started
        with patch.object(jobs, "status", return_value={"running": True, "jobs": {"panic_delivery": {"secondsSinceSuccess": 400, "stale": True}}}):
            response = client.get("/health")
        self.assertEqual(response.status_code, 503)
        with patch.object(jobs, "status", return_value={"running": True, "jobs": {"panic_delivery": {"secondsSinceSuccess": 1, "stale": False}}}):
            self.assertEqual(client.get("/health").status_code, 200)
        with patch.object(jobs, "status", return_value={"running": False, "jobs": {}}):
            self.assertEqual(client.get("/health").status_code, 503)


if __name__ == "__main__":
    unittest.main()
