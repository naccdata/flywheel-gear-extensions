# #564 missing pass-QC events: simulation (do not merge)

This folder and the branch it is on are for review of issue #564. The branch is not meant to be merged.

- `564-live-path-simulation.md`: scenarios in the form-scheduler and pipeline-event-logger paths that leave a PASS packet with no pass-QC event.
- `564-scraper-simulation.md`: the same for the transactional event scraper, written against `main` after PR 565.

The reports refer to the simulation tests, which are on this branch:

- `gear/form_scheduler/test/python/form_scheduler_app_test/test_simulation_missing_pass_qc_events.py`
- `gear/pipeline_event_logger/test/python/pipeline_event_logger_test/test_simulation_missing_pass_qc_events.py`
- `gear/transactional_event_scraper/test/python/transactional_event_scraper_tests/test_simulation_missing_pass_qc_events.py`

`test_gap_*` tests assert current behavior where no event is written. They are not regression tests, and a failure in one may mean a gap was fixed.
