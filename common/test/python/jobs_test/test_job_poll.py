"""Tests that jobs in the `scheduled` state are treated as in flight."""

from unittest.mock import patch

import pytest

from jobs.job_poll import IN_FLIGHT_STATES, JobPoll
from test_mocks.mock_flywheel import MockFlywheelProxy, MockJob


@pytest.fixture(autouse=True)
def no_sleep():
    """Avoids real waiting in the poll loops."""
    with patch("jobs.job_poll.time.sleep"):
        yield


@pytest.fixture
def proxy() -> MockFlywheelProxy:
    return MockFlywheelProxy()


class TestInFlightStates:
    def test_in_flight_states(self):
        assert set(IN_FLIGHT_STATES) == {"pending", "scheduled", "running"}

    def test_search_string_includes_scheduled(self):
        search_str = JobPoll.generate_search_string(
            project_ids_list=["p1"],
            gears_list=["g1"],
            states_list=IN_FLIGHT_STATES,
        )

        assert search_str == (
            "parents.project=|[p1],gear_info.name=|[g1],"
            "state=|[pending,scheduled,running]"
        )


class TestPollJobStatus:
    def test_waits_while_scheduled(self):
        job = MockJob(states=["scheduled", "running", "complete"])

        assert JobPoll.poll_job_status(job) == "complete"  # type: ignore[arg-type]
        assert job.reload_count == 2

    def test_scheduled_then_failed_is_reported(self):
        job = MockJob(states=["scheduled", "failed"])

        assert JobPoll.poll_job_status(job) == "failed"  # type: ignore[arg-type]

    def test_complete_job_is_not_polled(self):
        job = MockJob(states=["complete"])

        assert JobPoll.poll_job_status(job) == "complete"  # type: ignore[arg-type]
        assert job.reload_count == 0


class TestIsJobComplete:
    def test_scheduled_job_completes(self, proxy: MockFlywheelProxy):
        job = MockJob(job_id="j1", states=["scheduled", "complete"])
        proxy.add_job(job)

        assert JobPoll.is_job_complete(proxy, "j1")
        assert job.reload_count == 1


class TestAnotherInstanceRunning:
    def test_sees_scheduled_instance(self, proxy: MockFlywheelProxy):
        proxy.add_job(MockJob(job_id="current", states=["running"], gear_name="g"))
        proxy.add_job(MockJob(job_id="other", states=["scheduled"], gear_name="g"))

        assert JobPoll.is_another_gear_instance_running(
            proxy=proxy,  # type: ignore[arg-type]
            gear_name="g",
            project_id="project-1",
            current_job="current",
        )

    def test_only_current_job(self, proxy: MockFlywheelProxy):
        proxy.add_job(MockJob(job_id="current", states=["running"], gear_name="g"))
        proxy.add_job(MockJob(job_id="done", states=["complete"], gear_name="g"))

        assert not JobPoll.is_another_gear_instance_running(
            proxy=proxy,  # type: ignore[arg-type]
            gear_name="g",
            project_id="project-1",
            current_job="current",
        )


class TestWaitForBatchedGroup:
    def test_waits_for_scheduled_job(self, proxy: MockFlywheelProxy):
        job = MockJob(states=["scheduled", "complete"], gear_name="downstream")
        proxy.add_job(job)

        JobPoll.wait_for_batched_group(
            proxy,  # type: ignore[arg-type]
            ["project-1"],
            ["downstream"],
        )

        assert job.reload_count == 1

    def test_ignores_finished_job(self, proxy: MockFlywheelProxy):
        job = MockJob(states=["complete"], gear_name="downstream")
        proxy.add_job(job)

        JobPoll.wait_for_batched_group(
            proxy,  # type: ignore[arg-type]
            ["project-1"],
            ["downstream"],
        )

        assert job.reload_count == 0


class TestMockSearchStrictness:
    def test_search_without_filter_terms_is_rejected(self, proxy: MockFlywheelProxy):
        proxy.add_job(MockJob())
        with pytest.raises(ValueError):
            proxy.find_job('previous_job_id="j1"')

    def test_unknown_filter_field_is_rejected(self, proxy: MockFlywheelProxy):
        proxy.add_job(MockJob())
        with pytest.raises(ValueError):
            proxy.find_jobs("state=|[running],label=|[x]")
