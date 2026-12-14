# Changelog

All notable changes to this gear are documented in this file.

## 0.2.4
* Rejects PTIDs containing a double quote (#570)
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 0.2.3
* Rebuilt for identifier model update: `naccadc` removed from the identifier response/request models (#533)
* Handles Flywheel project reload 404s gracefully so a transient project fetch failure no longer aborts the gear (#502)

## 0.2.1

* Fix VisitEvent serialization: `modality` field is now included in serialized dicom events
* Rebuilt with forward-compatible event field passthrough

## 0.2.0

* Write `DataIdentification` to `file.info.data_identification` after successful processing
* Skip file metadata updates (QC result, tags, data_identification) during dry run mode
* Simplified `ImageIdentifierLookup.run()` return type; errors are now accessed via the injected error writer

## 0.1.1

* Improved error messages when NACCID lookup fails due to missing project configuration
  * Reports specifically when `pipeline_adcid` is not set in project metadata, including the project group/label
  * Reports specifically when PTID is unavailable from both subject label and DICOM PatientID
* Changed log level from INFO to WARNING when `pipeline_adcid` is missing from project metadata

## 0.1.0

* Added zip archive support for DICOM input files
* Added short-circuit path: skips DICOM file extraction when NACCID, PTID, study date, and modality are already available from Flywheel custom info
* Reads previously stored dicom_metadata from subject.info to avoid redundant file access on re-runs
* Introduced LookupContext model to consolidate extracted data and drive workflow decisions
* Refactored main orchestration into ImageIdentifierLookup class for cleaner separation of concerns

## 0.0.2

* Fixed gear startup crash by initializing GearEngine with parameter store for AWS SSM credential access

## 0.0.1

* Initial release of image-identifier-lookup gear
* Performs NACCID lookups for DICOM images uploaded to the NACC Data Platform
* Extracts patient identifiers from DICOM files using pydicom
* Supports identifier lookup from both subject label and DICOM PatientID tag
* Updates subject metadata with NACCID
* Creates QC status logs with format: `{ptid}_{date}_{modality}_qc-status.log`
* Implements event capture for submission tracking
* Supports dry run mode for testing
* Configurable database mode (prod/dev)
* Comprehensive error handling and validation
* Idempotency checks to skip redundant lookups
* File QC metadata tagging
* Uses Python 3.12 and fw-gear package
