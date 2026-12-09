"""Tests that the form scheduler waits for pipeline jobs in the `scheduled`
state."""

from unittest.mock import MagicMock, patch

import pytest

from configs.ingest_configs import Pipeline, PipelineConfigs
from form_scheduler_app.form_scheduler_queue import FormSchedulerQueue
from form_scheduler_app_test.test_integration_form_scheduler_queue import (
    MockFileForQueue,
    MockProjectAdaptorForQueue,
)
from gear_execution.gear_trigger import GearConfigs, GearInfo, GearInput
from test_mocks.mock_event_capture import MockVisitEventCapture
from test_mocks.mock_flywheel import (
    MockFlywheelProxy,
    MockJob,
    MockParentRef,
)

PROJECT_ID = "project-123"
GEAR_NAME = "form-deletion"


@pytest.fixture
def proxy() -> MockFlywheelProxy:
    proxy = MockFlywheelProxy()
    acquisition = MagicMock()
    acquisition.id = "acquisition-123"
    proxy.add_container("acquisition-123", acquisition)
    return proxy


@pytest.fixture
def deletion_configs() -> PipelineConfigs:
    pipeline = Pipeline(
        name="deletion",
        modules=["UDS"],
        tags=["pending-delete"],
        extensions=[".json"],
        starting_gear=GearInfo(
            gear_name=GEAR_NAME,
            inputs=[GearInput(label="request_file", file_locator="matched")],
            configs=GearConfigs(),
        ),
        notify_user=False,
        sequential=False,
    )
    return PipelineConfigs(gears=[GEAR_NAME], pipelines=[pipeline])


@pytest.fixture
def scheduler(proxy, deletion_configs) -> FormSchedulerQueue:
    request_file = MockFileForQueue(
        name="delete_100020_2025-01-01_uds.json", tags=["pending-delete"]
    )
    request_file.parent_ref = MockParentRef(id="acquisition-123")  # type: ignore[assignment]
    project = MockProjectAdaptorForQueue(
        label="ingest-form-alpha", project_id=PROJECT_ID, files=[request_file]
    )
    queue = FormSchedulerQueue(
        proxy=proxy,
        project=project,
        pipeline_configs=deletion_configs,
        event_capture=MockVisitEventCapture(),
    )
    queue.queue_files_for_pipeline(deletion_configs.pipelines[0])
    return queue


def test_waits_for_scheduled_pipeline_job_before_trigger(proxy, scheduler):
    job = MockJob(
        states=["scheduled", "complete"], gear_name=GEAR_NAME, project_id=PROJECT_ID
    )
    proxy.add_job(job)

    job_waited: list[int] = []
    with (
        patch("jobs.job_poll.time.sleep"),
        patch(
            "form_scheduler_app.form_scheduler_queue.trigger_gear",
            side_effect=lambda **kwargs: job_waited.append(job.reload_count),
        ),
    ):
        scheduler.process_pipeline_queues()

    # the scheduled job was polled until finished before the gear was triggered
    assert job_waited == [1]
