# Changelog

All notable changes to this gear are documented in this file.

## 0.3.3
* Rebuilt for PTID pattern update: PTIDs containing a double quote are rejected (#570)
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 0.3.2

* Rebuilt for identifier model update: `naccadc` removed from the identifier response/request models (#533)
  
## 0.3.1

* Add `freeze_date` and `etl_date` to provenance info

## 0.3.0

* Add logic to conditionally handle duplicate transfers by either keeping the active row only, keeping both, or dropping both
* More verbose error logging

## 0.2.0

* Differentiate between `freeze_date` and `etl_date`
* Update to report duplicate visits instead of resolving
    * Adds optional configuration JSON to specify which fields a table should match on to identify duplicates
    * Removes identifiers lookup - conflicts should be manually fixed instead
    * Renames `TransferDuplicatesHandler` to `DuplicatesHandler` since it's not necessarily about transfers anymore

## 0.1.1

* Add `snapshot_date`

## 0.1.0

* Initial version
* Adds this CHANGELOG
