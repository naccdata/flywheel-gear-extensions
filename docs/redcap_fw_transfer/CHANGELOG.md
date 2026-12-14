# Changelog

All notable changes to this gear are documented in this file.

## 1.2.3
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 1.2.2
* Handles Flywheel project reload 404s gracefully so a transient project fetch failure no longer aborts the gear (#502)

## 1.2.1
* Fixes a quoting issue when generating the CSV file

## 1.2.0
* Updates to Python 3.12 and switches to use `fw-gear` instead of `flywheel-gear-toolkit` (now deprecated)

## 1.1.1
* Bug fixes and improvements

## 1.1.0
* Rebuilt for ssm-parameter-store update
* Updates to use new center metadata structure for studies
  
## 1.0.0
* Updates to pull REDCap API code from library instead
* Fixes bug where `output_df` may not be defined

## 0.1.1
* Transfers UDS module first if exists

## 0.1.0
* Removes timestamp from uploaded filename (filename needs to match for error correction)
* Always upload the CSV file to project level regardless of where the gear is invoked

## 0.0.20

* Adds this CHANGELOG

## 0.0.16 and earlier

* Undocumented
