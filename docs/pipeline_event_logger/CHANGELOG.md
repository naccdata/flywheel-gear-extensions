# Pipeline Event Logger Changelog

## 0.2.2
* Treats job state `scheduled` as in flight when waiting on older jobs of the same gear (#569)
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 0.2.1

* Handles Flywheel project reload 404s gracefully so a transient project fetch failure no longer aborts the gear (#502)
* Parses `validated-timestamp` in both ISO 8601 and `YYYY-MM-DD HH:MM:SS` formats

## 0.2.0

* Discriminated field mapping for QC error extraction with three mapping types: `ListFieldMapping` (list-of-dicts), `StringFieldMapping` (string explanations), and `NoneFieldMapping` (null data on failure)
* String check data used directly as error message; null data with non-PASS state synthesizes a generic failure message
* State guard on `StringFieldMapping` for edge case handling
* Added gear configuration files for deployment

## 0.1.1

* Fix VisitEvent serialization: `modality` field is now included in serialized dicom events
* Rebuilt with forward-compatible event field passthrough

## 0.1.0

- Initial release
- Read QC outcomes from upstream gear metadata (`file.info.qc.{gear_name}`)
- Generic QC metadata reader (`GearQC`, `GearQCResult`) independent of form-specific models
- Config-driven error extraction (`error_configs`) with field mapping to support arbitrary upstream gear error formats
- Update project-level QC status log attributed to the upstream gear
- Optionally capture VisitEvent to S3 based on configurable outcome-to-action mapping
- Support for `dry_run` mode to skip write operations
- Timestamp resolution: prefers `file.info.validated-timestamp`, falls back to `file.modified`
