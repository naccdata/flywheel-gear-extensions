# Changelog

All notable changes to this gear are documented in this file.

## 2.4.8
* Rejects PTIDs containing a double quote (#570)
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 2.4.7
* Fails the job when a center's identifiers cannot be loaded (for example, an identifier response that does not match the model) instead of logging an error for every row and ending as complete (#544)
* Remembers a failed identifier fetch for each ADCID so later rows do not call the identifiers lambda again (#544)
* Treats an ADCID with no identifiers as an empty center, so its rows get "No matching NACCID found" errors instead of failing the job (#544)
* In multi-center mode, the whole file now fails if any center's identifiers cannot be loaded because of a lambda or response error; previously rows for the other centers were still written (#544)

## 2.4.6
* Rebuilt for identifier model update: `naccadc` removed from the identifier response/request models (#533)

## 2.4.5
* Handles Flywheel project reload 404s gracefully so a transient project fetch failure no longer aborts the gear (#502)

## 2.4.4

* Adds date validation to identifier-lookup to prevent invalid records proceeding further

## 2.4.3

* Rebuilt for VisitEvent serialization fix (forward-compatible field passthrough)
  
## 2.4.2

* Rebuilt for module configs update

## 2.4.1

* Fix multi-center identifier lookup (Scenario 2) when `form_configs_file` is provided with `single_center: false`
* Guard QC logging and event capture behind single center mode to prevent errors in multi-center scenarios
* Fix `preserve_case` code default to match manifest default (`true`)
* Fix `form_configs_file` manifest description to reflect it is optional

## 2.4.0

* Rebuilt for log file naming format update

## 2.3.0

* Updates to Python 3.12 and switches to use `fw-gear` instead of `flywheel-gear-toolkit` (now deprecated)

## 2.2.3

* Updates module pattern to support B1a ingest
  
## 2.2.2

* Fixes KeyError when processing forms without visitnum column (e.g., Milestones, NP)
* Updates VisitMetadata serializer to handle missing visitnum and date fields
* Adds comprehensive tests for CSV processing without visitnum

## 2.2.0

* Adds event capture for submit events during CSV processing
* Submit events are logged to S3 for each valid CSV row with required fields
* Adds event logging
* Updates to allow distribution projects to run the `nacc` direction
* Adds enum constraints to `database_mode` and `direction` config parameters for better UI validation

## 2.1.0

* Rebuilt for form ingest configs update
  
## 2.0.1

* Resets error log content if failed to read existing content

## 2.0.0

* Changes to use the ADCID from the parent project custom info for the pipeline ADCID. Fails if the ADCID is not set.
* Updates to use new identifier lambda functions with restructured identifiers database
* Updates error metadata to include date and naccid
* Make `form_configs_file` only required for `nacc` direction
* For the `center` direction (reverse lookup), adds sleep of 1 second every 1000 records to reduce connectivity issues
* Rebuilt for new preprocessing checks in config
* Rebuilt for ssm-parameter-store update
  
## 1.2.3

* Rebuilding to call identifier lambda function alias depending on request mode
  
## 1.2.2

* Rebuilding for API call retries
  
## 1.2.1

* Rebuild for handling multiple pipelines (submission, finalization)
* Updates to read in files with `utf-8-sig` to handle BOM encoding

## 1.2.0

* Adds support for standalone forms submission
* Strips leading zeros from PTID in error log name
  
## 1.1.3

* Fix validation of PTIDs to ensure they are stripped of whitespace and leading zeros.

## 1.1.2

* Fix center map key type
  
## 1.1.1

* Upgrades to dependencies
  
## 1.1.0

* Relaxes the PTID format check
  
## 1.0.11

* Fixes a bug in retrieving module label from file suffix
  
## 1.0.10

* Allows underscore in GUID
  
## 1.0.9

* Adds `preserve_case` configuration value (default `false`) to allow preserving case of header keys in output file
* Refactors to use `InputFileWrapper.get_parent_project`

## 1.0.8

* Fixes CSV line number in error reports (exclude header row)
* Updates pre-processing error codes
* Updates GUID format and max length
  
## 1.0.7

* Adds pre-processing check for PTID length

## 1.0.6

* Fixes bug where an empty file would be generated if no entries passed

## 1.0.5

* Fixes a bug in error reporting
* Updates identifier lookup error messages and identifier file suffix.

## 1.0.0

* Adds ability to do a reverse lookup on NACCID to find the center IDs.
  Allows injecting the ADCID needed to split a CSV for distribution across centers.

## 0.1.0

* Update error reporting - move error metadata to visit error log files stored at project level.
  
## 0.0.5

* Changes `identifier_mode` gear config to `database_mode`
  
## Unreleased

* [#30](https://github.com/naccdata/flywheel-gear-extensions/pull/30) Initial version - adds the identifier-lookup gear: reads a CSV with ADCID and PTID on each row, looks up NACCID, if NACCID exists, outputs row to file, if NACCID doesn't exist output error
* [#29](https://github.com/naccdata/flywheel-gear-extensions/pull/29) Adds classes for capturing and outputting errors/alerts to CSV file
* Adds this CHANGELOG
* Changes Identifier Lookup so that it extracts the module name from the filename suffix and inserts it into the output CSV with the column name `module`.
* Change code structure identified by linting
