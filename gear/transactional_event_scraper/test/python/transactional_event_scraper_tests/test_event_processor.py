"""Tests for submission time strategy and pass-QC fill in the event
processors."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from unittest.mock import Mock

from event_capture.event_capture import VisitEventCapture
from event_capture.event_generator import EventGenerator
from event_capture.event_processor import QCEventProcessor, SubmitEventProcessor
from event_capture.models import DateRange, UnmatchedSubmitEvents
from event_capture.submission_time import FirstVersionTime
from test_mocks.mock_flywheel import (
    MockFile,
    MockFileVersion,
    MockFlywheelProxy,
    MockProjectAdaptor,
)

FIRST = datetime(2025, 8, 2, 12, 0, 0, tzinfo=timezone.utc)
CURRENT = datetime(2026, 3, 30, 9, 0, 0, tzinfo=timezone.utc)
VALIDATED = datetime(2026, 3, 31, 10, 0, 0, tzinfo=timezone.utc)
LOG_NAME = "110001_2025-07-01_uds_qc-status.log"


def create_log_file(state: str = "PASS") -> MockFile:
    return MockFile(
        name=LOG_NAME,
        file_id="log-1",
        created=CURRENT,
        modified=CURRENT,
        info={
            "qc": {"form-qc-checker": {"validation": {"state": state, "data": []}}},
            "visit": {
                "ptid": "110001",
                "date": "2025-07-01",
                "module": "UDS",
            },
        },
    )


def create_json_file(validated: Optional[str] = "2026-03-31 10:00:00") -> MockFile:
    info: Dict[str, Any] = {
        "forms": {
            "json": {
                "ptid": "110001",
                "visitdate": "2025-07-01",
                "module": "UDS",
                "packet": "I",
            }
        }
    }
    if validated is not None:
        info["validated-timestamp"] = validated
    return MockFile(name="form.json", info=info)


def create_proxy() -> MockFlywheelProxy:
    proxy = MockFlywheelProxy()
    proxy.add_file_versions(
        "log-1",
        [
            MockFileVersion(version=1, created=FIRST),
            MockFileVersion(version=2, created=CURRENT),
        ],
    )
    return proxy


def create_project(files: List[MockFile]) -> MockProjectAdaptor:
    return MockProjectAdaptor(
        label="ingest-form-adrc",
        group="test-center",
        info={"pipeline_adcid": 123},
        files=list(files),  # type: ignore[arg-type]
    )


class TestSubmitEventProcessor:
    def create_processor(self, project, unmatched, **kwargs):
        return SubmitEventProcessor(
            project=project,
            event_generator=EventGenerator(project),
            unmatched_events=unmatched,
            **kwargs,
        )

    def test_default_dates_submit_from_current_version(self):
        project = create_project([create_log_file()])
        unmatched = UnmatchedSubmitEvents()

        self.create_processor(project, unmatched).process_qc_logs()

        events = unmatched.get_remaining()
        assert len(events) == 1
        assert events[0].timestamp == CURRENT

    def test_first_version_strategy_dates_submit_from_first_version(self):
        project = create_project([create_log_file()])
        unmatched = UnmatchedSubmitEvents()

        self.create_processor(
            project,
            unmatched,
            submission_time=FirstVersionTime(create_proxy()),
        ).process_qc_logs()

        events = unmatched.get_remaining()
        assert len(events) == 1
        assert events[0].timestamp == FIRST

    def test_date_filter_uses_strategy_time(self):
        """A log re-uploaded after the window is included when its first
        version is inside the window."""
        window = DateRange(
            start_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2025, 12, 31, tzinfo=timezone.utc),
        )

        default = UnmatchedSubmitEvents()
        self.create_processor(
            create_project([create_log_file()]), default, date_filter=window
        ).process_qc_logs()
        assert default.count() == 0

        first_version = UnmatchedSubmitEvents()
        self.create_processor(
            create_project([create_log_file()]),
            first_version,
            date_filter=window,
            submission_time=FirstVersionTime(create_proxy()),
        ).process_qc_logs()
        assert first_version.count() == 1


class TestMissingPassQCEvent:
    def create_processor(
        self, project, capture, date_filter=None, submission_time=None
    ):
        kwargs: Dict[str, Any] = {}
        if submission_time:
            kwargs["submission_time"] = submission_time
        return QCEventProcessor(
            project=project,
            event_generator=EventGenerator(project),
            unmatched_events=UnmatchedSubmitEvents(),
            event_capture=capture,
            date_filter=date_filter,
            **kwargs,
        )

    def test_unmatched_pass_packet_gets_pass_qc_at_validated_timestamp(self):
        project = create_project([create_log_file(), create_json_file()])
        capture = Mock(spec=VisitEventCapture)

        self.create_processor(project, capture).process_json_files()

        capture.capture_event.assert_called_once()
        event = capture.capture_event.call_args.args[0]
        assert event.action == "pass-qc"
        assert event.timestamp == VALIDATED

    def test_missing_validated_timestamp_logs_warning_and_skips(self, caplog):
        project = create_project([create_log_file(), create_json_file(validated="")])
        capture = Mock(spec=VisitEventCapture)

        self.create_processor(project, capture).process_json_files()

        capture.capture_event.assert_not_called()
        assert "no validated-timestamp" in caplog.text

    def test_unmatched_failed_packet_gets_no_event(self):
        project = create_project([create_log_file(state="FAIL"), create_json_file()])
        capture = Mock(spec=VisitEventCapture)

        self.create_processor(project, capture).process_json_files()

        capture.capture_event.assert_not_called()

    def test_packet_outside_date_filter_gets_no_event(self):
        project = create_project([create_log_file(), create_json_file()])
        capture = Mock(spec=VisitEventCapture)
        window = DateRange(
            start_date=datetime(2024, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2024, 12, 31, tzinfo=timezone.utc),
        )

        self.create_processor(project, capture, date_filter=window).process_json_files()

        capture.capture_event.assert_not_called()

    def test_date_filter_applies_first_version_time(self):
        project = create_project([create_log_file(), create_json_file()])
        capture = Mock(spec=VisitEventCapture)
        window = DateRange(
            start_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2025, 12, 31, tzinfo=timezone.utc),
        )

        self.create_processor(
            project,
            capture,
            date_filter=window,
            submission_time=FirstVersionTime(create_proxy()),
        ).process_json_files()

        capture.capture_event.assert_called_once()
