# Changelog

All notable changes to this gear are documented in this file.

## 1.3.0
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)
* Adds the `use_first_version_time` config option (default `false`). When set, submit events are dated at the creation time of the first version of each QC status log, instead of the current version, which is the time of the latest upload or QC run. If the version history cannot be read, the current version time is used and a warning is logged. The `start_date`/`end_date` filter uses the same time, so a window selects packets by when they were first uploaded (#545)
* Creates a pass-QC event for packets whose QC status is PASS but that have no matching submit event, dated at the `validated-timestamp` of the form JSON file. A warning is logged when the timestamp is missing, and packets outside the date filter are skipped (#545)
## 1.2.4
* Handles Flywheel project reload 404s gracefully so a transient project fetch failure no longer aborts the gear (#502)

## 1.2.3

* Rebuilt to pick up shared code changes since 1.2.2:
  * QC status log filename regex now parses all visitnum formats (plain integers, decimals, and alphanumeric codes such as `FU6`), which previously were absorbed into the module group
  * Adds the `duplicate-submit` visit event action
  * `ParameterStore.get_portal_url` renamed to `get_url` and fetches a single SSM parameter
  * Adds `release_dates` to module configs

## 1.2.2

* Rebuilt for VisitEvent serialization fix (forward-compatible field passthrough)

## 1.2.1

* Pins flywheel-sdk to 22.0.0 to fix deserialization crash caused by missing `Avatars` model in SDK 22.1.0+

## 1.2.0

* Adds new optional input file `form_configs_file` to resolve module-specific date fields when extracting visit metadata
* Uses configured date field from form module configs when available, falls back to auto-detection

## 1.1.0
* Push unmatched submit events in Phase 3 instead of only warning — mirrors live pipeline where submit events are independent of JSON file availability
* Remove date filter from Phase 2 JSON file processing — date range now only controls which submissions are scraped, maximizing QC event matching
* Updates to Python 3.12 and switches to use `fw-gear` instead of `flywheel-gear-toolkit` (now deprecated)
* Fixed timezone-aware datetime comparison in date range filtering (Flywheel SDK returns UTC-aware timestamps)
* Fixed `from_forms_json` to extract only relevant keys from form data payload (was passing hundreds of form fields as kwargs)
* Added legacy filename fallback when looking up QC status logs (tries with visitnum first, then without)
* Added NP module date field support (`npformdate` instead of `visitdate`)
* Date field resolution falls back to `visitdate` when module-specific field is not present
* Improved error logging: `_extract_from_filename` now raises instead of swallowing errors, caller logs the reason
* Added warning-level logging in Phase 2 when metadata extraction or QC log lookup fails
* Reload JSON files before accessing `.info` metadata (files.find() returns incomplete objects)
* Removed `debug` config option from manifest

## 1.0.0

* Major refactoring to support packet information enrichment
* Implemented three-phase processing workflow:
  - Phase 1: Process QC status logs to create submit events
  - Phase 2: Process form JSON files to create QC events and match with submit events
  - Phase 3: Report unmatched events for investigation
* Submit events are now enriched with packet information from form JSON files
* Added event matching logic to correlate submit events with QC events based on ptid, date, and module
* Improved logging to track unmatched events and potential data loss scenarios
* Removed ProcessingStatistics model in favor of direct logging
* Added support for discovering and processing form JSON files from acquisitions
* Enhanced error handling and resilience for individual file processing failures
* Updated tests to verify new three-phase workflow
* All type checks and tests passing

## 0.0.4

* Removed unused `log_file` field from EventData model
* Simplified data model to only include fields actually used by event generation
* Added fallback to filename parsing for extracting visit metadata from older QC status logs
* Now supports both newer files (with info.visit metadata) and older files (without metadata)
* Implements two-tier metadata extraction: custom info first, then filename parsing
* Uses shared QC filename pattern from `nacc_common.qc_report` to avoid duplication
* Fixed file discovery to reload FileEntry objects to get full metadata
* Resolved Pydantic validation errors caused by incomplete file objects

## 0.0.3

* Fixed file discovery to reload FileEntry objects to get full metadata
* Resolved Pydantic validation errors caused by incomplete file objects
* Fixed metadata extraction failures that caused all files to be skipped

## 0.0.2

* Incorrect fix attempt (do not use this version)

## 0.0.1

* Initial version
* Scrapes QC status log files to generate historical submission and pass-qc events
* Supports dry-run mode for testing without capturing events
* Supports date filtering to process files within a specific time range
* Captures events to S3 bucket with configurable environment prefixes
