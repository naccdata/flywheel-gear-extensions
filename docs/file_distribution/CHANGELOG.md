# Changelog

All notable changes to this gear are documented in this file.

## 1.1.3
* Treats job state `scheduled` as in flight when waiting on downstream gears (#569)
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 1.1.2
* Handles Flywheel project reload 404s gracefully so a transient project fetch failure no longer aborts the gear (#502)

## 1.1.1

* Adds option to check if the uploaded center file would be a duplicate of an existing file - if so, does not replace it

## 1.1.0

* Updates to `reference_regex` and `adcid_key` configs: if provided, uses a regex to find a "reference" CSV in the same project to pull ADCIDs from

## 1.0.1

* Updates to support `staging_project_id` config
* Updates to use GearBot
* Updates to Python 3.12 and switches to use `fw-gear` instead of `flywheel-gear-toolkit` (now deprecated)

## 1.0.0

* Initial version
* Adds this CHANGELOG
