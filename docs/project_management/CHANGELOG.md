# Changelog

All notable changes to this gear are documented in this file.

## 2.7.4
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 2.7.3

* Fixes project mapping to update each center's stored ingest project metadata instead of replacing it, so `redcap-projects` set by other gears are kept while `project-id` and `pipeline-adcid` are still updated

## 2.7.2

* Fixes `get_url` to fetch single SSM parameter by name instead of using path-based lookup (resolves authorization client creation failure)

## 2.7.1

* Fixes `authorization_path` default from `/prod/authorization/api-endpoint` to `/production/authorization/api-endpoint`

## 2.7.0

* Adds authorization resource hierarchy seeding to the project management gear
  * Seeds parent relationships for pipelines, dashboards, and pages via the Authorization Service
  * Enables inherited permissions through OpenFGA computed relations
  * Skips redundant writes when parents already match, reducing unnecessary API calls
  * Gracefully disables seeding when authorization client is unavailable
* Adds `authorization_path` config parameter for specifying the Authorization API endpoint URL via SSM
* Uses center-prefixed resource IDs in hierarchy seeder calls for consistent resource identification

## 2.6.1

* Skips disabled or deleted admin users when assigning admin roles to projects, preventing stale permissions from being propagated

## 2.6.0

* Adds flexible configuration support for page projects with center/study levels
  * Introduces `PageConfig` model to specify per-page levels (center/study), mirroring `DashboardConfig`
  * Pages field now accepts structured configuration with name and level
  * Adds `get_page_configs()` and `get_pages_by_level()` helper methods
  * Maintains backward compatibility with existing string-based page lists
* Fixes `DashboardProjectMetadata` visitor dispatch to correctly call `visit_dashboard_project()` instead of `visit_project()`

## 2.5.1

* Fixes project management failures due to Flywheel exceptions in edge cases related to projects that were not found or permissions assigned to non-users.

## 2.5.0

* Allows primary studies to have distribution datatypes (mixed-mode)
  * Removes restriction that primary studies must be aggregation-only
  * Primary studies can now have both aggregation and distribution datatypes
* Adds `data-freeze` as a new datatype

## 2.4.1

* Fixes distribution projects not being created in center groups for co-enrolled affiliated studies
  * Co-enrollment skip now only applies to aggregation pipelines, allowing distribution projects to be created for each center

## 2.4.0

* Adds flexible configuration support to StudyModel
  - Introduces `DatatypeConfig` model to specify per-datatype modes (aggregation/distribution)
  - Introduces `DashboardConfig` model to specify per-dashboard levels (center/study)
  - Enables mixed-mode studies where different datatypes can have different modes
  - Adds helper methods: `get_datatype_mode()`, `get_datatypes_by_mode()`, `get_dashboard_level()`, `get_dashboards_by_level()`
  - Maintains backward compatibility with existing string-based configurations
  - Automatically migrates legacy study-level mode to datatype-level configuration
* Updates StudyMapper to handle flexible configuration formats
  - Refactors datatype and dashboard processing to use new config models
  - Improves separation of concerns between aggregation and distribution mappers

## 2.3.0

* Adds support for dashboard projects in studies
  - Studies can now define a `dashboards` field with a list of dashboard names
  - Dashboard projects are created for active centers with naming pattern `dashboard-{name}` or `dashboard-{name}-{study_id}`
  - Dashboard projects are tracked in center metadata and included in user authorization
* Adds support for page projects in studies
  - Studies can now define a `pages` field with a list of page names
  - Page projects are created for active centers with naming pattern `page-{name}` or `page-{name}-{study_id}`
  - Page projects are tracked in center metadata and included in user authorization
  - Mirrors dashboard project functionality for study-specific portal pages

## 2.2.1
Fixes loading the input file

## 2.2.0
* Updates to Python 3.12 and switches to use `fw-gear` instead of `flywheel-gear-toolkit` (now deprecated)

## 2.1.10
* Reverts StudyModel.datatypes to List[str]

## 2.1.9
* Adds retrospective-form project to center ingest projects metadata.
  
## 2.1.8
* Adds pipeline ADCID to retrospective project custom info.

## 2.1.7
* Rebuilt for ssm-parameter-store update
* Changes study model so that must assign a "pipeline ADCID" for separate enrollment.

## 2.1.1

* Fixes bug in logging message in study mapping.
  
## 2.1.0

* Changes error handling in pipeline project creation so that it logs errors instead of raising an exception. None of these scenarios imply failure for the gear.
* Refactors project creation in group adaptor combining configuration that had been repeated across center and study group add_project methods.
* Refactors pipeline project creation in study mapping to ensure a common process and avoid awkward divergence.
* Adds flag to study model to indicate whether the study has legacy data, and changes study mapping to use this as indicator to create retrospective pipelines.

## 2.0.1

* Changes study to capture enrollment-pattern for centers within an affiliated study.
* Only creates pipelines for an affiliated study in a center where separate enrollment is designated.
* Moves permission management for study into project and group creation.

## 1.1.1

* Changes `CenterGroup.add_project` so that `project.info.adcid` of the new project is set to the ADCID for the center.
* Updates to read in files with `utf-8-sig` to handle BOM encoding

## 1.0.7

* Update python dependencies

## 1.0.6

* Adds this CHANGELOG
* Fixes an access error in the implementation of the study mapping.
* Replaces the study mapping classes with an implementation of the neglected StudyVisitor abstract class.

## 1.0.2

* [#105](https://github.com/naccdata/flywheel-gear-extensions/pull/105) Fixes error introduced by changing YAML input pattern
    * Removes `get_object_list` method that reads objects from a YAML file

## 1.0.0

* [#101](https://github.com/naccdata/flywheel-gear-extensions/pull/101) Factors out center management gear from project management gear
    * Isolates center group creation in the center management gear
    * Removes center management tasks from the project management gear
* [#103](https://github.com/naccdata/flywheel-gear-extensions/pull/103) Adds study modes
	* Changes project management gear so that it can create studies with different pipeline patterns, namely `aggregation` and `distribution`

## 0.0.32 and earlier

* Undocumented
