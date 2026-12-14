# Changelog

All notable changes to this gear are documented in this file.

## 1.0.9
* Rebuilt for PTID pattern update: PTIDs containing a double quote are rejected (#570)
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 1.0.8
* Rebuilt for identifier model update: `naccadc` removed from the identifier response/request models (#533)
  
## 1.0.7
* Handles Flywheel project reload 404s gracefully so a transient project fetch failure no longer aborts the gear (#502)

## 1.0.6
* Adds `skip_accepted_project` config to skip deleting from the accepted project
  
## 1.0.5
* Rebuilt for module configs update
  
## 1.0.4
* Cleans up PTID - strip spaces and leading zeros.
  
## 1.0.3
* Rebuilt for module configs update

## 1.0.1 - 1.0.2
* Checks for an existing acquisition matching to the delete request before looking up longitudinal visits
  
## 1.0.0
* Initial version
* Adds this CHANGELOG
