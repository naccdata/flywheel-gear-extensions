# Changelog

All notable changes to this gear are documented in this file.

## 1.2.2
* Treats job state `scheduled` as in flight when monitoring jobs (#569)
* Builds Flywheel site URLs for notification emails from the client host with a shared helper (#566)
* Rebuilt for PTID pattern update: PTIDs containing a double quote are rejected (#570)
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 1.2.0 - 1.2.1
* Loads soft-copy gear configs from an input config file

## 1.1.2
* Rebuilt for identifier model update: `naccadc` removed from the identifier response/request models (#533). The deactivation write no longer sends `naccadc`; the add/update lambda is an upsert, so the stored value is unaffected.

## 1.1.1
* Adds support for affiliated studies that doesn't have a separate group in Flywheel
* Adds support for handling PTIDs with period
* Adds `studies` optional config to gear configs

## 1.1.0
* Updates to Python 3.12 and switches to use `fw-gear` instead of `flywheel-gear-toolkit` (now deprecated)

## 1.0.1
* Bug fixes and improvements

## 1.0.0
* Initial version
