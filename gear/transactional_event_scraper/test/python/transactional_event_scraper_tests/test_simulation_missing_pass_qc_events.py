"""Simulation of scraper-path scenarios that leave a packet whose QC log shows
PASS without a pass-QC event (issue #564, related #545).

These tests run the real `EventScraper`, `SubmitEventProcessor`,
`QCEventProcessor`, `EventGenerator` and `VisitEventCapture` against mocked
Flywheel project files and a recording S3 bucket. Each test is one scenario.
The docstring gives the scenario and the data pattern that would show it in
real data.

Naming convention for tests:

- `test_gap_*`: CHARACTERIZATION OF A GAP. The test asserts the behavior of
  the current code, which is that no pass-qc event is written for a packet
  that (as far as the scenario goes) passed QC. These are not regression
  tests. If production code is changed to close a gap, the test is expected
  to change.
- `test_ruled_out_*`: the scenario was considered and the current code does
  emit an event. These tests guard the conclusion that the scenario does not
  explain missing events. Tests that were `test_gap_*` before PR 565 and are
  now `test_ruled_out_*` name PR 565 in the docstring.
- `test_baseline_*`: the harness emits the expected events when nothing is
  wrong.
- `test_interaction_*`: how scraper-written events relate to events already in
  the bucket (live events, earlier scraper runs).

Scraper facts the scenarios rely on:

- Phase 1 reads QC logs (`*qc-status.log`, project files), applies the date
  filter to the submission time of the log, and stores one submit event per
  match key (ptid, visit date, module). The submission time comes from a
  strategy (PR 565): the `created` time of the current version by default, or
  the earlier of the first version and the current version `created` when the
  gear option `use_first_version_time` is true.
- Phase 2 reads form JSON files (acquisition files) and finds the QC log by
  name. When a submit event with the same match key exists in the Phase 1
  collection, the submit event is enriched and written, and a PASS packet gets
  a pass-qc event dated at the log `modified` time.
- PR 565 fill: when no submit event matches and the status is PASS, a pass-qc
  event is written, dated at `info.validated-timestamp` of the JSON file. The
  fill is skipped when the timestamp is missing or unparsable, or when a date
  filter is set and the submission time of the QC log (found by the JSON's
  name) is outside it. The fill needs a QC log found by name and a PASS
  status, so scenarios that stop Phase 2 before the match (log not found,
  status not parsable, no `forms.json`) are not affected. The fill writes no
  submit event.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from unittest.mock import Mock

import pytest
from flywheel.models.file_entry import FileEntry
from flywheel.rest import ApiException

from configs.ingest_configs import FormProjectConfigs
from event_capture.event_capture import VisitEventCapture
from event_capture.event_generator import EventGenerator, create_visit_event
from event_capture.models import DateRange, QCEventData
from event_capture.submission_time import (
    FirstVersionTime,
    SubmissionTimeStrategy,
    log_created_time,
)
from event_capture.visit_events import (
    ACTION_NOT_PASS_QC,
    ACTION_PASS_QC,
    ACTION_SUBMIT,
)
from flywheel_adaptor.flywheel_proxy import ProjectError
from nacc_common.data_identification import DataIdentification
from test_mocks.mock_configs import uds_ingest_configs
from test_mocks.mock_flywheel import (
    MockFile,
    MockFileVersion,
    MockFlywheelProxy,
    MockProjectAdaptor,
)
from transactional_event_scraper_app.event_scraper import EventScraper

UTC = timezone.utc

# `info.validated-timestamp` of the default JSON file. It differs from the
# default QC log `modified` time (12:05:00) so keys show which one dated an
# event.
VALIDATED = "2026-03-10 12:04:58"


class RecordingBucket:
    """Recording stand-in for the S3 bucket: later writes to a key replace
    earlier ones, as in S3."""

    def __init__(self) -> None:
        self.objects: Dict[str, str] = {}
        self.writes: List[str] = []

    def put_file_object(self, *, filename: str, contents: str) -> None:
        self.objects[filename] = contents
        self.writes.append(filename)

    def keys_for(self, action: str) -> List[str]:
        return sorted(key for key in self.objects if f"/log-{action}-" in key)


class ScraperProject(MockProjectAdaptor):
    """Mock project that separates project files (QC logs) from acquisition
    files (form JSON), and can fail `get_file` or ADCID lookups."""

    def __init__(
        self,
        label: str = "ingest-form-adrc",
        get_file_error: Optional[Exception] = None,
        has_adcid: bool = True,
    ) -> None:
        super().__init__(label=label, group="test-center")
        self._get_file_error = get_file_error
        self._has_adcid = has_adcid

    def get_pipeline_adcid(self) -> int:
        if not self._has_adcid:
            raise ProjectError("Project test-center/ingest-form-adrc has no ADCID")
        return 123

    def get_file(self, name: str) -> Optional[FileEntry]:
        if self._get_file_error:
            raise self._get_file_error
        return super().get_file(name)

    def get_matching_files(self, query: str) -> List[FileEntry]:
        if "parent_ref.type=project" in query:
            return [file for file in self.files if file.name.endswith("qc-status.log")]
        if "parent_ref.type=acquisition" in query:
            return [file for file in self.files if file.name.endswith(".json")]
        return self.files


def qc_info(
    *states: str, other_gears: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    """Builds the `info.qc` object; the first state is the form-qc-checker."""
    gears = {"form-qc-checker": states[0] if states else "PASS"}
    gears.update(other_gears or {})
    return {
        "qc": {
            gear: {"validation": {"state": state, "data": []}}
            for gear, state in gears.items()
        }
    }


def make_log(
    ptid: str = "110001",
    date: str = "2026-03-10",
    module: str = "UDS",
    visitnum: Optional[str] = "1",
    name: Optional[str] = None,
    visit_info: bool = True,
    status: str = "PASS",
    other_gears: Optional[Dict[str, str]] = None,
    file_id: str = "",
    created: datetime = datetime(2026, 3, 10, 12, 0, 0, tzinfo=UTC),
    modified: datetime = datetime(2026, 3, 10, 12, 5, 0, tzinfo=UTC),
    info_date: Optional[str] = None,
    raw_info: Optional[Dict[str, Any]] = None,
) -> MockFile:
    """Builds a QC status log named like the live code names it."""
    if name is None:
        middle = f"_{visitnum}" if visitnum else ""
        name = f"{ptid}_{date}{middle}_{module.lower()}_qc-status.log"
    info = (
        raw_info if raw_info is not None else qc_info(status, other_gears=other_gears)
    )
    if raw_info is None and visit_info:
        info["visit"] = {
            "ptid": ptid,
            "date": info_date or date,
            "module": module,
            "visitnum": visitnum,
        }
    return MockFile(
        name=name, info=info, file_id=file_id, created=created, modified=modified
    )


def make_json(
    ptid: str = "110001",
    date: str = "2026-03-10",
    module: str = "UDS",
    visitnum: Optional[str] = "1",
    packet: str = "I",
    date_field: str = "visitdate",
    extra_forms: Optional[Dict[str, Any]] = None,
    no_forms: bool = False,
    name: Optional[str] = None,
    validated: Optional[str] = VALIDATED,
) -> MockFile:
    """Builds a visit JSON file with `info.forms.json`.

    `validated` is the `info.validated-timestamp` value. `None` leaves
    the key out.
    """
    forms: Dict[str, Any] = {
        "ptid": ptid,
        "module": module.lower(),
        "packet": packet,
        date_field: date,
    }
    if visitnum:
        forms["visitnum"] = visitnum
    forms.update(extra_forms or {})
    info: Dict[str, Any] = {} if no_forms else {"forms": {"json": forms}}
    if validated is not None:
        info["validated-timestamp"] = validated
    return MockFile(
        name=name or f"{ptid}_{date}_{module.lower()}_{visitnum or 'x'}.json",
        info=info,
    )


def project_with(*files: MockFile, **kwargs: Any) -> ScraperProject:
    project = ScraperProject(**kwargs)
    for file in files:
        project.add_file(file)
    return project


def run_scraper(
    project: ScraperProject,
    bucket: Optional[RecordingBucket] = None,
    date_filter: Optional[DateRange] = None,
    form_configs: Optional[FormProjectConfigs] = None,
    capture: Optional[VisitEventCapture] = None,
    submission_time: SubmissionTimeStrategy = log_created_time,
) -> RecordingBucket:
    """Runs a full scrape and returns the bucket that recorded the events."""
    bucket = bucket if bucket is not None else RecordingBucket()
    if capture is None:
        capture = VisitEventCapture(
            s3_bucket=bucket,  # type: ignore[arg-type]
            environment="prod",
        )
    EventScraper(
        project,
        event_capture=capture,
        date_filter=date_filter,
        form_configs=form_configs,
        submission_time=submission_time,
    ).scrape_events()
    return bucket


def first_version_time(file_id: str, *created_times: datetime) -> FirstVersionTime:
    """Builds the `use_first_version_time` strategy for one log file whose
    version history has the given `created` times, oldest first."""
    proxy = MockFlywheelProxy()
    proxy.add_file_versions(
        file_id,
        [
            MockFileVersion(version=number, created=created)
            for number, created in enumerate(created_times, start=1)
        ],
    )
    return FirstVersionTime(proxy)


def np_configs() -> FormProjectConfigs:
    """Form configs naming `npformdate` as the NP date field."""
    return FormProjectConfigs(
        primary_key="ptid",
        accepted_modules=["NP"],
        module_configs={
            "NP": uds_ingest_configs().model_copy(update={"date_field": "npformdate"})
        },
    )


@pytest.fixture
def bucket() -> RecordingBucket:
    return RecordingBucket()


# -- baseline ---------------------------------------------------------------


def test_baseline_pass_log_and_json_emit_submit_and_pass_events(bucket):
    """Baseline: a PASS log with its JSON gives a submit and a pass-qc event.

    The pass-qc key carries the QC log `modified` time, not the
    `validated-timestamp`.
    """
    project = project_with(make_log(), make_json())

    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_SUBMIT)) == 1
    assert bucket.keys_for(ACTION_PASS_QC) == [
        "prod/log-pass-qc-20260310-120500-123-ingest-form-adrc-110001-2026-03-10.json"
    ]


# -- date filter and checkpoints (#545) --------------------------------------


def test_gap_log_created_before_start_date_gets_no_pass_event(bucket):
    """Scenario: `start_date` is set and the QC log was created before it.

    Branch: `SubmitEventProcessor._process_log_file` skips the log on
    `created`, so no submit event enters the collection. Phase 2 has no date
    filter and finds the JSON and the PASS log, and the match fails
    ("Unmatched QC event"). Since PR 565 the fill then runs, but it applies
    the same window to the log submission time and skips the packet, so
    nothing is written. The JSON has a `validated-timestamp`, so the window
    is the only reason for the skip.

    Data pattern: PASS log with `created` before the scraper job's
    `start_date` and no pass-qc (and no submit) event from the scraper.
    Scraper job log has "Unmatched QC event (no corresponding submit event)".
    Still a gap after PR 565 with the default `use_first_version_time`.
    """
    project = project_with(
        make_log(created=datetime(2026, 3, 10, 12, 0, tzinfo=UTC)), make_json()
    )
    window = DateRange(start_date=datetime(2026, 4, 1, tzinfo=UTC))

    run_scraper(project, bucket, date_filter=window)

    assert bucket.objects == {}


def test_gap_log_created_after_end_date_gets_no_pass_event(bucket):
    """Scenario: `end_date` is set and the QC log was created after it.

    Same branch as the `start_date` case, including the fill skip from PR 565
    (the fill applies the same window).

    Data pattern: PASS log with `created` after the job's `end_date` (for
    example a re-uploaded packet whose log was recreated later). Still a gap
    after PR 565 with the default `use_first_version_time`; see the
    `first_version` tests for the option that changes the window.
    """
    project = project_with(
        make_log(created=datetime(2026, 5, 2, 9, 0, tzinfo=UTC)), make_json()
    )
    window = DateRange(end_date=datetime(2026, 4, 30, 23, 59, 59, tzinfo=UTC))

    run_scraper(project, bucket, date_filter=window)

    assert bucket.objects == {}


def test_gap_log_created_before_window_but_passed_inside_window(bucket):
    """Scenario: the log was created before `start_date`, but it was modified
    (QC reached PASS) inside the window.

    The filter looks at `created` only. A packet whose log is old but whose
    PASS happened later is never revisited. This is the #545 concern from the
    other side: dating by the log creation instead of the latest QC change.

    The fill from PR 565 dates a pass-qc event at `validated-timestamp`, but it
    applies the window to the log submission time, so it skips this packet.

    Data pattern: QC log `created` before the window, `modified` (and
    `validated-timestamp`) inside the window. Still a gap after PR 565, with
    either value of `use_first_version_time` (the first version is not later
    than `created`).
    """
    log = make_log(
        created=datetime(2026, 2, 1, 9, 0, tzinfo=UTC),
        modified=datetime(2026, 4, 15, 9, 0, tzinfo=UTC),
    )
    project = project_with(log, make_json())
    window = DateRange(
        start_date=datetime(2026, 4, 1, tzinfo=UTC),
        end_date=datetime(2026, 4, 30, 23, 59, 59, tzinfo=UTC),
    )

    run_scraper(project, bucket, date_filter=window)

    assert bucket.objects == {}


def test_ruled_out_log_created_in_window_passed_after_window(bucket):
    """Scenario: the log was created inside the window and modified (PASS)
    after the window.

    The event is emitted, dated with the later `modified` time. The window
    does not hide the packet, but the event date is outside the window.
    """
    log = make_log(
        created=datetime(2026, 4, 10, 9, 0, tzinfo=UTC),
        modified=datetime(2026, 6, 1, 9, 0, tzinfo=UTC),
    )
    project = project_with(log, make_json())
    window = DateRange(
        start_date=datetime(2026, 4, 1, tzinfo=UTC),
        end_date=datetime(2026, 4, 30, 23, 59, 59, tzinfo=UTC),
    )

    run_scraper(project, bucket, date_filter=window)

    assert bucket.keys_for(ACTION_PASS_QC) == [
        "prod/log-pass-qc-20260601-090000-123-ingest-form-adrc-110001-2026-03-10.json"
    ]


def test_gap_dry_run_scrape_writes_nothing(bucket):
    """Scenario: the scraper is run per project and the project was never
    scraped, or the scrape was a dry run.

    Nothing is emitted for any packet in the project. Whether the gear ran on
    each center's form project, and with which config, cannot be read from
    the repository.

    Data pattern: no scraper (`gear_name` = `transactional-event-scraper`)
    events at all for a center's form project, and no gear job for it.
    """
    project = project_with(make_log(), make_json())

    EventScraper(project, event_capture=None, dry_run=True).scrape_events()

    assert bucket.objects == {}


# -- QC status ---------------------------------------------------------------


@pytest.mark.parametrize("status", ["FAIL", "IN REVIEW"])
def test_gap_status_not_pass_emits_submit_only(bucket, status):
    """Scenario: the log status is FAIL or IN REVIEW at scrape time (for
    example the visit failed after a resubmission that reused the log name).

    The enriched submit event is written. No pass-qc event and no not-pass-qc
    event (the scraper never writes not-pass-qc, although
    `EventGenerator.create_qc_event` can build one).

    Data pattern: current QC log status not PASS. A resubmission overwrote
    an earlier PASS (version history shows PASS before FAIL).
    """
    project = project_with(make_log(status=status), make_json())

    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_SUBMIT)) == 1
    assert bucket.keys_for(ACTION_PASS_QC) == []
    assert bucket.keys_for(ACTION_NOT_PASS_QC) == []


def test_gap_other_gear_entry_not_pass_blocks_event(bucket):
    """Scenario (live-path A1): `form-qc-checker` is PASS but another gear
    entry in the same log (for example `form-qc-coordinator`) is FAIL.

    The scraper uses the same aggregate rule as the live path
    (`FileQCModel.get_file_status`, every entry must be PASS), so it does not
    cover a packet the live path skipped for this reason.

    Data pattern: `info.qc["form-qc-checker"].validation.state == PASS` and
    another entry with a state other than PASS.
    """
    log = make_log(other_gears={"form-qc-coordinator": "FAIL"})
    project = project_with(log, make_json())

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == []


def test_ruled_out_log_without_qc_info_counts_as_pass(bucket):
    """Scenario: the log has no `info.qc` at all.

    The aggregate over no gear entries is PASS, so the scraper emits a
    pass-qc event. This is an extra event, not a missing one. It also means a
    log reset by a resubmission (live path A2) can look PASS to the scraper.
    """
    log = make_log(
        raw_info={
            "visit": {
                "ptid": "110001",
                "date": "2026-03-10",
                "module": "UDS",
                "visitnum": "1",
            }
        }
    )
    project = project_with(log, make_json())

    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 1


def test_gap_invalid_state_value_drops_pass_event(bucket):
    """Scenario (live-path A5): a gear state outside PASS/FAIL/IN REVIEW.

    `FileQCModel.create` raises `ValidationError`; `process_json_files` logs
    "Error processing" and goes on. The submit event stays unmatched and is
    pushed unenriched in Phase 3. No pass-qc event.

    Data pattern: QC log with a state value such as `pass`; unenriched submit
    event (no packet) from the scraper.
    """
    log = make_log(raw_info=qc_info("pass"))
    log.info["visit"] = {"ptid": "110001", "date": "2026-03-10", "module": "UDS"}
    project = project_with(log, make_json())

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == []
    assert len(bucket.keys_for(ACTION_SUBMIT)) == 1


def test_gap_qc_event_dropped_without_completion_timestamp():
    """Scenario: a PASS QC event with no completion timestamp.

    `EventGenerator.create_qc_event` returns None. In the scraper path the
    timestamp is the log `modified` time, which Flywheel always sets, and
    `QCEventData` requires it, so this branch is not reachable from real
    files. The test uses `model_construct` to show the generator branch only.
    """
    generator = EventGenerator(project_with())
    data = QCEventData.model_construct(
        visit_metadata=DataIdentification.from_visit_metadata(
            ptid="110001", date="2026-03-10", module="UDS"
        ),
        qc_status="PASS",
        qc_completion_timestamp=None,  # type: ignore[arg-type]
    )

    assert generator.create_qc_event(data) is None


# -- QC log discovery and name matching ---------------------------------------


def test_gap_log_name_has_visitnum_but_json_has_none(bucket):
    """Scenario (live-path A8): the log name carries a visit number but the
    JSON has no `visitnum`.

    The JSON side builds both the current and the legacy name without a
    visit number, so `get_file` finds nothing ("No QC status log found").
    Phase 1 still saw the log, so a submit event is pushed unenriched.

    Data pattern: log `{ptid}_{date}_{n}_{module}_qc-status.log` and a JSON
    without `visitnum` in `forms.json`; unenriched submit event, no pass-qc.
    """
    project = project_with(
        make_log(module="NP", visitnum="1"),
        make_json(module="NP", visitnum=None),
    )

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == []
    assert len(bucket.keys_for(ACTION_SUBMIT)) == 1


def test_gap_visitnum_spelled_differently_in_log_name_and_json(bucket):
    """Scenario (live-path A7): visitnum `01` in the log name, `1` in
    forms.json (or the reverse).

    The lookup is an exact name match. Neither the current nor the legacy name
    exists, so no pass-qc event is written. The submit event is unenriched.

    Data pattern: log name visitnum differs in formatting from
    `forms.json.visitnum`.
    """
    project = project_with(make_log(visitnum="01"), make_json(visitnum="1"))

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == []


def test_ruled_out_legacy_log_name_without_visitnum(bucket):
    """Scenario: old log named without a visit number while the JSON has one.

    The legacy-name fallback finds it. A submit event comes from the log
    (filename or `info.visit`) and a pass-qc event is written. The submit
    event is enriched with the JSON's visit number.
    """
    log = make_log(visitnum=None, name="110001_2026-03-10_uds_qc-status.log")
    project = project_with(log, make_json(visitnum="1"))

    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 1


def test_ruled_out_log_without_visit_info_uses_filename(bucket):
    """Scenario: log has no `info.visit` (older file).

    Phase 1 parses the file name (including a visit number segment) and the
    submit event matches. The pass-qc event is written.
    """
    project = project_with(make_log(visit_info=False), make_json())

    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 1


def test_gap_get_file_api_error_is_treated_as_missing_log(bucket):
    """Scenario (live-path A10, scraper variant): a transient `ApiException`
    from `get_file`.

    `_find_qc_status_for_visit` catches `ApiException` and treats it as "log
    not found" for both names. Nothing is retried. Submit is pushed
    unenriched, no pass-qc.

    Data pattern: PASS logs that exist but "No QC status log found" in the
    scraper job log, clustered in time.
    """
    project = project_with(
        make_log(),
        make_json(),
        get_file_error=ApiException(status=503, reason="Unavailable"),
    )

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == []
    assert len(bucket.keys_for(ACTION_SUBMIT)) == 1


def test_gap_get_file_other_error_skips_json_file(bucket):
    """Scenario: a non-API error (for example a connection error) from
    `get_file`.

    The exception is not caught in `_find_qc_status_for_visit`, so it reaches
    `process_json_files`, which logs "Error processing" and continues with the
    next file. No pass-qc, unenriched submit.

    Data pattern: "Error processing <file>.json" in the scraper job log.
    """
    project = project_with(
        make_log(), make_json(), get_file_error=ConnectionError("reset")
    )

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == []
    assert len(bucket.keys_for(ACTION_SUBMIT)) == 1


# -- matching on (ptid, date, module) ----------------------------------------


def test_ruled_out_log_visit_date_differs_from_json_date_since_pr_565(bucket):
    """Scenario: `info.visit.date` in the log differs from the JSON visit
    date, while the log name matches the JSON date (so the JSON still finds
    the log). Before PR 565 this was `test_gap_log_visit_date_differs_from_json_date`.

    Phase 1 builds the submit key from `info.visit` (the old date), Phase 2
    builds the key from forms.json. The keys differ, so the QC event is
    unmatched ("Unmatched QC event" is still logged). The PR 565 fill writes
    a pass-qc event dated at `validated-timestamp`. The submit event stays
    unenriched under the log's date, and nothing is written for the visit's
    own date except the pass-qc event.

    Data pattern: pass-qc object with the JSON visit date and a timestamp
    equal to `validated-timestamp`, and an unenriched submit object (no
    packet) under the log's date. NP is a candidate if the log was written
    with `visitdate` and the JSON uses `npformdate`.
    """
    log = make_log(info_date="2026-03-09")
    project = project_with(log, make_json())

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == [
        "prod/log-pass-qc-20260310-120458-123-ingest-form-adrc-110001-2026-03-10.json"
    ]
    assert bucket.keys_for(ACTION_SUBMIT) == [
        "prod/log-submit-20260310-120000-123-ingest-form-adrc-110001-2026-03-09.json"
    ]


def test_ruled_out_two_visits_same_ptid_date_module_since_pr_565(bucket):
    """Scenario: two logs with the same ptid, visit date and module but
    different visit numbers (for example a visit resubmitted under a corrected
    visit number). Before PR 565 this was
    `test_gap_two_visits_same_ptid_date_module_share_one_submit_slot`.

    `UnmatchedSubmitEvents` is keyed by (ptid, date, module), so the second
    submit event replaces the first. Of the two JSON files only one finds a
    submit event. With PR 565 the other is filled, so both PASS packets get a
    pass-qc event: the matched one dated at the log `modified` time, the
    other at its `validated-timestamp`. A submit event is still written for
    one of the two visits only.

    Data pattern: same ptid, visit date and module, two PASS logs with
    different visitnum in the name; two pass-qc objects, one submit object.
    """
    project = project_with(
        make_log(visitnum="1"),
        make_log(visitnum="2"),
        make_json(visitnum="1", name="visit1.json"),
        make_json(visitnum="2", name="visit2.json"),
    )

    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 2
    assert len(bucket.keys_for(ACTION_SUBMIT)) == 1


def test_gap_shared_submit_slot_fill_key_equals_matched_pass_key(bucket):
    """Scenario: the shared submit slot of two visits (same ptid, date,
    module), and the `validated-timestamp` of the unmatched packet falls in
    the same second as the log `modified` time of the matched packet.

    The pass-qc key has no visitnum or packet, so the fill object replaces the
    matched object. One pass-qc object stands for two PASS packets.

    Data pattern: same ptid, visit date and module, two PASS logs, one
    pass-qc object whose timestamp equals both the `modified` second of one
    log and the `validated-timestamp` second of the other packet.
    """
    project = project_with(
        make_log(visitnum="1"),
        make_log(visitnum="2"),
        make_json(visitnum="1", name="visit1.json"),
        make_json(visitnum="2", name="visit2.json", validated="2026-03-10 12:05:00"),
    )

    run_scraper(project, bucket)

    assert len(bucket.writes) > len(bucket.objects)
    assert len(bucket.keys_for(ACTION_PASS_QC)) == 1


def test_ruled_out_two_json_files_same_visit_since_pr_565(bucket):
    """Scenario: two JSON files (for example two packets or acquisitions) for
    one visit and one log. Before PR 565 this was
    `test_ruled_out_two_json_files_same_visit_give_one_pass_event`.

    The first match consumes the submit event. The second is reported as
    unmatched, and the PR 565 fill writes a pass-qc event for it dated at its
    `validated-timestamp`. The visit has two pass-qc objects when the two
    seconds differ (the matched one carries the log `modified` time). This is
    an extra event rather than a missing one.

    Data pattern: two pass-qc objects for one ptid and visit date, one with
    the log `modified` time and one with the second JSON's
    `validated-timestamp`.
    """
    project = project_with(
        make_log(),
        make_json(name="a.json"),
        make_json(packet="F", name="b.json"),
    )

    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 2


# -- JSON content and date fields -------------------------------------------


def test_gap_json_without_forms_metadata(bucket):
    """Scenario (live-path A11): the JSON has no `info.forms.json`.

    Phase 2 skips it. The submit event is pushed unenriched. No pass-qc.

    Data pattern: visit JSON without `info.forms.json`.
    """
    project = project_with(make_log(), make_json(no_forms=True))

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == []
    assert len(bucket.keys_for(ACTION_SUBMIT)) == 1


def test_gap_np_with_both_date_fields_and_no_configs(bucket):
    """Scenario (live-path A12): NP JSON has `visitdate` and a different
    `npformdate`, and the scraper has no `form_configs_file`.

    Auto-detection takes `visitdate` first, so the JSON date is not the NP
    form date and the log name built from it does not exist. No pass-qc.

    Data pattern: NP forms.json with a non-empty `visitdate` differing from
    `npformdate`; scraper job without `form_configs_file`.
    """
    log = make_log(date="2026-03-10", module="NP", visitnum=None)
    json_file = make_json(
        date="2026-03-10",
        module="NP",
        visitnum=None,
        date_field="npformdate",
        extra_forms={"visitdate": "2026-03-12"},
    )
    project = project_with(log, json_file)

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == []


def test_ruled_out_np_with_both_date_fields_and_configs(bucket):
    """Scenario: same NP record with `form_configs_file` naming `npformdate`.

    The configured date field is used and the pass-qc event is written.
    """
    log = make_log(date="2026-03-10", module="NP", visitnum=None)
    json_file = make_json(
        date="2026-03-10",
        module="NP",
        visitnum=None,
        date_field="npformdate",
        extra_forms={"visitdate": "2026-03-12"},
    )
    project = project_with(log, json_file)

    run_scraper(project, bucket, form_configs=np_configs())

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 1


def test_ruled_out_np_npformdate_only(bucket):
    """Scenario: NP record with `npformdate` only, no configs.

    Auto-detection finds `npformdate`; the pass-qc event is written.
    """
    log = make_log(module="NP", visitnum=None)
    json_file = make_json(module="NP", visitnum=None, date_field="npformdate")
    project = project_with(log, json_file)

    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 1


# -- project label and ADCID --------------------------------------------------


def test_gap_project_label_without_datatype_drops_all_events(bucket):
    """Scenario (live-path A20, scraper variant): the project label has no
    datatype.

    `EventGenerator` caches the label at construction. With no usable label
    every `_create_event` call returns None silently (only the constructor
    logs a warning), so neither submit nor pass-qc events exist for any
    packet in the project.

    Data pattern: all packets of one project missing; project label not of
    the form `{stage}-{datatype}[-{study}]`.
    """
    project = project_with(make_log(), make_json(), label="ingest")

    run_scraper(project, bucket)

    assert bucket.objects == {}


def test_gap_project_without_adcid_writes_events_with_none_in_key(bucket):
    """Scenario (live-path A21, scraper variant): the project has neither
    `pipeline_adcid` nor `adcid`.

    The scraper's `EventGenerator` logs the `ProjectError` and goes on with
    adcid None, unlike `create_visit_event`, which raises. This test records
    what the scraper writes in that case: events are still written, with
    `None` in the ADCID position of the key. They exist but would not match a
    consumer looking up the center's ADCID.

    Data pattern: scraper S3 object keys with `-None-` in the ADCID position
    for a project whose `info` lacks both ADCID keys.
    """
    project = project_with(make_log(), make_json(), has_adcid=False)

    run_scraper(project, bucket)

    pass_keys = bucket.keys_for(ACTION_PASS_QC)
    assert pass_keys == [
        "prod/log-pass-qc-20260310-120500-None-ingest-form-adrc-110001-2026-03-10.json"
    ]


# -- error handling and S3 ----------------------------------------------------


def test_gap_s3_failure_on_submit_push_loses_pass_event(bucket):
    """Scenario (live-path A22, scraper variant): `capture_event` fails for the
    enriched submit event.

    The submit event is already removed from the collection. The exception
    propagates out of `_process_json_file` before the pass-qc event is built,
    so both events are lost for the packet. Neither is retried in the same
    run; `capture_event` retries 3 times inside.

    Data pattern: "Error processing <file>.json" and "failed after 3
    retries" in the scraper job log; both submit and pass-qc events missing
    for the packet.
    """
    capture = Mock(spec=VisitEventCapture)
    capture.capture_event.side_effect = RuntimeError("S3 down")
    project = project_with(make_log(), make_json())

    EventScraper(project, event_capture=capture).scrape_events()

    actions = [call.args[0].action for call in capture.capture_event.call_args_list]
    assert ACTION_PASS_QC not in actions


def test_gap_s3_failure_on_pass_push_keeps_submit_event():
    """Scenario: `capture_event` fails only for the pass-qc event.

    The enriched submit event is written, the pass-qc event is not, and the
    scraper goes on.

    Data pattern: submit event with packet present, no pass-qc event.
    """
    written: List[str] = []
    capture = Mock(spec=VisitEventCapture)

    def fail_for_pass(event):
        if event.action == ACTION_PASS_QC:
            raise RuntimeError("S3 down")
        written.append(event.action)

    capture.capture_event.side_effect = fail_for_pass
    project = project_with(make_log(), make_json())

    EventScraper(project, event_capture=capture).scrape_events()

    assert written == [ACTION_SUBMIT]


def test_ruled_out_one_bad_log_does_not_stop_other_packets(bucket):
    """Scenario: one log raises during Phase 1 (a naive `created` compared
    with an aware filter bound raises `TypeError`).

    The error is logged and the next log is processed, so the other packet
    still gets its pass-qc event.
    """
    bad = make_log(
        ptid="110002",
        created=datetime(2026, 3, 10, 12, 0, 0),  # naive: comparison raises
    )
    good = make_log(ptid="110003")
    project = project_with(
        bad, good, make_json(ptid="110002"), make_json(ptid="110003")
    )
    window = DateRange(start_date=datetime(2026, 1, 1, tzinfo=UTC))

    run_scraper(project, bucket, date_filter=window)

    keys = bucket.keys_for(ACTION_PASS_QC)
    assert len(keys) == 1
    assert "110003" in keys[0]


# -- interaction with live events and earlier runs ----------------------------


def test_interaction_scraper_adds_second_pass_event_when_seconds_differ(bucket):
    """Scenario: a live pass-qc event exists and the scraper runs later.

    The live event is stamped with `validated-timestamp`, the scraper event
    with the log `modified` time. The key includes the timestamp to the
    second, so unless the two agree to the second the bucket gets two
    pass-qc objects for one visit. The scraper does not look at existing
    events. This is the matched path; the PR 565 fill dates its event at
    `validated-timestamp` too (see the `test_interaction_fill_*` tests).

    Data pattern: two pass-qc objects for the same ptid and visit date
    with different timestamps in the key; one with `gear_name` =
    `form-scheduler`, one with `transactional-event-scraper`.
    """
    live_event = create_visit_event(
        action=ACTION_PASS_QC,
        visit_metadata=DataIdentification.from_visit_metadata(
            ptid="110001", date="2026-03-10", module="UDS", visitnum="1", packet="I"
        ),
        project=project_with(),
        completion_time=datetime(2026, 3, 10, 12, 4, 58, tzinfo=UTC),
        gear_name="form-scheduler",
    )
    assert live_event is not None
    capture = VisitEventCapture(s3_bucket=bucket, environment="prod")  # type: ignore[arg-type]
    capture.capture_event(live_event)

    run_scraper(project_with(make_log(), make_json()), bucket)

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 2


def test_interaction_scraper_overwrites_live_event_in_same_second(bucket):
    """Scenario: live `validated-timestamp` and scraper `modified` fall in the
    same second.

    The key is identical, so the scraper object replaces the live object
    (the later write wins). The visit still has one event, but `gear_name`
    changes to `transactional-event-scraper` and the live body (including
    anything the live path set) is gone.

    Data pattern: a pass-qc object with `gear_name` =
    `transactional-event-scraper` whose timestamp equals the log `modified`
    to the second, where the live path was expected to write it.
    """
    live_event = create_visit_event(
        action=ACTION_PASS_QC,
        visit_metadata=DataIdentification.from_visit_metadata(
            ptid="110001", date="2026-03-10", module="UDS", visitnum="1", packet="I"
        ),
        project=project_with(),
        completion_time=datetime(2026, 3, 10, 12, 5, 0, tzinfo=UTC),
        gear_name="form-scheduler",
    )
    assert live_event is not None
    capture = VisitEventCapture(s3_bucket=bucket, environment="prod")  # type: ignore[arg-type]
    capture.capture_event(live_event)

    run_scraper(project_with(make_log(), make_json()), bucket)

    keys = bucket.keys_for(ACTION_PASS_QC)
    assert len(keys) == 1
    assert "transactional-event-scraper" in bucket.objects[keys[0]]


def test_gap_scraper_key_collision_between_modules_same_second(bucket):
    """Scenario (live-path A23, scraper variant): UDS and LBD (or any two
    modules) logs for the same PTID and visit date have the same `modified`
    second.

    The key has no module, so the second pass-qc write replaces the first.
    One pass-qc object remains for two passing packets. The submit events
    collide in the same way when the logs share a `created` second.

    Data pattern: same ptid and visit date, two modules, equal log
    `modified` to the second (a coordinator run on dependent modules writes
    them together); one pass-qc object in the feed.
    """
    project = project_with(
        make_log(module="UDS", visitnum="1"),
        make_log(module="LBD", visitnum="1"),
        make_json(module="UDS", visitnum="1"),
        make_json(module="LBD", visitnum="1"),
    )

    run_scraper(project, bucket)

    assert len(bucket.writes) > len(bucket.objects)
    assert len(bucket.keys_for(ACTION_PASS_QC)) == 1


def test_interaction_rerun_without_change_overwrites_same_objects(bucket):
    """Scenario: the scraper runs twice with no change to the logs.

    The keys are identical, so the second run overwrites the first. No
    duplicates.
    """
    project = project_with(make_log(), make_json())

    run_scraper(project, bucket)
    first = dict(bucket.objects)
    run_scraper(project, bucket)

    assert bucket.objects == first


def test_interaction_rerun_after_log_modified_adds_second_pass_event(bucket):
    """Scenario: the scraper ran, then the log was modified again (for
    example a later coordinator write or alert change) and the scraper ran
    again.

    The pass-qc timestamp is `modified`, so the second run writes a new key.
    The visit has two pass-qc objects with different timestamps.

    Data pattern: two scraper pass-qc objects for one visit, timestamps equal
    to successive log `modified` times.
    """
    project = project_with(make_log(), make_json())
    run_scraper(project, bucket)

    project = project_with(
        make_log(modified=datetime(2026, 3, 11, 8, 0, 0, tzinfo=UTC)), make_json()
    )
    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 2


def test_interaction_event_dated_by_log_modified_not_validated_timestamp(bucket):
    """Scenario: the QC log was touched after the PASS (alert or
    metadata write), then scraped.

    The scraper stamps the pass-qc event with the later `modified` time rather
    than the time QC passed. Consumers that date the pass by event timestamp
    see the later date. No event is missing, but the date differs from the
    live event.

    Data pattern: scraper pass-qc timestamp later than the QC log's
    `validated-timestamp` for the same visit.
    """
    log = make_log(
        modified=datetime(2026, 5, 20, 8, 0, 0, tzinfo=UTC),
    )
    log.info["qc"]["form-qc-checker"]["validation"]["timestamp"] = (
        "2026-03-10T12:04:58+00:00"
    )
    project = project_with(log, make_json())

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == [
        "prod/log-pass-qc-20260520-080000-123-ingest-form-adrc-110001-2026-03-10.json"
    ]


# -- PR 565 fill: which packets it covers and which it leaves --------------------


def test_ruled_out_module_case_differs_between_log_and_json(bucket):
    """Scenario: the log `info.visit.module` is lower case and the JSON
    module is upper case (or the reverse).

    `EventMatchKey` upper-cases the module, so the submit event matches and
    the packet takes the matched path (enriched submit, pass-qc dated at the
    log `modified` time). The PR 565 fill is not involved.
    """
    project = project_with(make_log(module="uds"), make_json(module="UDS"))

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == [
        "prod/log-pass-qc-20260310-120500-123-ingest-form-adrc-110001-2026-03-10.json"
    ]


def test_ruled_out_fill_covers_module_differing_between_log_info_and_json(bucket):
    """Scenario: the log name has the JSON's module but `info.visit.module`
    of the log holds a different module.

    The Phase 1 key uses the module in `info.visit`, so it does not match the
    Phase 2 key. The JSON still finds the log by name, the status is PASS, and
    the PR 565 fill writes the pass-qc event dated at `validated-timestamp`.

    Data pattern: pass-qc object whose timestamp equals `validated-timestamp`
    and an unenriched submit object (no packet).
    """
    log = make_log(module="LBD", name="110001_2026-03-10_1_uds_qc-status.log")
    project = project_with(log, make_json(module="UDS"))

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == [
        "prod/log-pass-qc-20260310-120458-123-ingest-form-adrc-110001-2026-03-10.json"
    ]


def test_ruled_out_visitnum_in_log_info_differs_from_json_still_matches(bucket):
    """Scenario: the visit number in the log `info.visit` differs from the one
    in forms.json, while the log name matches the JSON.

    The match key has no visit number, so the packet matches and takes the
    matched path. A visitnum mismatch only hides the packet when it changes
    the log name looked up from the JSON (see the `test_gap_visitnum_*` tests),
    in which case the log is not found and the fill cannot run.
    """
    log = make_log(visitnum="2", name="110001_2026-03-10_1_uds_qc-status.log")
    project = project_with(log, make_json(visitnum="1"))

    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 1


@pytest.mark.parametrize("validated", [None, "", "not a date"])
def test_gap_fill_skipped_without_usable_validated_timestamp(bucket, validated):
    """Scenario: the packet has no matching submit event (here the log
    `info.visit.date` differs from the JSON date), the log is PASS, and the JSON
    `info.validated-timestamp` is missing, empty or unparsable.

    The fill logs "no validated-timestamp" and writes nothing. The submit
    event is written unenriched under the log's date, and the matched-path
    fallback to `modified` does not apply because the packet is unmatched.

    Data pattern: PASS log, JSON without a usable `validated-timestamp`
    (#545 counts 2 of 29 packets without one), submit object without a packet
    and no pass-qc object.
    """
    project = project_with(
        make_log(info_date="2026-03-09"), make_json(validated=validated)
    )

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == []
    assert len(bucket.keys_for(ACTION_SUBMIT)) == 1


def test_gap_fill_skipped_when_log_created_before_start_date(bucket):
    """Scenario: key mismatch (log `info.visit.date` differs from the JSON), a
    `start_date` is set, and the log `created` is before it.

    The fill applies the window to the log found by name and skips the
    packet. Nothing is written for the packet's own visit, and the submit
    event is not written either, because Phase 1 skipped the log.

    Data pattern: PASS log created before the job's `start_date`; job log has
    "Unmatched QC event", and no events for the packet.
    """
    project = project_with(
        make_log(info_date="2026-03-09"),
        make_json(),
    )
    window = DateRange(start_date=datetime(2026, 4, 1, tzinfo=UTC))

    run_scraper(project, bucket, date_filter=window)

    assert bucket.objects == {}


def test_interaction_fill_event_dated_outside_window_when_log_inside_window(bucket):
    """Scenario: key mismatch, the log was created inside the window, and the
    JSON `validated-timestamp` is after the window.

    The window is applied to the log submission time, not to the event
    time, so the fill writes the pass-qc event with a date outside the
    window.

    Data pattern: scraper pass-qc object whose timestamp is later than the job's
    `end_date`.
    """
    log = make_log(
        info_date="2026-03-09",
        created=datetime(2026, 4, 10, 9, 0, tzinfo=UTC),
    )
    project = project_with(log, make_json(validated="2026-05-20 08:00:00"))
    window = DateRange(
        start_date=datetime(2026, 4, 1, tzinfo=UTC),
        end_date=datetime(2026, 4, 30, 23, 59, 59, tzinfo=UTC),
    )

    run_scraper(project, bucket, date_filter=window)

    assert bucket.keys_for(ACTION_PASS_QC) == [
        "prod/log-pass-qc-20260520-080000-123-ingest-form-adrc-110001-2026-03-10.json"
    ]


@pytest.mark.parametrize("status", ["FAIL", "IN REVIEW"])
def test_gap_fill_not_applied_when_status_not_pass(bucket, status):
    """Scenario: key mismatch and the current log status is FAIL or
    IN REVIEW.

    The fill only runs for PASS. No pass-qc event, and no not-pass-qc event.

    Data pattern: current log status not PASS; unenriched submit event.
    """
    project = project_with(make_log(info_date="2026-03-09", status=status), make_json())

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == []
    assert bucket.keys_for(ACTION_NOT_PASS_QC) == []


def test_gap_fill_not_applied_when_other_gear_entry_not_pass(bucket):
    """Scenario (live-path A1): key mismatch, `form-qc-checker` is PASS and
    another gear entry is FAIL.

    The status is the aggregate over all gear entries, so it is not PASS and
    the fill does not run.

    Data pattern: `form-qc-checker` PASS with another entry not PASS.
    """
    log = make_log(info_date="2026-03-09", other_gears={"form-qc-coordinator": "FAIL"})
    project = project_with(log, make_json())

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == []


def test_interaction_fill_event_dated_by_validated_timestamp_not_log_modified(bucket):
    """Scenario: key mismatch, and the log was modified long after the PASS.

    The fill dates the event at the JSON `validated-timestamp`. The matched
    path dates it at the log `modified` time, so the same visit gets a different
    event date depending on which path it takes.

    Data pattern: scraper pass-qc timestamp equal to `validated-timestamp`,
    earlier than the log `modified` time.
    """
    log = make_log(
        info_date="2026-03-09", modified=datetime(2026, 5, 20, 8, 0, 0, tzinfo=UTC)
    )
    project = project_with(log, make_json())

    run_scraper(project, bucket)

    assert bucket.keys_for(ACTION_PASS_QC) == [
        "prod/log-pass-qc-20260310-120458-123-ingest-form-adrc-110001-2026-03-10.json"
    ]


def live_pass_event_at(completion_time: datetime, bucket: RecordingBucket) -> None:
    """Writes a live-path pass-qc event for the default visit."""
    live_event = create_visit_event(
        action=ACTION_PASS_QC,
        visit_metadata=DataIdentification.from_visit_metadata(
            ptid="110001", date="2026-03-10", module="UDS", visitnum="1", packet="I"
        ),
        project=project_with(),
        completion_time=completion_time,
        gear_name="form-scheduler",
    )
    assert live_event is not None
    capture = VisitEventCapture(s3_bucket=bucket, environment="prod")  # type: ignore[arg-type]
    capture.capture_event(live_event)


def test_interaction_fill_replaces_live_event_with_same_validated_second(bucket):
    """Scenario: a live pass-qc event exists and the scraper fills the same
    packet. Both use the JSON `validated-timestamp` (PR 565), so the second is
    the same.

    The key is identical, so the fill object replaces the live object. The
    visit has one object, with `gear_name` = `transactional-event-scraper`.

    Data pattern: a pass-qc object written by the scraper whose timestamp equals
    `validated-timestamp`, where the live path was expected to write it.
    """
    live_pass_event_at(datetime(2026, 3, 10, 12, 4, 58, tzinfo=UTC), bucket)
    project = project_with(make_log(info_date="2026-03-09"), make_json())

    run_scraper(project, bucket)

    keys = bucket.keys_for(ACTION_PASS_QC)
    assert len(keys) == 1
    assert "transactional-event-scraper" in bucket.objects[keys[0]]


def test_interaction_fill_adds_second_object_when_live_second_differs(bucket):
    """Scenario: a live pass-qc event exists with a timestamp in a different
    second than the JSON `validated-timestamp` (for example the live event
    was written from an earlier validation of the same packet).

    The scraper does not read the bucket, so the visit gets two pass-qc
    objects. A downstream deduplication on the timestamp keeps both.

    Data pattern: two pass-qc objects for one visit, `form-scheduler` and
    `transactional-event-scraper`, timestamps differing by seconds or more.
    """
    live_pass_event_at(datetime(2026, 3, 10, 12, 4, 50, tzinfo=UTC), bucket)
    project = project_with(make_log(info_date="2026-03-09"), make_json())

    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 2


def test_gap_fill_key_collision_between_modules_same_validated_second(bucket):
    """Scenario (live-path A23, fill variant): two modules for the same PTID
    and visit date both take the fill path and their JSON files have the same
    `validated-timestamp` second.

    The key has no module, so one object stands for two PASS packets.

    Data pattern: same ptid and visit date, two modules, one scraper pass-qc
    object.
    """
    project = project_with(
        make_log(module="UDS", info_date="2026-03-09"),
        make_log(module="LBD", info_date="2026-03-09"),
        make_json(module="UDS"),
        make_json(module="LBD"),
    )

    run_scraper(project, bucket)

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 1


# -- PR 565 use_first_version_time ---------------------------------------------

APRIL = DateRange(
    start_date=datetime(2026, 4, 1, tzinfo=UTC),
    end_date=datetime(2026, 4, 30, 23, 59, 59, tzinfo=UTC),
)
APRIL_UPLOAD = datetime(2026, 4, 5, 9, 0, tzinfo=UTC)
JUNE_REWRITE = datetime(2026, 6, 1, 9, 0, tzinfo=UTC)


def rewritten_log() -> MockFile:
    """A log first uploaded in April and rewritten in place in June (a new file
    version, so `created` of the entry moves to June)."""
    return make_log(
        file_id="log-1",
        created=JUNE_REWRITE,
        modified=JUNE_REWRITE.replace(minute=5),
    )


def test_gap_rewritten_log_is_outside_april_window_with_default_strategy(bucket):
    """Scenario (S2, default option): the log was first uploaded inside the
    window and rewritten after it. `use_first_version_time` is false.

    The window is applied to the `created` time of the current version, so
    the log is skipped in Phase 1 and the PR 565 fill skips the packet too.

    Data pattern: PASS log with `created` after `end_date`, an upload inside the
    window in the version history, and no events from the scraper.
    """
    project = project_with(rewritten_log(), make_json())

    run_scraper(project, bucket, date_filter=APRIL)

    assert bucket.objects == {}


def test_ruled_out_rewritten_log_is_inside_april_window_with_first_version_time(
    bucket,
):
    """Scenario (S2, `use_first_version_time` true): the same rewritten log.

    The window is applied to the first version, so Phase 1 keeps the log. The
    submit event is dated at the first version `created` time. The pass-qc event
    is dated at the log `modified` time (matched path, not the fill).

    Data pattern: submit object dated at the first upload, pass-qc object dated
    at the later `modified` time.
    """
    project = project_with(rewritten_log(), make_json())
    strategy = first_version_time("log-1", APRIL_UPLOAD, JUNE_REWRITE)

    run_scraper(project, bucket, date_filter=APRIL, submission_time=strategy)

    assert bucket.keys_for(ACTION_SUBMIT) == [
        "prod/log-submit-20260405-090000-123-ingest-form-adrc-110001-2026-03-10.json"
    ]
    assert bucket.keys_for(ACTION_PASS_QC) == [
        "prod/log-pass-qc-20260601-090500-123-ingest-form-adrc-110001-2026-03-10.json"
    ]


def test_interaction_first_version_time_moves_log_out_of_window():
    """Scenario: the current version of the log was created inside the window
    and the first version before it (the packet was first uploaded in
    February and rewritten in April).

    With the default strategy the log is inside the window. With
    `use_first_version_time` it is outside, so a window selects packets by
    first upload and the packet is skipped by Phase 1 and by the fill.

    Data pattern: log `created` inside the job window, first version
    `created` before it.
    """

    def log_rewritten_into_window() -> MockFile:
        return make_log(
            file_id="log-1", created=datetime(2026, 4, 10, 9, 0, tzinfo=UTC)
        )

    default_bucket = run_scraper(
        project_with(log_rewritten_into_window(), make_json()), date_filter=APRIL
    )
    first_version_bucket = run_scraper(
        project_with(log_rewritten_into_window(), make_json()),
        date_filter=APRIL,
        submission_time=first_version_time(
            "log-1",
            datetime(2026, 2, 1, 9, 0, tzinfo=UTC),
            datetime(2026, 4, 10, 9, 0, tzinfo=UTC),
        ),
    )

    assert len(default_bucket.keys_for(ACTION_PASS_QC)) == 1
    assert first_version_bucket.objects == {}


def test_gap_log_created_before_window_passed_inside_with_first_version_time(bucket):
    """Scenario (S3, `use_first_version_time` true): the log was created before
    the window and reached PASS (`modified`) inside it.

    The first version is not later than `created`, so the option does not move
    this log into the window. The packet is skipped by Phase 1 and by the fill.

    Data pattern: log `created` and first version before the window, `modified`
    and `validated-timestamp` inside it.
    """
    created = datetime(2026, 2, 1, 9, 0, tzinfo=UTC)
    log = make_log(
        file_id="log-1",
        created=created,
        modified=datetime(2026, 4, 15, 9, 0, tzinfo=UTC),
    )
    project = project_with(log, make_json())
    strategy = first_version_time("log-1", created)

    run_scraper(project, bucket, date_filter=APRIL, submission_time=strategy)

    assert bucket.objects == {}


def test_gap_recreated_log_first_version_is_the_recreation_time():
    """Scenario: the log was deleted and recreated (for example renamed to
    the `_{visitnum}_` form). The recreated file is a new file whose version 1
    is the recreation.

    With `use_first_version_time` the submission time is the recreation time,
    not the original upload. A window around the original upload skips the
    packet, and a window around the recreation selects it.

    Data pattern: log version history that starts at the recreation date,
    after the packet's original upload.
    """
    recreated = datetime(2026, 6, 1, 9, 0, tzinfo=UTC)
    february = DateRange(
        start_date=datetime(2026, 2, 1, tzinfo=UTC),
        end_date=datetime(2026, 2, 28, 23, 59, 59, tzinfo=UTC),
    )
    june = DateRange(
        start_date=datetime(2026, 6, 1, tzinfo=UTC),
        end_date=datetime(2026, 6, 30, 23, 59, 59, tzinfo=UTC),
    )

    def recreated_log() -> MockFile:
        return make_log(file_id="log-1", created=recreated)

    strategy = first_version_time("log-1", recreated)

    in_february = run_scraper(
        project_with(recreated_log(), make_json()),
        date_filter=february,
        submission_time=strategy,
    )
    in_june = run_scraper(
        project_with(recreated_log(), make_json()),
        date_filter=june,
        submission_time=strategy,
    )

    assert in_february.objects == {}
    assert in_june.keys_for(ACTION_SUBMIT) == [
        "prod/log-submit-20260601-090000-123-ingest-form-adrc-110001-2026-03-10.json"
    ]


def test_baseline_first_version_time_without_history_uses_current_version(bucket):
    """Baseline: no version history is available for the log.

    The strategy falls back to `created` of the current version, so the
    window behaves as with the default option.
    """
    project = project_with(make_log(file_id="log-1"), make_json())
    strategy = FirstVersionTime(MockFlywheelProxy())

    run_scraper(
        project,
        bucket,
        date_filter=DateRange(start_date=datetime(2026, 3, 1, tzinfo=UTC)),
        submission_time=strategy,
    )

    assert len(bucket.keys_for(ACTION_PASS_QC)) == 1


def test_baseline_default_submission_time_is_log_created_time():
    """Baseline: `EventScraper` built without a strategy windows on the
    `created` time of the current version, as before PR 565, whatever the
    version history says.

    The log is first uploaded in April and rewritten in June. The default
    scraper skips it in the April window, exactly as the explicit
    `log_created_time` strategy does.
    """
    default_bucket = RecordingBucket()
    EventScraper(
        project_with(rewritten_log(), make_json()),
        event_capture=VisitEventCapture(
            s3_bucket=default_bucket,  # type: ignore[arg-type]
            environment="prod",
        ),
        date_filter=APRIL,
    ).scrape_events()
    explicit_bucket = run_scraper(
        project_with(rewritten_log(), make_json()),
        date_filter=APRIL,
        submission_time=log_created_time,
    )

    assert default_bucket.objects == explicit_bucket.objects == {}
