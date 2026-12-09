"""Tests that the pipeline event logger waits for older instances of itself
that are in the `scheduled` state."""

from unittest.mock import Mock, patch

import pytest

from gear_execution.gear_execution import ClientWrapper
from pipeline_event_logger_app.run import PipelineEventLoggerVisitor
from test_mocks.mock_flywheel import MockFile, MockFlywheelProxy, MockJob

GEAR_NAME = "pipeline-event-logger"
PROJECT_ID = "project-1"


@pytest.fixture
def proxy() -> MockFlywheelProxy:
    return MockFlywheelProxy()


@pytest.fixture
def visitor(proxy: MockFlywheelProxy) -> PipelineEventLoggerVisitor:
    client = Mock(spec=ClientWrapper)
    client.get_proxy.return_value = proxy
    return PipelineEventLoggerVisitor(
        client=client,
        file_input=Mock(file_id="file-1"),
        upstream_gear_name="upstream",
        event_capture=None,
        event_actions={},
    )


@pytest.fixture
def context() -> Mock:
    context = Mock()
    context.config.job = {"id": "b-current"}
    context.config.destination = {"id": PROJECT_ID}
    context.manifest.name = GEAR_NAME
    return context


@pytest.mark.parametrize("state", ["pending", "scheduled", "running"])
def test_waits_for_older_in_flight_instance(visitor, proxy, context, state):
    older = MockJob(
        job_id="a-older",
        states=[state, "complete"],
        gear_name=GEAR_NAME,
        project_id=PROJECT_ID,
    )
    proxy.add_job(older)
    proxy.add_file(MockFile(name="input.json", file_id="file-1"))
    reloads_when_logging: list[int] = []
    with (
        patch("jobs.job_poll.time.sleep"),
        patch.object(proxy, "get_project_by_id", return_value=Mock()),
        patch("pipeline_event_logger_app.run.ProjectAdaptor"),
        patch("pipeline_event_logger_app.run.PipelineEventLogger") as logger_class,
    ):
        logger_class.return_value.run.side_effect = lambda: (
            reloads_when_logging.append(older.reload_count)
        )
        visitor.run(context)

    # the older job was polled until finished before the event logger ran
    assert reloads_when_logging == [1]
