"""Tests for the form-scheduler only-one-instance guard."""

from unittest.mock import Mock, patch

import pytest

from form_screening_app.main import trigger_scheduler_gear
from test_mocks.mock_flywheel import MockFlywheelProxy, MockJob

SCHEDULER = "form-scheduler"


@pytest.fixture
def proxy() -> MockFlywheelProxy:
    return MockFlywheelProxy()


@pytest.fixture
def project() -> Mock:
    project = Mock()
    project.id = "project-1"
    return project


@pytest.fixture
def scheduler_gear() -> Mock:
    gear = Mock()
    gear.gear_name = SCHEDULER
    return gear


@pytest.fixture
def trigger():
    with (
        patch("form_screening_app.main.trigger_gear") as trigger_gear,
        patch("form_screening_app.main.get_scheduler_gear_inputs"),
    ):
        yield trigger_gear


class TestTriggerSchedulerGear:
    @pytest.mark.parametrize("state", ["pending", "scheduled", "running"])
    def test_in_flight_scheduler_prevents_trigger(
        self, proxy, project, scheduler_gear, trigger, state
    ):
        proxy.add_job(MockJob(states=[state], gear_name=SCHEDULER))

        trigger_scheduler_gear(
            proxy=proxy, project=project, scheduler_gear=scheduler_gear
        )

        trigger.assert_not_called()

    def test_finished_scheduler_allows_trigger(
        self, proxy, project, scheduler_gear, trigger
    ):
        proxy.add_job(MockJob(states=["complete"], gear_name=SCHEDULER))

        trigger_scheduler_gear(
            proxy=proxy, project=project, scheduler_gear=scheduler_gear
        )

        trigger.assert_called_once()
