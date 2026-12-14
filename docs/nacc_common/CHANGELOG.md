# Changelog

Documentation of release versions of the `nacc-common` package.

## v3.2.0

### Features

* Add `parse_timestamp` to `form_dates` to parse timestamps in both ISO 8601 and `YYYY-MM-DD HH:MM:SS` formats to timezone-aware UTC
* Add `GearTags.tag_changes` to determine the tags to add and remove for a gear status

### Changes

* Support Python 3.10 through 3.13
* Require `flywheel-sdk>=20.0.0,<23.1`
* `PTID_PATTERN` no longer accepts the double quote character

## v3.1.3

### Bug Fixes

* Fix `QC_FILENAME_PATTERN` to handle all visitnum formats: plain integers (7, 011), decimals (04.00), and alphanumeric codes (FU6). Previously only decimal visitnums matched, causing integer and alphanumeric visitnums to be absorbed into the module group.
* Restrict module group to `[a-zA-Z]+` to prevent ambiguity with visitnum values.

## v3.1.2

### Bug Fixes

* Fix `QC_FILENAME_PATTERN` to match qc-status log files that include a visitnum segment (e.g., `2851_2025-09-02_10.00_uds_qc-status.log`). Files in the new format were previously invisible to all consumers of this pattern.
* Switch pattern consumers (`extract_visit_keys`, `ProjectReportVisitor`, `_should_include_file`) to named capture groups for clarity.

## v3.1.1

### Bug Fixes

* Removes dead `get_args(ModuleName)` validation in `visit_submission_status.py` that rejected every module name (since `ModuleName` was changed from a `Literal` to plain `str`).

## v3.1.0

### New Features

* Adds optional `ptids` parameter to `get_error_data` and `get_status_data` for participant-level filtering (backward compatible).
* Adds `get_submission_qc_summary` for per-submission QC status and error counts.
* Adds `get_submission_errors` for a flat list of all errors across pipeline stages for a submission.
* Adds `get_submission_visit_metadata` for visit metadata lookup by submission identifier.
* Adds `list_submissions` for listing all submissions in a project with optional module and PTID filtering.

## v3.0.0

### Breaking Changes

* Replaces `VisitKeys`/`VisitMetadata` with `DataIdentification` using a composition pattern (`ParticipantIdentification`, `VisitIdentification`, `FormIdentification`, `ImageIdentification`).
* Removes bundled Flywheel type stubs from the distribution.
* Requires `python-dateutil`, `pydantic>=2.5.2,<3`, and `typing_extensions>=4.0.0` as explicit dependencies.

### New Features

* Adds `form_dates` module with date parsing and conversion utilities (moved from internal `common/dates`).
* Adds `DataIdentification.from_form_record()`, `from_visit_metadata()`, `from_visit_info()` factory methods.
* Adds `DataIdentification.with_updates()` for backfilling missing fields.
* Adds visitor pattern support via `AbstractIdentificationVisitor`.
* Adds QC status constants (`QC_STATUS_PASS`, `QC_STATUS_FAIL`, `QC_STATUS_IN_REVIEW`) to `error_models`.
* Adds `GearTags` class for managing gear-specific file tags.
* Adds `FileQCModel.get_file_status()` for overall file QC status.
* Adds `ClearedAlertModel` and `ClearedAlertProvenance` models.

### Improvements

* Refactors `ProjectReportVisitor` to use factory pattern instead of stateful `set_visit()` method.
* Updates `StatusReportVisitor` and `ErrorReportVisitor` to extract visit details from filenames automatically.
* Normalizes module and packet fields to uppercase for consistent matching.
* Normalizes date strings in `DataIdentification.from_visit_metadata()` to `YYYY-MM-DD` format.
* Fixes handling of forms without visitnum.
* Supports Python 3.10 through 3.12.

## v2.0.1

* Fixes serialization of report objects so uses field name aliases.

## v2.0.0

* Moves the nacc-common code into the flywheel-gear-extensions repo to allow use of same code used for reporting gears used for affiliated studies.
* Changes report columns to match those used in portal downloads.
* Changes distribution build to constrain minimum python version, and adds README and LICENSE files to the build.

## v1.2.5

* Fixes use of error_data which returns a list of error objects.

## v1.2.4

* Fixes an issue where error data is returned for approved alerts, by only returning data when status is not pass.

## v1.2.0

* Replaces logging with exceptions
* Adds type stubs to package

## v1.1.4

* Moves package to separate repo.
* Adds status query method.

## Older

For previous releases, see [data-platform-demos](https://github.com/naccdata/data-platform-demos/releases).
