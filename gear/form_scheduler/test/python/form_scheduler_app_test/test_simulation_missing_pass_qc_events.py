"""Simulation of live-path scenarios that leave a passing packet without a
pass-QC event (issue #564).

These tests run the real form-scheduler emitter code
(`EventAccumulator.capture_qc_event`, the finalization queue in
`FormSchedulerQueue`, and the shared `create_visit_event` and
`VisitEventCapture`) against mocked Flywheel objects. Each test is one
scenario. The docstring gives the scenario and the data pattern that would
show it in real data.

Naming convention for tests:

- `test_gap_*`: CHARACTERIZATION OF A GAP. The test asserts the behavior of
  the current code, which is that no pass-qc event is written for a packet
  that (as far as the scenario goes) passed QC. These are not regression
  tests. If production code is changed to close a gap, the test is expected
  to change.
- `test_ruled_out_*`: the scenario was considered and the current code does
  emit an event. These tests guard the conclusion that the scenario does not
  explain missing events.

Code shared with the transactional event scraper (not in scope here) is
marked "SHARED" in the docstring: `create_visit_event`, `VisitEventCapture`,
`DataIdentification` handling and `ErrorLogTemplate`.
"""

import json
from datetime import datetime
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock, Mock, patch

import pytest
from flywheel.models.file_entry import FileEntry

from configs.ingest_configs import (
    FormProjectConfigs,
    Pipeline,
    PipelineConfigs,
)
from error_logging.error_logger import ErrorLogTemplate
from event_capture.event_capture import VisitEventCapture
from event_capture.event_generator import create_visit_event
from event_capture.visit_events import ACTION_PASS_QC, VisitEvent
from flywheel_adaptor.flywheel_proxy import ProjectError
from form_scheduler_app.event_accumulator import EventAccumulator
from form_scheduler_app.form_scheduler_queue import FormSchedulerQueue
from form_scheduler_app_test.conftest import (
    MockFileForQueue,
    MockProjectAdaptorForQueue,
)
from gear_execution.gear_trigger import GearConfigs, GearInfo, GearInput
from nacc_common.data_identification import DataIdentification
from s3.s3_bucket import S3BucketInterface
from test_mocks.mock_configs import uds_ingest_configs
from test_mocks.mock_event_capture import (
    MockVisitEventCapture,
    create_failing_mock_event_capture,
)
from test_mocks.mock_factories import (
    DataIdentificationFactory,
    QCMetadataFactory,
)
from test_mocks.mock_flywheel import (
    MockFile,
    MockFlywheelProxy,
    MockParentRef,
    MockProjectAdaptor,
)

PROJECT_LABEL = "ingest-form-alpha"
PASS_STATES = {"form-qc-checker": "PASS"}


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------


def uds_forms_json(**overrides: Any) -> Dict[str, Any]:
    """forms.json record for a UDS visit."""
    record: Dict[str, Any] = {
        "ptid": "110001",
        "visitdate": "2025-03-19",
        "visitnum": "3F",
        "module": "UDS",
        "packet": "I",
    }
    record.update(overrides)
    return {k: v for k, v in record.items() if v is not None}


def np_forms_json(**overrides: Any) -> Dict[str, Any]:
    """forms.json record for an NP packet (date in `npformdate`, no
    visitnum)."""
    record: Dict[str, Any] = {
        "ptid": "110002",
        "npformdate": "2026-08-10",
        "module": "NP",
        "packet": "N",
    }
    record.update(overrides)
    return {k: v for k, v in record.items() if v is not None}


def make_json_file(
    forms: Optional[Dict[str, Any]],
    *,
    name: str = "NACC100000_FORMS-VISIT-3F_UDS.json",
    validated_timestamp: Optional[str] = "2025-03-19 11:30:00",
    tags: Optional[List[str]] = None,
    parent_id: str = "acquisition-123",
) -> MockFileForQueue:
    """Visit JSON file at acquisition level, as queued for finalization."""
    info: Dict[str, Any] = {}
    if forms is not None:
        info["forms"] = {"json": forms}
    if validated_timestamp is not None:
        info["validated-timestamp"] = validated_timestamp
    file = MockFileForQueue(name=name, info=info, tags=tags or [])
    file.parent_ref = MockParentRef(id=parent_id)  # type: ignore[assignment]
    return file


def make_qc_log(
    name: str,
    states: Optional[Dict[str, str]] = None,
    *,
    visit: Optional[DataIdentification] = None,
    modified: Optional[datetime] = None,
    raw_info: Optional[Dict[str, Any]] = None,
) -> MockFile:
    """Project-level QC status log.

    Args:
        name: QC log file name
        states: gear name to QC state; defaults to form-qc-checker PASS
        visit: visit metadata for the custom info `visit` key
        modified: Flywheel modified timestamp
        raw_info: replaces the generated info entirely when given
    """
    if raw_info is not None:
        info = raw_info
    else:
        qc_model = QCMetadataFactory.create_qc_metadata_with_status(
            states if states is not None else PASS_STATES
        )
        info = qc_model.model_dump(by_alias=True)
        if visit:
            info["visit"] = visit.model_dump(exclude_none=True, mode="raw")
    return MockFile(
        name=name,
        info=info,
        modified=modified or datetime(2025, 3, 19, 12, 0, 0),
    )


def make_project(
    files: Optional[List[FileEntry]] = None, label: str = PROJECT_LABEL
) -> MockProjectAdaptorForQueue:
    return MockProjectAdaptorForQueue(
        label=label, project_id="project-123", files=files
    )


class StaleQCLog(MockFile):
    """QC log whose in-memory info is stale until `reload()` is called.

    Mirrors the Flywheel SDK behavior that `get_file` can return a file
    whose `info` does not yet reflect the latest write.
    """

    def __init__(self, stale: MockFile, fresh: MockFile) -> None:
        super().__init__(name=stale.name, info=stale.info, modified=stale.modified)
        self._fresh = fresh

    def reload(self, *args, **kwargs):
        return self._fresh


class FakeBucket:
    """In-memory stand-in for the S3 bucket used by VisitEventCapture."""

    def __init__(self, failures_before_success: int = 0) -> None:
        self.objects: Dict[str, str] = {}
        self.put_calls = 0
        self.__failures = failures_before_success

    def as_interface(self) -> S3BucketInterface:
        bucket = Mock(spec=S3BucketInterface)
        bucket.put_file_object.side_effect = self.put_file_object
        return bucket

    def put_file_object(self, *, filename: str, contents: str) -> None:
        self.put_calls += 1
        if self.put_calls <= self.__failures:
            raise RuntimeError("simulated S3 failure")
        self.objects[filename] = contents


@pytest.fixture
def capture() -> MockVisitEventCapture:
    return MockVisitEventCapture()


@pytest.fixture
def accumulator(capture: MockVisitEventCapture) -> EventAccumulator:
    return EventAccumulator(event_capture=capture)


# ---------------------------------------------------------------------------
# Baseline
# ---------------------------------------------------------------------------


class TestBaseline:
    """The happy paths.

    They show the simulation harness emits an event when nothing is
    wrong, so a missing event in a gap test is caused by the scenario.
    """

    def test_baseline_uds_pass(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """UDS packet, QC log named from forms.json, form-qc-checker PASS."""
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log("110001_2025-03-19_3F_uds_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert len(capture.logged_events) == 1
        event = capture.logged_events[0]
        assert event.action == ACTION_PASS_QC
        assert (event.ptid, event.visit_date, event.module) == (
            "110001",
            "2025-03-19",
            "UDS",
        )

    def test_baseline_np_pass(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """NP packet: date from `npformdate`, no visitnum in the QC log
        name."""
        json_file = make_json_file(
            np_forms_json(), name="NACC100001_NP-RECORD-2026-08-10_NP.json"
        )
        qc_log = make_qc_log("110002_2026-08-10_np_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert len(capture.logged_events) == 1
        event = capture.logged_events[0]
        assert (event.module, event.visit_date) == ("NP", "2026-08-10")


# ---------------------------------------------------------------------------
# Scenario group A: QC log lookup by file name
# ---------------------------------------------------------------------------


class TestQCLogLookup:
    """`find_qc_status_for_json_file`: name is built from forms.json
    ({ptid}_{date}[_{visitnum}]_{module}_qc-status.log, packet excluded),
    then the legacy name without visitnum."""

    def test_gap_qc_log_absent(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: no QC log with the expected
        name exists in the project (log deleted, renamed, or never created
        under this name).

        Pattern: a visit JSON tagged for finalization whose project has no
        file `{ptid}_{date}[_{visitnum}]_{module}_qc-status.log` or the
        legacy name without visitnum. Log line: "Failed to find the error log
        file for <json name>".
        """
        json_file = make_json_file(uds_forms_json())

        accumulator.capture_qc_event(json_file, make_project([]))

        assert capture.logged_events == []

    def test_gap_visitnum_formatting_differs_between_log_and_forms_json(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: the QC log name carries a
        visitnum that is spelled differently than in forms.json ("01" vs "1").
        The lookup is an exact string match and visitnum is not normalized.

        Pattern: QC log `{ptid}_{date}_01_uds_qc-status.log` next to a visit
        JSON whose `info.forms.json.visitnum` is "1" (or the reverse), and the
        log has no legacy twin without visitnum.
        """
        json_file = make_json_file(uds_forms_json(visitnum="1"))
        qc_log = make_qc_log("110001_2025-03-19_01_uds_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert capture.logged_events == []

    def test_gap_qc_log_has_visitnum_but_forms_json_has_none(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: the QC log was named with a
        visitnum (new format) but forms.json for the same packet has no
        visitnum, so the new-format name and the legacy name are both the name
        without visitnum, which does not exist. Plausible for NP, whose
        forms.json has no visitnum.

        Pattern: NP (or other non-visit module) QC log
        `{ptid}_{date}_{visitnum}_np_qc-status.log` while the visit JSON has
        no `visitnum`.
        """
        json_file = make_json_file(
            np_forms_json(), name="NACC100001_NP-RECORD-2026-08-10_NP.json"
        )
        qc_log = make_qc_log("110002_2026-08-10_1_np_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert capture.logged_events == []

    def test_gap_ptid_case_differs_between_log_and_forms_json(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. SHARED (DataIdentification/
        ErrorLogTemplate). Scenario: PTID is normalized by stripping whitespace
        and leading zeros only; case is kept. A QC log created from a row with
        "ADRC1000" is not found from forms.json "adrc1000".

        Pattern: two QC logs or a log and JSON whose PTIDs differ only in
        letter case.
        """
        json_file = make_json_file(uds_forms_json(ptid="adrc1000"))
        qc_log = make_qc_log("ADRC1000_2025-03-19_3F_uds_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert capture.logged_events == []

    def test_gap_get_file_error_is_treated_as_log_not_found(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: the project file lookup raises
        (API error, timeout) for both the new-format and the legacy name.
        `find_qc_status_for_json_file` swallows every exception from `get_file`
        and reports "not found", so a transient API failure is
        indistinguishable from a missing log and no event is written or
        retried.

        Pattern: packets whose QC log exists and is PASS, missing events
        clustered in the time window of one scheduler job, with "Failed to
        find the error log file for <json name>" in that job's log for files
        whose logs exist.
        """

        class FailingLookupProject(MockProjectAdaptorForQueue):
            def get_file(self, name: str):
                raise RuntimeError("simulated Flywheel API error")

        json_file = make_json_file(uds_forms_json())
        project = FailingLookupProject(
            label=PROJECT_LABEL,
            files=[make_qc_log("110001_2025-03-19_3F_uds_qc-status.log")],
        )

        accumulator.capture_qc_event(json_file, project)

        assert capture.logged_events == []

    def test_ruled_out_legacy_log_name_without_visitnum(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT.

        Scenario: QC log still has the legacy name without
        visitnum. The legacy fallback finds it and the event is emitted.
        """
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log("110001_2025-03-19_uds_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert len(capture.logged_events) == 1

    def test_ruled_out_ptid_leading_zeros(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT.

        SHARED. Scenario: PTID with leading zeros in forms.json. Both
        the QC log name and the event use the normalized PTID, so the
        log is found and the event carries the PTID without zeros.
        """
        json_file = make_json_file(uds_forms_json(ptid="0110001"))
        qc_log = make_qc_log("110001_2025-03-19_3F_uds_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert [e.ptid for e in capture.logged_events] == ["110001"]

    def test_ruled_out_packet_not_in_log_name(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT.

        SHARED. Scenario: packet differs (I vs F) from what the QC log
        was created with. Packet is not part of the log name, so the
        lookup does not depend on it.
        """
        json_file = make_json_file(uds_forms_json(packet="F"))
        qc_log = make_qc_log("110001_2025-03-19_3F_uds_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert [e.packet for e in capture.logged_events] == ["F"]

    def test_ruled_out_default_log_template_matches_repo_module_configs(self) -> None:
        """RULED OUT for the module configs checked into the repo.

        The accumulator always uses the default `ErrorLogTemplate()`
        (suffix `qc-status`, extension `log`). The repo's `form-data-
        module-configs.json` sets the same suffix and extension for UDS,
        LBD, FTLD and NP. Whether the deployed configs differ is a
        question for real data.
        """
        data_id = DataIdentificationFactory.create_visit_metadata(
            ptid="110001", date="2025-03-19", visitnum="3F", module="UDS"
        )

        assert (
            ErrorLogTemplate().instantiate(data_id)
            == "110001_2025-03-19_3F_uds_qc-status.log"
        )


# ---------------------------------------------------------------------------
# Scenario group B: visit metadata from forms.json (NP vs UDS date field)
# ---------------------------------------------------------------------------


class TestFormsJsonMetadata:
    """`DataIdentificationExtractor.from_json_file_metadata` via
    `find_qc_status_for_json_file`."""

    def test_gap_forms_json_missing_from_file_info(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: the finalization JSON has no
        `info.forms.json` (file replaced or uploaded without metadata).

        Pattern: JSON file tagged for finalization with empty `file.info` or
        without `forms.json`. Log line: "Could not extract data identification".
        """
        json_file = make_json_file(None)
        qc_log = make_qc_log("110001_2025-03-19_3F_uds_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert capture.logged_events == []

    def test_gap_forms_json_missing_module_date_field(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: forms.json carries a date under
        neither `visitdate` nor `npformdate` (e.g. a module whose date column
        is named differently), so no date can be resolved and no QC log name
        can be built.

        Pattern: `info.forms.json` with module set but no `visitdate` and no
        `npformdate` key.
        """
        forms = np_forms_json()
        forms.pop("npformdate")
        forms["otherdate"] = "2026-08-10"
        json_file = make_json_file(forms)
        qc_log = make_qc_log("110002_2026-08-10_np_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert capture.logged_events == []

    def test_gap_np_record_with_visitdate_and_npformdate_without_configs(
        self, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: no `form_configs_file` input
        (optional since form-scheduler 1.4.1) and the NP forms.json carries
        both `visitdate` and `npformdate` with different values. Auto-detect
        takes `visitdate` first, so the QC log name uses the wrong date.

        Pattern: NP visit JSON whose `forms.json.visitdate` is non-empty and
        differs from `forms.json.npformdate`; QC log named with npformdate.
        Whether NP records carry `visitdate` is a question for real data.
        """
        accumulator = EventAccumulator(event_capture=capture)
        json_file = make_json_file(np_forms_json(visitdate="2026-08-01"))
        qc_log = make_qc_log("110002_2026-08-10_np_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert capture.logged_events == []

    def test_ruled_out_np_npformdate_with_configs(
        self, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT.

        Scenario: same NP record as above but form configs
        name `npformdate` as the NP date field. The configured field wins and
        the event is emitted.
        """
        np_configs = uds_ingest_configs().model_copy(
            update={"date_field": "npformdate"}
        )
        form_configs = FormProjectConfigs(
            primary_key="ptid",
            accepted_modules=["NP"],
            module_configs={"NP": np_configs},
        )
        accumulator = EventAccumulator(event_capture=capture, form_configs=form_configs)
        json_file = make_json_file(np_forms_json(visitdate="2026-08-01"))
        qc_log = make_qc_log("110002_2026-08-10_np_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert [e.visit_date for e in capture.logged_events] == ["2026-08-10"]

    def test_gap_configured_date_field_missing_from_record(
        self, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: form configs name a date field
        for the module that is absent from forms.json (config and data
        disagree). The configured field is used exclusively, so there is no
        fall back to auto-detection.

        Pattern: `form-data-module-configs.json` `date_field` for a module
        that is not a key in that module's `forms.json`.
        """
        wrong_configs = uds_ingest_configs().model_copy(
            update={"date_field": "visitdate"}
        )
        form_configs = FormProjectConfigs(
            primary_key="ptid",
            accepted_modules=["NP"],
            module_configs={"NP": wrong_configs},
        )
        accumulator = EventAccumulator(event_capture=capture, form_configs=form_configs)
        json_file = make_json_file(np_forms_json())
        qc_log = make_qc_log("110002_2026-08-10_np_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert capture.logged_events == []

    def test_ruled_out_np_autodetect_without_configs(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT.

        Scenario: no form configs and an NP record with only
        `npformdate`. Auto-detect finds `npformdate` and the event is
        emitted.
        """
        json_file = make_json_file(np_forms_json())
        qc_log = make_qc_log("110002_2026-08-10_np_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert len(capture.logged_events) == 1

    def test_ruled_out_module_unknown_to_configs_falls_back_to_autodetect(
        self, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT.

        Scenario: form configs are present but do not list the
        record's module. The extractor falls back to auto-detection.
        """
        form_configs = FormProjectConfigs(
            primary_key="ptid",
            accepted_modules=["UDS"],
            module_configs={"UDS": uds_ingest_configs()},
        )
        accumulator = EventAccumulator(event_capture=capture, form_configs=form_configs)
        json_file = make_json_file(np_forms_json())
        qc_log = make_qc_log("110002_2026-08-10_np_qc-status.log")

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert len(capture.logged_events) == 1


# ---------------------------------------------------------------------------
# Scenario group C: QC status read from the log
# ---------------------------------------------------------------------------


class TestQCStatusRead:
    """`_check_qc_status`: reload, then `FileQCModel.get_file_status()` which
    aggregates every gear in `info.qc`."""

    LOG_NAME = "110001_2025-03-19_3F_uds_qc-status.log"

    @pytest.mark.parametrize("other_state", ["FAIL", "IN REVIEW"])
    @pytest.mark.parametrize(
        "other_gear", ["identifier-lookup", "form-transformer", "form-qc-coordinator"]
    )
    def test_gap_other_gear_not_pass_while_form_qc_checker_passes(
        self,
        accumulator: EventAccumulator,
        capture: MockVisitEventCapture,
        other_gear: str,
        other_state: str,
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: `form-qc-checker` is PASS but
        another gear entry in the same QC log is FAIL or IN REVIEW. The
        scheduler uses the file-level aggregate over every gear in `info.qc`,
        so no event is written.

        The `form-qc-coordinator` case is the one the code makes plausible:
        the coordinator writes its own entry into the QC log (FAIL when it
        resets a visit, for example a dependent-module visit whose UDS visit
        is not approved) and only a later coordinator run on that visit
        writes PASS over it.

        Pattern: QC log `info.qc` with `form-qc-checker.validation.state ==
        "PASS"` and at least one other gear whose state is FAIL or IN REVIEW.
        If silver's "passed QC" is defined by the form-qc-checker entry alone,
        these packets look like passes with no event.
        """
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log(
            self.LOG_NAME,
            {other_gear: other_state, "form-qc-checker": "PASS"},
        )

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert capture.logged_events == []

    def test_gap_form_qc_checker_in_review(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: `form-qc-checker` ends IN
        REVIEW (alerts waiting for a reviewer). No pass event is written.

        Pattern: QC log `qc.form-qc-checker.validation.state == "IN REVIEW"`
        for a packet that later counts as passed (for example after alerts
        are cleared) without the visit being re-run through the QC checker.
        """
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log(self.LOG_NAME, {"form-qc-checker": "IN REVIEW"})

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert capture.logged_events == []

    def test_gap_qc_log_info_empty(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: the QC log exists but its
        `info` has no `qc` key (log created and not yet populated, or reset by
        a resubmission before the callback runs).

        Pattern: QC log whose `info` lacks `qc` at the time the scheduler
        reads it. Log line: "No QC metadata found in <log>".
        """
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log(self.LOG_NAME, raw_info={})

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert capture.logged_events == []

    def test_gap_qc_state_value_not_in_vocabulary(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: `info.qc` fails model
        validation (state spelled "pass" instead of "PASS"). The validation
        error is swallowed as "not PASS".

        Pattern: QC log `qc.<gear>.validation.state` with a value other than
        PASS, FAIL or IN REVIEW. Log line: "Failed to parse QC metadata for".
        """
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log(
            self.LOG_NAME,
            raw_info={
                "qc": {
                    "form-qc-checker": {
                        "validation": {"state": "pass", "data": [], "cleared": []}
                    }
                }
            },
        )

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert capture.logged_events == []

    def test_gap_qc_log_updated_by_later_submission_before_callback_reads(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: the visit passed and was tagged
        `submission-completed`, then a resubmission of the same visit reset the
        QC log (state IN REVIEW or empty) before the scheduler's callback read
        it. The callback reads the log after `reload()`, so it sees the later
        state and writes no event for the first pass. The second pass writes
        its own event only if it also passes.

        Pattern: a visit with two submissions close in time (QC log
        version history shows PASS then a reset); the pass-qc event is
        missing when the final state is not PASS or when the second pass
        is never re-tagged.
        """
        json_file = make_json_file(uds_forms_json())
        stale = make_qc_log(self.LOG_NAME, {"form-qc-checker": "PASS"})
        fresh = make_qc_log(self.LOG_NAME, {"form-qc-checker": "IN REVIEW"})
        qc_log = StaleQCLog(stale=stale, fresh=fresh)
        project = make_project([])
        project.add_file(qc_log)

        accumulator.capture_qc_event(json_file, project)

        assert capture.logged_events == []

    def test_ruled_out_stale_info_is_refreshed_by_reload(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT for current code (fixed in form-scheduler 1.4.1).

        Scenario: `get_file` returns a QC log whose in-memory `info` is
        empty. The accumulator reloads before reading, so the PASS state is
        seen and the event is emitted. Packets processed by a scheduler
        version before this fix would be gaps; the deployed version at the
        time is a question for real data.
        """
        json_file = make_json_file(uds_forms_json())
        stale = make_qc_log(self.LOG_NAME, raw_info={})
        fresh = make_qc_log(self.LOG_NAME, {"form-qc-checker": "PASS"})
        project = make_project([])
        project.add_file(StaleQCLog(stale=stale, fresh=fresh))

        accumulator.capture_qc_event(json_file, project)

        assert len(capture.logged_events) == 1

    def test_ruled_out_empty_qc_dict_counts_as_pass(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT as a cause of missing events (it is the opposite: an event
        with no evidence of a pass).

        `get_file_status()` returns PASS when `info.qc` is an empty
        dict, because the set of gear states is empty.
        """
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log(self.LOG_NAME, raw_info={"qc": {}})

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert len(capture.logged_events) == 1


# ---------------------------------------------------------------------------
# Scenario group D: visit metadata and event construction
# ---------------------------------------------------------------------------


class TestEventConstruction:
    """`_extract_visit_metadata`, timestamp resolution and SHARED
    `create_visit_event`."""

    LOG_NAME = "110001_2025-03-19_3F_uds_qc-status.log"

    @pytest.mark.parametrize(
        "label",
        [
            "ingest",  # no datatype
            "ingest-form-my-study",  # hyphenated study id is not parsed
            "form-ingest-alpha",  # stage not recognized
        ],
    )
    def test_gap_project_label_not_parseable_as_pipeline_label(
        self,
        accumulator: EventAccumulator,
        capture: MockVisitEventCapture,
        label: str,
    ) -> None:
        """CHARACTERIZATION OF A GAP. SHARED (`create_visit_event`, also used
        by the scraper's event generator for the label check). Scenario: the
        ingest project label has no datatype, an unknown stage, or a study id
        containing a hyphen. `create_visit_event` returns None and the
        accumulator logs a warning.

        Pattern: every passing packet of one project missing, with the
        project label not matching `{ingest|retrospective|sandbox|...}-{datatype}
        [-{study}]`. Concentrated by center/project, not by module.
        """
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log(self.LOG_NAME)

        accumulator.capture_qc_event(json_file, make_project([qc_log], label=label))

        assert capture.logged_events == []

    def test_gap_project_has_no_pipeline_adcid(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. SHARED (`create_visit_event` calls
        `project.get_pipeline_adcid()`). Scenario: project metadata has neither
        `pipeline_adcid` nor `adcid`. `ProjectError` is raised inside
        `create_visit_event`, caught by the broad handler in `capture_qc_event`
        and only logged.

        Pattern: every passing packet of one project missing; project
        `info` lacks `pipeline_adcid` and `adcid`.
        """

        class ProjectWithoutAdcid(MockProjectAdaptorForQueue):
            def get_pipeline_adcid(self) -> int:
                raise ProjectError("Project has no ADCID")

        json_file = make_json_file(uds_forms_json())
        project = ProjectWithoutAdcid(
            label=PROJECT_LABEL, files=[make_qc_log(self.LOG_NAME)]
        )

        accumulator.capture_qc_event(json_file, project)

        assert capture.logged_events == []

    def test_gap_event_capture_raises(self) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: `capture_event` raises (for
        example S3 unavailable after retries). The exception is caught in
        `capture_qc_event`; the file's queue tag was already removed, so
        nothing retries the event.

        Pattern: a cluster of packets in the same scheduler run window with no
        events and an "Error logging events for <file>" ERROR in the gear log.
        """
        failing = create_failing_mock_event_capture()
        accumulator = EventAccumulator(event_capture=failing)
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log(self.LOG_NAME)

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        failing.capture_event.assert_called_once()

    def test_ruled_out_invalid_qc_log_visit_info_falls_back_to_forms_json(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT.

        Scenario: QC log custom info `visit` is present but
        invalid. Extraction falls back to forms.json and the event is
        emitted.
        """
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log(self.LOG_NAME)
        qc_log.info["visit"] = {"ptid": "110001"}  # missing date and module

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert len(capture.logged_events) == 1

    def test_ruled_out_unparseable_validated_timestamp_uses_log_modified(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT.

        Scenario: `validated-timestamp` is unparseable. The
        event timestamp falls back to the QC log's `modified` and the event
        is emitted.
        """
        json_file = make_json_file(uds_forms_json(), validated_timestamp="not a date")
        modified = datetime(2025, 3, 19, 12, 0, 0)
        qc_log = make_qc_log(self.LOG_NAME, modified=modified)

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert [e.timestamp for e in capture.logged_events] == [modified]

    def test_ruled_out_missing_validated_timestamp_uses_log_modified(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT.

        Scenario: no `validated-timestamp` on the visit JSON.
        Falls back to the QC log's `modified`; the event is emitted.
        """
        json_file = make_json_file(uds_forms_json(), validated_timestamp=None)
        qc_log = make_qc_log(self.LOG_NAME)

        accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert len(capture.logged_events) == 1

    def test_ruled_out_event_uses_project_pipeline_adcid(
        self, accumulator: EventAccumulator, capture: MockVisitEventCapture
    ) -> None:
        """RULED OUT as a missing-event cause, relevant to matching.

        SHARED. The event's ADCID is always the project's pipeline
        ADCID, overriding the ADCID in forms.json or the QC log custom
        info. A packet whose data ADCID differs from its project's
        pipeline ADCID (for example a transferred participant) is keyed
        under the project's ADCID.
        """
        json_file = make_json_file(uds_forms_json(adcid=7))
        project = make_project([make_qc_log(self.LOG_NAME)])

        accumulator.capture_qc_event(json_file, project)

        assert [e.pipeline_adcid for e in capture.logged_events] == [
            project.get_pipeline_adcid()
        ]


# ---------------------------------------------------------------------------
# Scenario group E: event write (SHARED VisitEventCapture)
# ---------------------------------------------------------------------------


class TestEventWrite:
    """SHARED: `VisitEventCapture.capture_event` writes one S3 object per
    event, immediately, with a file name that does not include module,
    visitnum or packet."""

    def _event(
        self, module: str, timestamp: datetime, visitnum: Optional[str] = "1"
    ) -> VisitEvent:
        project = MockProjectAdaptor(label=PROJECT_LABEL)
        event = create_visit_event(
            action=ACTION_PASS_QC,
            visit_metadata=DataIdentificationFactory.create_visit_metadata(
                ptid="110001",
                date="2025-03-19",
                visitnum=visitnum or "",
                module=module,
                packet=None,
            ),
            project=project,
            completion_time=timestamp,
            gear_name="form-qc-checker",
        )
        assert event is not None
        return event

    def test_gap_transient_s3_failure_beyond_retries_loses_event(
        self, capture: MockVisitEventCapture
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: S3 `put_object` fails on every
        one of the 4 attempts (initial + 3 retries). `capture_event` raises,
        `capture_qc_event` logs the error, and nothing is buffered or retried
        later.

        Pattern: missing events clustered in time (one scheduler run), with
        "capture_event failed after 3 retries" in the gear log.
        """
        bucket = FakeBucket(failures_before_success=10)
        real_capture = VisitEventCapture(
            s3_bucket=bucket.as_interface(), environment="prod"
        )
        accumulator = EventAccumulator(event_capture=real_capture)
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log("110001_2025-03-19_3F_uds_qc-status.log")

        with patch("utils.decorators.time.sleep"):
            accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert bucket.put_calls == 4
        assert bucket.objects == {}

    def test_ruled_out_s3_failure_recovered_by_retry(self) -> None:
        """RULED OUT.

        Scenario: S3 fails twice and then succeeds. The retry
        wrapper writes the event.
        """
        bucket = FakeBucket(failures_before_success=2)
        real_capture = VisitEventCapture(
            s3_bucket=bucket.as_interface(), environment="prod"
        )
        accumulator = EventAccumulator(event_capture=real_capture)
        json_file = make_json_file(uds_forms_json())
        qc_log = make_qc_log("110001_2025-03-19_3F_uds_qc-status.log")

        with patch("utils.decorators.time.sleep"):
            accumulator.capture_qc_event(json_file, make_project([qc_log]))

        assert len(bucket.objects) == 1

    def test_ruled_out_no_buffering_event_written_on_capture(self) -> None:
        """RULED OUT.

        `capture_event` writes to the bucket during the call. There is
        no buffer that a gear exit could fail to flush.
        """
        bucket = FakeBucket()
        real_capture = VisitEventCapture(
            s3_bucket=bucket.as_interface(), environment="prod"
        )

        real_capture.capture_event(self._event("UDS", datetime(2025, 3, 19, 12, 0, 0)))

        assert len(bucket.objects) == 1

    def test_gap_same_second_events_for_same_ptid_and_date_share_an_s3_key(
        self,
    ) -> None:
        """CHARACTERIZATION OF A GAP. SHARED. Scenario: two pass-qc events with
        the same project, PTID, visit date and timestamp to the second but
        different module or visitnum produce the same object key (`{env}/log-
        pass-qc-{ts}-{adcid}-{project}-{ptid}-{visit_date}.json`). The later
        write replaces the earlier one.

        Pattern: for one PTID and visit date, two packets (different module,
        or different visitnum on the same date) whose `validated-timestamp`
        values are equal to the second, with only one event in the feed.
        """
        bucket = FakeBucket()
        real_capture = VisitEventCapture(
            s3_bucket=bucket.as_interface(), environment="prod"
        )
        same_second = datetime(2025, 3, 19, 12, 0, 0)

        real_capture.capture_event(self._event("UDS", same_second))
        real_capture.capture_event(self._event("LBD", same_second, visitnum="2"))

        assert bucket.put_calls == 2
        assert len(bucket.objects) == 1
        (stored,) = bucket.objects.values()
        assert json.loads(stored)["module"] == "LBD"

    def test_ruled_out_events_with_different_seconds_do_not_collide(self) -> None:
        """RULED OUT when timestamps differ by at least one second."""
        bucket = FakeBucket()
        real_capture = VisitEventCapture(
            s3_bucket=bucket.as_interface(), environment="prod"
        )

        real_capture.capture_event(self._event("UDS", datetime(2025, 3, 19, 12, 0, 0)))
        real_capture.capture_event(self._event("LBD", datetime(2025, 3, 19, 12, 0, 1)))

        assert len(bucket.objects) == 2


# ---------------------------------------------------------------------------
# Scenario group F: finalization queue and callback
# ---------------------------------------------------------------------------


class TestFinalizationQueue:
    """`FormSchedulerQueue` finalization pipeline: which files are queued, when
    tags are removed, and whether the callback runs."""

    @pytest.fixture
    def proxy(self) -> MockFlywheelProxy:
        mock_proxy = MockFlywheelProxy()
        acquisition = MagicMock()
        acquisition.id = "acquisition-123"
        mock_proxy.add_container("acquisition-123", acquisition)
        return mock_proxy

    @pytest.fixture
    def pipeline_configs(self) -> PipelineConfigs:
        pipeline = Pipeline(
            name="finalization",
            modules=["UDS", "NP"],
            tags=["submission-completed"],
            extensions=[".json"],
            starting_gear=GearInfo(
                gear_name="form-qc-coordinator",
                inputs=[GearInput(label="visits_file", file_locator="matched")],
                configs=GearConfigs(),
            ),
            notify_user=False,
            sequential=False,
        )
        return PipelineConfigs(
            gears=["form-qc-coordinator", "form-qc-checker"], pipelines=[pipeline]
        )

    def _run(
        self,
        *,
        proxy: MockFlywheelProxy,
        project: MockProjectAdaptorForQueue,
        pipeline_configs: PipelineConfigs,
        capture: VisitEventCapture,
        rows: List[Dict[str, Any]],
        files_by_id: Dict[str, FileEntry],
        trigger_side_effect: Any = None,
        wait_side_effect: Any = None,
    ) -> Mock:
        """Queue and process the finalization pipeline with patched gear
        trigger, job polling and DataView.

        Returns the trigger mock.
        """

        class DataviewResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self):
                return json.dumps({"data": rows}).encode()

        scheduler = FormSchedulerQueue(
            proxy=proxy,
            project=project,
            pipeline_configs=pipeline_configs,
            event_capture=capture,
        )
        with (
            patch(
                "form_scheduler_app.form_scheduler_queue.trigger_gear",
                side_effect=trigger_side_effect,
            ) as trigger,
            patch(
                "form_scheduler_app.form_scheduler_queue.JobPoll.wait_for_pipeline",
                side_effect=wait_side_effect,
            ),
            patch.object(project, "read_dataview", return_value=DataviewResponse()),
            patch.object(
                project,
                "get_file_by_id",
                side_effect=lambda file_id: files_by_id.get(file_id),
            ),
        ):
            scheduler.queue_files_for_pipeline(pipeline_configs.pipelines[0])
            scheduler.process_pipeline_queues()
        return trigger

    def _uds_file(self, naccid: str, ptid: str) -> MockFileForQueue:
        return make_json_file(
            uds_forms_json(ptid=ptid),
            name=f"{naccid}_FORMS-VISIT-3F_UDS.json",
            tags=["submission-completed"],
        )

    def _uds_log(self, ptid: str) -> MockFile:
        return make_qc_log(f"{ptid}_2025-03-19_3F_uds_qc-status.log")

    def test_baseline_two_subjects_get_events(
        self,
        proxy: MockFlywheelProxy,
        pipeline_configs: PipelineConfigs,
        capture: MockVisitEventCapture,
    ) -> None:
        """Baseline for the queue tests: two tagged UDS files for different
        subjects each get a pass-qc event."""
        file_a = self._uds_file("NACC100001", "110001")
        file_b = self._uds_file("NACC100002", "110002")
        project = make_project([self._uds_log("110001"), self._uds_log("110002")])

        self._run(
            proxy=proxy,
            project=project,
            pipeline_configs=pipeline_configs,
            capture=capture,
            rows=[
                {"filename": file_a.name, "file_id": "a", "module": "UDS"},
                {"filename": file_b.name, "file_id": "b", "module": "UDS"},
            ],
            files_by_id={"a": file_a, "b": file_b},
        )

        assert sorted(e.ptid for e in capture.logged_events) == ["110001", "110002"]

    def test_gap_queue_selection_uses_the_tag_not_the_qc_log_state(
        self,
        proxy: MockFlywheelProxy,
        pipeline_configs: PipelineConfigs,
        capture: MockVisitEventCapture,
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: a visit whose QC log is PASS
        but whose visit JSON does not carry `submission-completed`. Only `form-
        qc-coordinator` adds that tag (when its own run of the QC checker ends
        PASS). The scheduler selects files with a DataView filtered on the tag
        and never looks at QC logs, so a PASS that was reached any other way
        (manual re-run of form-qc-checker, a log edited by hand, a tag removed
        by `reset_visit_qc_metadata` without a later coordinator pass) is never
        queued and gets no event.

        Pattern: visit with QC log `qc.form-qc-checker.validation.state ==
        "PASS"` and a visit JSON without the `submission-completed` tag
        (tags list shows only `form-qc-checker-PASS`).
        """
        file_a = make_json_file(
            uds_forms_json(),
            name="NACC100001_FORMS-VISIT-3F_UDS.json",
            tags=["form-qc-checker-PASS"],
        )
        project = make_project([self._uds_log("110001")])
        views: List[Any] = []

        scheduler = FormSchedulerQueue(
            proxy=proxy,
            project=project,
            pipeline_configs=pipeline_configs,
            event_capture=capture,
        )

        class EmptyDataview:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self):
                return json.dumps({"data": []}).encode()

        def record_view(view):
            views.append(view)
            return EmptyDataview()

        with patch.object(project, "read_dataview", side_effect=record_view):
            queued = scheduler.queue_files_for_pipeline(pipeline_configs.pipelines[0])
            scheduler.process_pipeline_queues()

        assert queued == 0
        assert "file.tags=submission-completed" in views[0].filter
        assert file_a.tags == ["form-qc-checker-PASS"]
        assert capture.logged_events == []

    def test_gap_acquisition_label_not_in_pipeline_modules(
        self,
        proxy: MockFlywheelProxy,
        pipeline_configs: PipelineConfigs,
        capture: MockVisitEventCapture,
    ) -> None:
        """CHARACTERIZATION OF A GAP (for modules outside the configured list).
        Scenario: the tagged file sits in an acquisition whose label is not in
        the pipeline's `modules` (the checked-in config lists UDS, FTLD, LBD,
        DS, BDS, CLS, MLST, NP). The file is not queued, the tag is not
        removed, and the gear is not triggered. The file is found again on
        every run and never produces an event.

        Pattern: JSON files that keep the `submission-completed` tag
        indefinitely, in an acquisition label outside the module list.
        """
        file_a = make_json_file(
            uds_forms_json(module="B1A"),
            name="NACC100001_FORMS-VISIT-3F_B1A.json",
            tags=["submission-completed"],
        )
        project = make_project([self._uds_log("110001")])

        trigger = self._run(
            proxy=proxy,
            project=project,
            pipeline_configs=pipeline_configs,
            capture=capture,
            rows=[{"filename": file_a.name, "file_id": "a", "module": "B1A"}],
            files_by_id={"a": file_a},
        )

        trigger.assert_not_called()
        assert capture.logged_events == []
        assert file_a.tags == ["submission-completed"]

    def test_gap_dataview_row_without_file_id_or_unresolvable_file(
        self,
        proxy: MockFlywheelProxy,
        pipeline_configs: PipelineConfigs,
        capture: MockVisitEventCapture,
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: the DataView row has no
        `file_id`, or `get_file_by_id` cannot resolve it (file deleted or
        replaced between the query and the lookup). The row is skipped with a
        warning; nothing is triggered and no event is written.

        Pattern: files tagged `submission-completed` that never reach the
        gear log "Triggering form-qc-coordinator on <file>".
        """
        project = make_project([self._uds_log("110001")])

        trigger = self._run(
            proxy=proxy,
            project=project,
            pipeline_configs=pipeline_configs,
            capture=capture,
            rows=[
                {"filename": "x.json", "file_id": None, "module": "UDS"},
                {"filename": "y.json", "file_id": "gone", "module": "UDS"},
            ],
            files_by_id={},
        )

        trigger.assert_not_called()
        assert capture.logged_events == []

    def test_gap_filename_without_subject_prefix_is_dropped_and_untagged(
        self,
        proxy: MockFlywheelProxy,
        pipeline_configs: PipelineConfigs,
        capture: MockVisitEventCapture,
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: for the finalization pipeline
        the subject is the part of the file name before the first underscore. A
        name that starts with an underscore yields an empty subject. The file
        is dropped, its tag is removed and no event is written.

        Pattern: visit JSON whose name does not start with a NACCID
        followed by an underscore.
        """
        file_a = make_json_file(
            uds_forms_json(),
            name="_FORMS-VISIT-3F_UDS.json",
            tags=["submission-completed"],
        )
        project = make_project([make_qc_log("110001_2025-03-19_3F_uds_qc-status.log")])

        trigger = self._run(
            proxy=proxy,
            project=project,
            pipeline_configs=pipeline_configs,
            capture=capture,
            rows=[{"filename": file_a.name, "file_id": "a", "module": "UDS"}],
            files_by_id={"a": file_a},
        )

        trigger.assert_not_called()
        assert capture.logged_events == []
        assert file_a.tags == []

    def test_gap_trigger_failure_mid_batch_loses_tags_and_events(
        self,
        proxy: MockFlywheelProxy,
        pipeline_configs: PipelineConfigs,
        capture: MockVisitEventCapture,
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: a batch holds one file per
        subject. Tags are removed for the whole batch before any gear is
        triggered. If triggering the second file raises (API error, quota), the
        exception leaves the scheduler job. Neither file gets the callback, and
        the second file was never triggered; both have lost the queue tag so a
        later scheduler run does not pick them up.

        Pattern: scheduler job ends in error; QC logs for those packets are
        PASS; the visit JSONs no longer carry `submission-completed`; no
        events for the subjects in that batch.
        """
        file_a = self._uds_file("NACC100001", "110001")
        file_b = self._uds_file("NACC100002", "110002")
        project = make_project([self._uds_log("110001"), self._uds_log("110002")])

        with pytest.raises(RuntimeError, match="trigger failed"):
            self._run(
                proxy=proxy,
                project=project,
                pipeline_configs=pipeline_configs,
                capture=capture,
                rows=[
                    {"filename": file_a.name, "file_id": "a", "module": "UDS"},
                    {"filename": file_b.name, "file_id": "b", "module": "UDS"},
                ],
                files_by_id={"a": file_a, "b": file_b},
                trigger_side_effect=[None, RuntimeError("trigger failed")],
            )

        assert capture.logged_events == []
        assert file_a.tags == []
        assert file_b.tags == []

    def test_gap_job_wait_failure_after_trigger_loses_events(
        self,
        proxy: MockFlywheelProxy,
        pipeline_configs: PipelineConfigs,
        capture: MockVisitEventCapture,
    ) -> None:
        """CHARACTERIZATION OF A GAP. Scenario: the gears were triggered, then
        `wait_for_pipeline` raises (API error while polling, gear job timeout
        of the scheduler itself). The callback is after the wait, so no events
        are written for the batch, and the tags are already gone.

        Pattern: as for the trigger failure; a scheduler job that ended in
        error or was cancelled while form-qc-coordinator jobs it started
        completed.
        """
        file_a = self._uds_file("NACC100001", "110001")
        project = make_project([self._uds_log("110001")])

        with pytest.raises(RuntimeError, match="poll failed"):
            self._run(
                proxy=proxy,
                project=project,
                pipeline_configs=pipeline_configs,
                capture=capture,
                rows=[{"filename": file_a.name, "file_id": "a", "module": "UDS"}],
                files_by_id={"a": file_a},
                # first call is the pre-module wait, second follows the trigger
                wait_side_effect=[None, RuntimeError("poll failed")],
            )

        assert capture.logged_events == []
        assert file_a.tags == []

    def test_ruled_out_callback_runs_even_if_trigger_returned_no_job(
        self,
        proxy: MockFlywheelProxy,
        pipeline_configs: PipelineConfigs,
        capture: MockVisitEventCapture,
    ) -> None:
        """RULED OUT.

        Scenario: `trigger_gear` returns no job id (trigger
        refused). The callback still runs and reads the QC log, which is
        already PASS, so the event is emitted. The scheduler does not depend
        on the coordinator job's outcome.
        """
        file_a = self._uds_file("NACC100001", "110001")
        project = make_project([self._uds_log("110001")])

        self._run(
            proxy=proxy,
            project=project,
            pipeline_configs=pipeline_configs,
            capture=capture,
            rows=[{"filename": file_a.name, "file_id": "a", "module": "UDS"}],
            files_by_id={"a": file_a},
            trigger_side_effect=[None],
        )

        assert len(capture.logged_events) == 1

    def test_ruled_out_failure_for_one_file_does_not_stop_the_batch(
        self,
        proxy: MockFlywheelProxy,
        pipeline_configs: PipelineConfigs,
    ) -> None:
        """RULED OUT.

        Scenario: event capture raises for the first file of a
        batch. `capture_qc_event` and `_capture_pipeline_events` swallow the
        error and the second file still gets its event.
        """

        class FailFirstCapture(MockVisitEventCapture):
            def __init__(self) -> None:
                super().__init__()
                self.failed_once = False

            def capture_event(self, event: VisitEvent) -> None:
                if not self.failed_once:
                    self.failed_once = True
                    raise RuntimeError("first write fails")
                super().capture_event(event)

        failing_first = FailFirstCapture()
        file_a = self._uds_file("NACC100001", "110001")
        file_b = self._uds_file("NACC100002", "110002")
        project = make_project([self._uds_log("110001"), self._uds_log("110002")])

        self._run(
            proxy=proxy,
            project=project,
            pipeline_configs=pipeline_configs,
            capture=failing_first,
            rows=[
                {"filename": file_a.name, "file_id": "a", "module": "UDS"},
                {"filename": file_b.name, "file_id": "b", "module": "UDS"},
            ],
            files_by_id={"a": file_a, "b": file_b},
        )

        assert len(failing_first.logged_events) == 1

    def test_ruled_out_same_subject_files_are_processed_in_separate_rounds(
        self,
        proxy: MockFlywheelProxy,
        pipeline_configs: PipelineConfigs,
        capture: MockVisitEventCapture,
    ) -> None:
        """RULED OUT.

        Scenario: two tagged visits of the same subject. One
        file per subject is processed per round; both rounds run the
        callback, so both visits get events.
        """
        file_1 = make_json_file(
            uds_forms_json(visitnum="1", visitdate="2025-01-10"),
            name="NACC100001_FORMS-VISIT-1_UDS.json",
            tags=["submission-completed"],
        )
        file_2 = make_json_file(
            uds_forms_json(visitnum="2", visitdate="2025-02-10"),
            name="NACC100001_FORMS-VISIT-2_UDS.json",
            tags=["submission-completed"],
        )
        project = make_project(
            [
                make_qc_log("110001_2025-01-10_1_uds_qc-status.log"),
                make_qc_log("110001_2025-02-10_2_uds_qc-status.log"),
            ]
        )

        self._run(
            proxy=proxy,
            project=project,
            pipeline_configs=pipeline_configs,
            capture=capture,
            rows=[
                {"filename": file_1.name, "file_id": "1", "module": "UDS"},
                {"filename": file_2.name, "file_id": "2", "module": "UDS"},
            ],
            files_by_id={"1": file_1, "2": file_2},
        )

        assert sorted(e.visit_date for e in capture.logged_events) == [
            "2025-01-10",
            "2025-02-10",
        ]
