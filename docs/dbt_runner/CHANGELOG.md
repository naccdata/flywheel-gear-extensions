# Changelog

All notable changes to this gear are documented in this file.

## 0.2.1
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 0.2.0

* Updates to Python 3.12 and switches to use `fw-gear` instead of `flywheel-gear-toolkit` (now deprecated)
* Refactors to support multiple source prefixes and pull directly from S3 instead of relying on FW Storage/Datasets
* Only save DBT artifacts if running in `debug` mode

## 0.1.1

* Migrated to `flywheel-gear-extensions` repo from original Flywheel gear

## 0.1.0

* Initial Flywheel version
