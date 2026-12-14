# Changelog

All notable changes to this gear are documented in this file.

## 1.4.5
* Treats job state `scheduled` as in flight when waiting on pipeline jobs and guarding against a second scheduler (#569)
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 1.4.4
* Handles Flywheel project reload 404s gracefully so a transient project fetch failure no longer aborts the gear (#502)
* Parses `validated-timestamp` in both ISO 8601 and `YYYY-MM-DD HH:MM:SS` formats

## 1.4.3
* Rebuilt for VisitEvent serialization fix (forward-compatible field passthrough)

## 1.4.2
* Pins flywheel-sdk to 22.0.0 to fix deserialization crash caused by missing `Avatars` model in SDK 22.1.0+

## 1.4.1
* Fixes pass-qc event logging: reloads QC status log file before reading metadata to avoid stale/empty info from Flywheel SDK
* Resolves module-specific date field (e.g. `npformdate` for NP) when extracting visit metadata from forms.json
* Makes `form_configs_file` input optional — falls back to auto-detection of date fields when not provided
* Improves operational logging: upgrades debug messages to warning/info for QC metadata failures
  
## 1.4.0
* Adds deletion workflow
* Rebuilt for log file naming format update
  
## 1.3.0
* Updates to Python 3.12 and switches to use `fw-gear` instead of `flywheel-gear-toolkit` (now deprecated)
  
## 1.2.3
* Updates module pattern to support B1a ingest
  
## 1.2.2
* Rebuilt for ingest config updates
  
## 1.2.1

* Fixes event logging for forms without visitnum (milestone/NP forms)
* Adds test coverage for milestone and NP form types

## 1.2.0

* Adds event capture for pass-qc events during finalization queue processing
* Pass-QC events are logged to S3 for visits that successfully complete all QC checks
* Uses QC status log files to determine pass/fail status

## 1.1.2

* Rebuilt for ssm-parameter-store update

## 1.1.1

* Adds log message to prevent gear being unresponsive

## 1.1.0

* Adds functionality for handling multiple pipelines (submission, finalization)
  
## 1.0.5

* Updates to process all files in a given queue before moving to next queue/module
  
## 1.0.4

* Updates retrieving receiver's email address for submission completion notifications
  
## 1.0.3

* Upgrades to dependencies
  
## 1.0.2

* Updates source email for submission completion notifications
* Moves `wait_for_submission_pipeline` to `JobPoll.wait_for_pipeline` and uses that

## 1.0.1

* Updates pre-processing error codes

## 1.0.0

* Initial version; adds `jobs` to common code
* Adds this CHANGELOG
