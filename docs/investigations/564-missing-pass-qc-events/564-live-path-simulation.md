# #564 live-path simulation: findings

Scope: live pass-QC event paths only. The scraper (`transactional_event_scraper`, `event_capture/event_processor.py`) is out of scope.
Tests: `gear/form_scheduler/test/python/form_scheduler_app_test/test_simulation_missing_pass_qc_events.py` (54 tests) and `gear/pipeline_event_logger/test/python/pipeline_event_logger_test/test_simulation_missing_pass_qc_events.py` (15 tests).
Naming: `test_gap_*` characterizes current behavior where no event is written (not a regression test). `test_ruled_out_*` shows the scenario still emits an event. `test_baseline_*` shows the harness emits an event when nothing is wrong. No production code was changed.

## 0. Facts about the live paths (from the code)

- The only live emitter of `pass-qc` for forms is the form-scheduler finalization callback (`EventAccumulator.capture_qc_event`). `form_qc_checker` has no event capture. `form_transformer` emits only `duplicate-submit`. `pipeline_event_logger` documentation says it cannot be used on forms directly (it needs `file.info.data_identification`, which form gears do not write) and that forms are covered by the scheduler. Whether a deployed `pipeline_event_logger` instance is wired to UDS/NP files cannot be determined from the repository. `data/form-qc-checker-config.json` exists as an example config.
- Queue entry: a visit JSON is queued for finalization only if it carries the tag `submission-completed`. The only code that adds that tag is `form-qc-coordinator` (`run_error_checks`), after its own QC-checker run ends PASS. It also re-runs QC on later visits of a longitudinal module and on dependent modules, and tags those that pass, so they enter a later round of the scheduler loop.
- Scheduler order for a batch (one file per subject): remove tag, reload, trigger `form-qc-coordinator`, wait for in-flight jobs of the configured gears, then callback. The callback finds the QC log by name, reloads it, reads the aggregate status over every gear entry in `info.qc`, then builds the event.
- The QC log lookup name is `{ptid}_{date}[_{visitnum}]_{module}_qc-status.log`, built from `info.forms.json` (packet is not part of it), then the legacy name without visitnum. Every exception from `get_file` is treated as "not found".
- Event S3 key: `{env}/log-{action}-{timestamp to the second}-{adcid}-{project}-{ptid}-{visit_date}.json`. It has no module, visitnum or packet. `capture_event` writes immediately (3 retries with backoff). There is no buffer or flush.
- Repository history (merge dates, not deploy dates): pass-qc logging in the scheduler added 2026-01-16 (v1.2.0). Fix for forms without visitnum 2026-01-29 (v1.2.1). "Update event logging" 2026-06-25 (v1.4.1): reloads the QC log before reading (stale/empty `info` fix) and resolves the module date field (`npformdate` for NP). VisitEvent serialization fix 2026-07-07 (v1.4.3).

## (a) Scenarios tried: live path does NOT emit an event

Each row: code branch, then the data pattern to look for. "SHARED" means the code is also used by the scraper.

| # | Scenario | Branch | Pattern in real data |
|---|----------|--------|----------------------|
| A1 | Aggregate status is not PASS because another gear entry in the QC log is FAIL or IN REVIEW while `form-qc-checker` is PASS (`form-qc-coordinator`, `identifier-lookup`, `form-transformer` tested) | `_check_qc_status` uses `FileQCModel.get_file_status()` over all gears | QC log `info.qc` with `form-qc-checker.validation.state == PASS` and another entry not PASS. The `form-qc-coordinator` entry is the plausible one: it writes FAIL when it resets a visit (e.g. dependent module with UDS not approved). If the issue's "passed QC" means the checker entry only, these packets count as passed with no event. |
| A2 | QC log `info.qc` missing or empty at read time (log reset by a resubmission, or created and not yet populated) | `_check_qc_status` "No QC metadata found" | QC log whose version history shows PASS then a reset close in time; no later PASS |
| A3 | QC log changed by a later submission/run before the callback reads it (reload returns the later state) | reload then `_check_qc_status` | Visit with two submissions or a coordinator re-run close in time; first pass has no event; final state not PASS |
| A4 | `form-qc-checker` ends IN REVIEW | `_check_qc_status` | QC state IN REVIEW at read time, PASS later without a new coordinator pass (see A14) |
| A5 | State value not in vocabulary (e.g. `pass`) | `ValidationError` swallowed in `_check_qc_status` | Any state other than PASS/FAIL/IN REVIEW in the log |
| A6 | QC log not found under the expected name | `find_qc_status_for_json_file` returns None | No project file named `{ptid}_{date}[_{visitnum}]_{module}_qc-status.log` or the legacy name for a PASS visit JSON |
| A7 | visitnum spelled differently in the log name and in forms.json (`01` vs `1`) | exact string match, no normalization | Log name visitnum differs from `forms.json.visitnum` of the same visit |
| A8 | Log has a visitnum in its name but forms.json has none (NP or non-visit module) | new-format and legacy names both lack visitnum | NP log `{ptid}_{date}_{n}_np_qc-status.log` while NP JSON has no `visitnum` |
| A9 | PTID differs only by letter case between log and forms.json (SHARED, `DataIdentification`/`ErrorLogTemplate`) | ptid normalization strips whitespace and leading zeros only | Mixed-case PTIDs |
| A10 | Transient API error in `get_file` reported as "not found" | `find_qc_status_for_json_file` catches `Exception` | PASS logs that exist but "Failed to find the error log file" in scheduler logs; missing events clustered in one scheduler job |
| A11 | forms.json missing or lacks a usable date | `from_json_file_metadata` returns None | Visit JSON without `info.forms.json` or without `visitdate`/`npformdate` |
| A12 | NP record has both `visitdate` and `npformdate` with different values and no `form_configs_file` (auto-detect takes `visitdate` first) | `DataIdentificationExtractor.from_forms_json` | NP JSON with non-empty `visitdate` differing from `npformdate`. Needs real data (question Q5). |
| A13 | Configured `date_field` for the module is absent from forms.json (no fallback to auto-detect) | `_date_field_from_configs` | Module config `date_field` not a key in that module's forms.json |
| A14 | PASS reached without the `submission-completed` tag, so the file is never queued | queue DataView filters on the tag only | Visit with PASS log and no `submission-completed` tag (tags show only `form-qc-checker-PASS`), e.g. manual re-run of `form-qc-checker`, or a tag removed by `reset_visit_qc_metadata` with no later coordinator pass |
| A15 | Acquisition label not in the pipeline `modules` list | `PipelineQueue.add_file_to_subqueue` skips it | JSON permanently tagged `submission-completed`, in an acquisition label outside the module list |
| A16 | DataView row without `file_id`, or the file cannot be resolved | `find_matching_visits_for_the_pipeline` skips | Tagged files that never show "Triggering form-qc-coordinator on ..." |
| A17 | File name has no subject prefix (starts with `_`): dropped and untagged | `_process_subqueue_by_subject` | Visit JSON whose name does not start with a NACCID and `_` |
| A18 | Trigger fails mid-batch: tags for the whole batch already removed, exception leaves the job | `_process_subqueue_by_subject` | Scheduler job ended in error; visit JSONs lost `submission-completed`; PASS logs; no events for that batch |
| A19 | `wait_for_pipeline` raises after triggering: callback runs after the wait, tags already gone | same | Same as A18; job error or cancellation during polling |
| A20 | Project label does not parse to a pipeline label with datatype (no datatype, unknown stage, hyphenated study id) (SHARED `create_visit_event`) | `create_visit_event` returns None | All packets of one project missing; project label not `{stage}-{datatype}[-{study}]`. Unlikely for ADRC form projects (`ingest-form`). |
| A21 | Project has neither `pipeline_adcid` nor `adcid` (SHARED) | `ProjectError` caught in `capture_qc_event` | All packets of one project missing; project `info` lacks both keys |
| A22 | `capture_event` raises (S3 failure after 3 retries). Not retried, tag already removed (SHARED `VisitEventCapture`) | broad `except` in `capture_qc_event` | Missing events clustered in one scheduler job; "failed after 3 retries" in the log |
| A23 | S3 key collision: two events with the same project, PTID, visit date and second get one object, the later write wins (SHARED `VisitEventCapture`) | `create_event_filename` omits module/visitnum/packet | Same PTID and visit date, different module or visitnum, equal `validated-timestamp` to the second, one event in the feed |

`pipeline_event_logger` (secondary path; applies only if it is deployed on form files). No event when: `event_capture` is None (config lacks `event_actions`/bucket), no `pass` action configured, status is IN REVIEW (no action in the checked-in config), `dry_run`, project label unparseable, or the S3 write raises (job succeeds with a warning). The gear fails visibly, with no QC log write and no event, when `data_identification` is absent or invalid or the upstream `qc` entry name does not match. Pattern: pipeline-event-logger jobs on the project with those config values or warnings.

## (b) Scenarios ruled out (the current code emits an event)

- Legacy QC log name without visitnum (fallback finds it).
- PTID with leading zeros (log name and event both use the normalized PTID).
- Packet differs between log and forms.json (packet is not in the name).
- Default `ErrorLogTemplate` suffix/extension matches the checked-in module configs.
- NP with `npformdate` only, with or without configs; NP with configs naming `npformdate` even when `visitdate` is also present; module unknown to configs (auto-detect).
- Stale in-memory QC log `info` (fixed by reload in v1.4.1; earlier versions would have been a gap, see Q1).
- Empty `info.qc` dict counts as PASS (an extra event, not a missing one).
- Invalid `visit` in QC log info (falls back to forms.json).
- Unparseable or missing `validated-timestamp` (falls back to the QC log `modified`).
- Event ADCID is the project pipeline ADCID (no loss; matters for key matching only).
- S3 failure recovered within the retries; no buffering or flush at gear exit.
- Events with different seconds do not collide.
- Callback runs even if `trigger_gear` returns no job. One file's failure does not stop the rest of the batch. Same-subject visits are processed in separate rounds, so each gets a callback.
- `pipeline_event_logger`: a failing QC log update does not block the event; another gear's FAIL does not suppress the pass event there (unlike the scheduler).

## (c) Not determinable from code: questions for real data or logs

- Q1. Which form-scheduler version ran at each upload date? Merge dates put the reload fix and `npformdate` resolution at 2026-06-25 (v1.4.1). The UDS Mar-Apr 2026 (247) and NP Jan-Apr 2026 (125) groups fall before that. Interpretation, unconfirmed: those two groups may be explained by the version in production then. This does not explain NP Aug 2026 (77) or Nov 2026 (75).
- Q2. For the post-live NP packets (Aug, Nov 2026) and UDS packets after 2026-07: do the QC logs list gear entries besides `form-qc-checker` (especially `form-qc-coordinator`) with a state other than PASS? (A1)
- Q3. Do those visit JSONs still carry `submission-completed`, or do they lack it? (A14-A19). Is the tag absent from files whose log is PASS?
- Q4. QC log version history for each missing packet: any reset or second write near the first PASS? (A2, A3)
- Q5. Do NP forms.json records contain `visitdate` as well as `npformdate`, and is `form_configs_file` provided in the deployed scheduler? (A12, A13)
- Q6. Do the QC log names of the missing packets match the names built from forms.json (visitnum formatting, case)? (A6-A9)
- Q7. Scheduler gear job logs for the window: "Failed to find the error log file", "No QC metadata found", "QC status is not PASS", "Could not extract valid visit metadata", "Failed to create visit event", "Error logging events", "failed after 3 retries"; scheduler jobs that ended in error or were cancelled; job time limits. (A10, A18, A19, A22)
- Q8. Is the scheduler triggered again after the last coordinator tag is added? A file tagged after the scheduler exits waits for the next scheduler run. If a later run reads a changed QC log, the event is lost (A3). The Nov 2026 NP cases may also be checkpoint lag, as the issue says.
- Q9. Which project labels do the centers with the most missing packets have (Boston, Arizona, WashU, Yale, Florida, Kentucky)? (A20, A21)
- Q10. Is `pipeline-event-logger` deployed on any form project, and with which config? S3 objects with `gear_name` = `form-qc-checker` written by it would show.
- Q11. Does any other process move a QC log to PASS without the coordinator (manual re-run, alert clearing)? Not found in this repository. (A14)
- Q12. Does the silver "passed QC" definition match the scheduler's aggregate (all gear entries PASS)?
- Q13. S3 event files for a missing packet: any `pass-qc` object under another timestamp or project label that silver's key does not match (e.g. PTID or date normalization differences)?

## (d) Scraper path: separate check needed

- Shared code touched by findings A9, A20, A21, A22, A23: `create_visit_event`, `DataIdentification` normalization, `ErrorLogTemplate`, `VisitEventCapture` key format. A23 (key without module/visitnum) also applies to scraper-written events. The scraper's own `EventGenerator` has a different label-failure path (returns None silently when the cached label is missing).
- The scraper's date handling and filters (#545) were not examined here.
- Post-565 state of the scraper path (submission-time strategy, `use_first_version_time`, the pass-qc fill dated at `validated-timestamp`) is in `564-scraper-simulation.md`. The fill uses the same timestamp as the live event, so a live/fill overwrite needs only the same validation second.
- If the scraper backfilled events, the same key collision (A23) could overwrite live events or the reverse.

## Open points (not decided)

- Whether any gap warrants a production fix.
- Relative likelihood of each scenario in real data. The code shows which scenarios are reachable, not how often they occur.
- Scenarios that need production changes to reproduce: none identified. Gear-rule timing between jobs and the Flywheel SDK `reload()` behavior were not simulated (Q8).

## Checks run (devcontainer, worktree)

- `pants fix` on each new test file (file scope): ruff check no changes, ruff format and docformatter applied formatting; re-run clean.
- `pants test` on the two new files: 69 passed (54 form_scheduler, 15 pipeline_event_logger). Run again with `--force`: same result.
- `pants lint gear/form_scheduler:: gear/pipeline_event_logger::`: passed (ruff, ruff format, docformatter, hadolint).
- `pants check gear/form_scheduler:: gear/pipeline_event_logger::`: first run reported one mypy error in the new pipeline_event_logger test (`dict[str, str]` annotation); fixed; second run "no issues found in 33 source files". The first run also printed unresolved-import notes for `coreapi_client` (comanage); not related to the new files.
- The Pants power's `pants_test` with `scope=file` ran the whole repository (2192 tests passed) instead of one file in this worktree, so the scoped runs above used `./bin/exec-in-devcontainer.sh pants ...`.
- No new test package was created; `ruff.toml` unchanged.
