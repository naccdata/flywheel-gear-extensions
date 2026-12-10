"""Simulation of pipeline-event-logger scenarios that leave a passing packet
without a pass-QC event (issue #564).

These tests run the real `PipelineEventLogger` and the shared
`create_visit_event` against mocked Flywheel objects. Each test is one
scenario; the docstring gives the scenario and the data pattern that would
show it in real data.

Naming convention:

- `test_gap_*`: CHARACTERIZATION OF A GAP. The test asserts what the current
  code does, which is to write no pass-qc event for a file whose upstream
  gear passed. These are not regression tests.
- `test_ruled_out_*`: the scenario was considered and the current code does
  emit an event.

Scope note: this gear requires `file.info.data_identification`. The gear's
own documentation says form gears do not write it (they write
`file.info.visit` or `file.info.forms.json`) and that the form pipeline is
covered by the form-scheduler's event accumulator, so the repository does not
wire this gear to UDS or NP visit files. A `form-qc-checker` example
configuration is checked in under `gear/pipeline_event_logger/data`, so a
deployed instance on form files cannot be excluded from the repository alone.
These tests therefore describe what this gear would do on form files, and are
a secondary path for the issue.
"""

from datetime import datetime
from typing import Any, Optional
from unittest.mock import Mock, patch

import pytest

from event_capture.event_capture import VisitEventCapture
from event_capture.visit_events import ACTION_NOT_PASS_QC, ACTION_PASS_QC
from gear_execution.gear_execution import GearExecutionError
from pipeline_event_logger_app.main import PipelineEventLogger
from pipeline_event_logger_test.test_factories import (
    build_data_identification_dict,
    build_qc_info,
    create_mock_file_entry,
    create_mock_project_adaptor,
)

UPSTREAM = "form-qc-checker"
FORM_ACTIONS: dict[str, str] = {"pass": ACTION_PASS_QC, "fail": ACTION_NOT_PASS_QC}


def build_info(
    *,
    status: str = "PASS",
    data_identification: Optional[dict[str, Any]] = None,
    include_data_identification: bool = True,
    validated_timestamp: Optional[str] = "2026-08-10 10:30:00",
) -> dict[str, Any]:
    """File info as written by an upstream form gear."""
    info = build_qc_info(UPSTREAM, status=status)  # type: ignore[arg-type]
    if include_data_identification:
        info["data_identification"] = (
            data_identification
            if data_identification is not None
            else build_data_identification_dict(module="UDS", visitnum="1")
        )
    if validated_timestamp is not None:
        info["validated-timestamp"] = validated_timestamp
    return info


@pytest.fixture
def capture() -> Mock:
    return Mock(spec=VisitEventCapture)


@pytest.fixture(autouse=True)
def qc_log_collaborators():
    """Replace the QC log writers; this module is about events, not logs.

    Yields the `QCStatusLogManager` class mock so tests can make the log
    update fail.
    """
    with (
        patch("pipeline_event_logger_app.main.ErrorLogTemplate"),
        patch("pipeline_event_logger_app.main.FileVisitAnnotator"),
        patch("pipeline_event_logger_app.main.QCStatusLogManager") as manager,
    ):
        yield manager


def run_logger(
    info: dict[str, Any],
    *,
    capture: Optional[Mock],
    event_actions: Optional[dict[str, str]] = None,
    project_label: str = "ingest-form-alpha",
    dry_run: bool = False,
) -> None:
    file_entry = create_mock_file_entry(
        info=info, modified=datetime(2026, 8, 10, 11, 0, 0)
    )
    PipelineEventLogger(
        file_entry=file_entry,
        project=create_mock_project_adaptor(label=project_label),
        upstream_gear_name=UPSTREAM,
        event_capture=capture,
        event_actions=FORM_ACTIONS if event_actions is None else event_actions,
        dry_run=dry_run,
    ).run()


class TestBaseline:
    def test_baseline_pass_event(self, capture: Mock) -> None:
        """Form file with form-qc-checker PASS and data_identification gets a
        pass-qc event attributed to the upstream gear."""
        run_logger(build_info(), capture=capture)

        capture.capture_event.assert_called_once()
        event = capture.capture_event.call_args.args[0]
        assert event.action == ACTION_PASS_QC
        assert event.gear_name == UPSTREAM
        assert event.module == "UDS"


class TestConfigurationGaps:
    """Configuration decides whether any event is attempted."""

    def test_gap_event_capture_not_configured(self, capture: Mock) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: gear config has no
        `event_actions` (or no bucket/environment), so `event_capture` is None.
        The QC log is still updated and no event is written.

        Pattern: pipeline-event-logger jobs for a project whose gear config
        omits `event_actions`; every passing file missing events from the
        date that configuration was deployed.
        """
        run_logger(build_info(), capture=None, event_actions={})

        capture.capture_event.assert_not_called()

    def test_gap_no_action_configured_for_pass(self, capture: Mock) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: `event_actions` has `fail` but
        no `pass` key (or the key is misspelled).

        Pattern: not-pass-qc events present for a project, pass-qc events
        absent.
        """
        run_logger(
            build_info(), capture=capture, event_actions={"fail": ACTION_NOT_PASS_QC}
        )

        capture.capture_event.assert_not_called()

    def test_gap_in_review_outcome_has_no_action(self, capture: Mock) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: upstream gear ends IN REVIEW
        and `event_actions` (as in the checked-in form-qc-checker config) has
        only `pass` and `fail`. No event is written for IN REVIEW.

        Pattern: upstream QC state `IN REVIEW` on the file at the time of the
        job.
        """
        run_logger(build_info(status="IN REVIEW"), capture=capture)

        capture.capture_event.assert_not_called()

    def test_gap_dry_run(self, capture: Mock) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: the gear is run with `dry_run`
        true. All writes, including events, are skipped.

        Pattern: pipeline-event-logger job config with `dry_run: true`.
        """
        run_logger(build_info(), capture=capture, dry_run=True)

        capture.capture_event.assert_not_called()


class TestInputGaps:
    """Missing or invalid file metadata makes the gear fail, which is a visible
    job failure and not a silent skip."""

    def test_gap_data_identification_missing_fails_job_before_any_write(
        self, capture: Mock, qc_log_collaborators: Mock
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: `file.info.data_identification`
        is absent. `GearExecutionError` is raised before the QC log update and
        before event capture.

        Pattern: failed pipeline-event-logger job on the file; this is
        visible as a failed job, unlike the silent paths. Every UDS or NP
        file would take this path if the gear were triggered on form files
        that do not carry `data_identification`.
        """
        with pytest.raises(GearExecutionError, match="data_identification"):
            run_logger(build_info(include_data_identification=False), capture=capture)

        capture.capture_event.assert_not_called()
        qc_log_collaborators.return_value.update_qc_log.assert_not_called()

    def test_gap_data_identification_invalid_date_fails_job(
        self, capture: Mock
    ) -> None:
        """CHARACTERIZATION OF A GAP.

        Scenario: `data_identification.date` is
        not a valid date. The gear raises; no event.
        """
        info = build_info(
            data_identification=build_data_identification_dict(date="19-03-2026x")
        )

        with pytest.raises(GearExecutionError, match="Invalid data_identification"):
            run_logger(info, capture=capture)

        capture.capture_event.assert_not_called()

    def test_gap_upstream_gear_qc_entry_missing_fails_job(self, capture: Mock) -> None:
        """CHARACTERIZATION OF A GAP.

        Scenario: `file.info.qc` has no entry
        for the configured `upstream_gear_name` (name mismatch between the
        gear config and what the upstream gear writes). The gear raises.
        """
        info = build_info()
        info["qc"] = {"some-other-gear": info["qc"][UPSTREAM]}

        with pytest.raises(GearExecutionError):
            run_logger(info, capture=capture)

        capture.capture_event.assert_not_called()


class TestEventCreationAndWrite:
    """SHARED `create_visit_event` and the S3 write, which swallow errors."""

    @pytest.mark.parametrize(
        "label", ["ingest", "ingest-form-my-study", "adrc-form-uds"]
    )
    def test_gap_project_label_not_parseable(self, capture: Mock, label: str) -> None:
        """CHARACTERIZATION OF A GAP. SHARED. Scenario: project label has no
        datatype, a hyphenated study id, or an unknown stage.
        `create_visit_event` returns None; the gear logs a warning and the job
        succeeds.

        Pattern: every packet of one project missing; project label not of
        the form `{stage}-{datatype}[-{study}]`.
        """
        run_logger(build_info(), capture=capture, project_label=label)

        capture.capture_event.assert_not_called()

    def test_gap_capture_event_raises(self, capture: Mock) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: the S3 write raises. The error
        is logged as a non-critical warning and the job succeeds, so the packet
        has a QC log update and no event.

        Pattern: pipeline-event-logger job marked successful with a "Failed
        to capture event to S3 (non-critical)" warning.
        """
        capture.capture_event.side_effect = RuntimeError("S3 error")

        run_logger(build_info(), capture=capture)

        capture.capture_event.assert_called_once()

    def test_ruled_out_qc_log_update_failure_does_not_block_event(
        self, capture: Mock, qc_log_collaborators: Mock
    ) -> None:
        """RULED OUT.

        Scenario: the QC log update raises. It is non-critical
        and the event is still written (unlike the form-scheduler path, where
        a QC log that cannot be read blocks the event).
        """
        qc_log_collaborators.return_value.update_qc_log.side_effect = RuntimeError(
            "log update failed"
        )

        run_logger(build_info(), capture=capture)

        capture.capture_event.assert_called_once()

    def test_ruled_out_unparseable_validated_timestamp_uses_modified(
        self, capture: Mock
    ) -> None:
        """RULED OUT.

        Scenario: `validated-timestamp` cannot be parsed. The
        gear falls back to `file.modified` and writes the event.
        """
        run_logger(build_info(validated_timestamp="not a timestamp"), capture=capture)

        event = capture.capture_event.call_args.args[0]
        assert event.timestamp == datetime(2026, 8, 10, 11, 0, 0)

    def test_ruled_out_status_is_the_upstream_gear_only(self, capture: Mock) -> None:
        """RULED OUT as a cause of missing events.

        The gear derives status from `qc.{upstream_gear_name}` only.
        Another gear's FAIL in the same file does not suppress the pass
        event, unlike the form-scheduler path which uses the aggregate
        across gears.
        """
        info = build_info()
        info["qc"]["identifier-lookup"] = {
            "validation": {"state": "FAIL", "data": [], "cleared": []}
        }

        run_logger(info, capture=capture)

        capture.capture_event.assert_called_once()
