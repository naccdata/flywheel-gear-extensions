# Changelog

All notable changes to this gear are documented in this file.

## 0.0.2
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 0.0.1

* Initial version
* Implements DICOM QC status aggregation: reads individual check results from
  `file.info.qc.dicom-qc`, determines aggregate pass/fail status, and tags the file accordingly
* Filters out `job_info` and non-check entries; logs failed check names at WARNING level
* Exits cleanly when QC metadata is absent or contains no valid check results
