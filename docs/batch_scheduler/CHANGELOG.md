# Changelog

All notable changes to this gear are documented in this file.

## 1.4.1
* Treats job state `scheduled` as in flight when waiting on jobs (#569)
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 1.4.0
* Adds support for study-suffixed source projects: in each center, schedules the project labeled `<source>` and any projects labeled `<source>-<study>`
  * Studies listed in `exclude_studies` are skipped (`dlb` or `-dlb`)
* Adds `update_target_label` config (default `true`): when `substitute` is true in the batch configs file, a `<source>-<study>` project uses target `<target>-<study>`; otherwise the target label is used as given
  * If the target project is not found, only that source project is skipped
* `time_interval` is now checked per source project instead of per center group
* `exclude_studies` can now be combined with `include_centers` (only filters projects in that case); `include_centers` and `exclude_centers` remain mutually exclusive
* **Behavior change**: existing configs now also schedule study projects (e.g. `retrospective-form-<study>` → `accepted-<study>`); use `exclude_studies` to skip unwanted studies

## 1.3.0
* Updates to Python 3.12 and switches to use `fw-gear` instead of `flywheel-gear-toolkit` (now deprecated)

## 1.2.0
* Adds support for specifying gear inputs by filename (assumes project-level file)

## 1.1.3
* Rebuilt for ssm-parameter-store update
* Adds option to NOT retry jobs on failure

## 1.1.2
* Adds include_centers config
  
## 1.1.1
* Fixes center mapping key type

## 1.1.0
* Adds retrying failed jobs
* Adds failure notification email
  
## 1.0.0
* Initial version
* Adds this CHANGELOG
