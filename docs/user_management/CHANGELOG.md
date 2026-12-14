# Changelog

All notable changes to this gear are documented in this file.

## 4.6.1
* When one `auth_email` matches several claimed COmanage persons, registers the person whose Flywheel user has the most recent login, and falls back to the first claimed person if none has logged in. Each such case logs a warning and reports a `DUPLICATE_USER_RECORDS` error event listing the registry IDs and the chosen one (#556, #567)
* Builds Flywheel site URLs from the client host with a shared helper (#566)
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 4.6.0

* Adds `send_error_emails` config option to control error email notifications
  * Defaults to `true`, preserving existing behavior
  * When set to `false`, the gear skips sending the error notification email while still exporting the error CSV and uploading it to the Flywheel project
  * Does not affect the REDCap-disable notification email, which remains independent

## 4.5.2

* Fixes authorization sync failing to revoke a grant the permissions endpoint returns without structured scope
  * The endpoint can return a current grant in a catalog-gap fallback shape (a resource with no study/center/community parents); the sync tried to rebuild a structured resource to revoke it, which the Authorization API rejects for resource types that require a parent, failing the whole batch
  * Stale grants are now revoked by round-tripping the opaque `resourceId` handle the API returned (`type` + `resourceId`) instead of reconstructing a structured identity; new grants continue to be sent with a structured resource

## 4.5.1

* Fixes authorization sync failing to parse the permissions response when a resource has no parent scope
  * The permissions endpoint may return a `dashboard` or `page` resource with its parent fields (study/center/community) all unset — the documented catalog-gap fallback used when the resource catalog cannot resolve them; the shared `common/authorization` client rejected that combination, making the whole `UserPermissions` response unparseable and failing sync for affected users
  * Splits the resource model by role: response parsing uses a permissive `ResourceObject` that accepts an unscoped resource, while write requests use a `ScopedResourceObject` that still validates the parent-field combination locally before a request is sent

## 4.5.0

* Migrates the authorization client and authorization sync to a structured resource contract
  * Grants and revokes now use a server-owned structured `ResourceObject` (flat resource ID plus label) instead of ad hoc `type:resource_id` strings, and sync is keyed on a structured identity
  * Recognizes all model organization types in `ResourceObject`
* Fixes general-scope page grants to be community-scoped so they are no longer over-revoked during center/general sync reconciliation
* Dedupes grant request serialization and removes dead code so single-item and batch paths serialize grants identically

## 4.4.7

* Fixes authorization sync revoking grants that belong to a scope other than the one being reconciled
  * The permissions endpoint returns every grant a user holds across all scopes, but each sync call builds a desired set for only one scope (general, or a single center's studies); diffing that scope's desired set against the user's full current grant set revoked grants from the other scopes — the general sync revoked a user's center grants, and a center sync revoked their general or other-center grants
  * Revocation is now restricted to grants whose scope matches the scope being reconciled, using the structured resource scope the Authorization API returns; grants whose scope the API does not report are never revoked, so the change fails closed rather than over-revoking
* Handles Flywheel project reload 404s gracefully during authorization/processing so a transient reload failure no longer aborts user updates

## 4.4.6

* Fixes authorization sync revoking a user's access to every study except the last one synced
  * Center user authorization sync was processing one study at a time, but each per-study sync queried the user's current grants across all studies, so it revoked the grants added for previously synced studies — leaving the user with access to only the final study
  * Authorization sync now aggregates all of a user's study authorizations into a single desired set, queries current grants once, and applies one batch diff so grants across studies are preserved

## 4.4.5

* Fixes authorization sync using the center group's display label instead of its ID when building resource identifiers
  * Center-scoped resource IDs now use the group ID (a whitespace-free slug) rather than the free-form label (e.g. "South Texas ADRC"), which the Authorization API rejected for containing whitespace
  * Resolves the bulk of the authorization-sync batch failures

## 4.4.4

* Fixes authorization-sync failures caused by the shared `common/authorization` client
  * Tolerates a null `errors` field in the Authorization API batch response (`POST /grants/batch`), which previously made the whole response unparseable and masked the real batch outcome
  * Sanitizes and validates the `type` and `resource_id` fields in grant/revoke/batch request models: strips leading/trailing whitespace and enforces that the combined `type:resource_id` length is between 3 and 255 characters, so malformed resource objects are caught locally instead of surfacing as opaque server-side errors

## 4.4.3

* Fixes `portal_url_path` default from `/prod/flywheel/portal` to `/prod/flywheel/portal/url` to match actual SSM parameter name
* Detects orphan ORCiD claim records (oidcsub present but no email) during active user processing
  * Prevents users with incomplete ORCiD claims from being enqueued as unclaimed
  * Reports an incomplete-claim event for support visibility
* Uses `is_unclaimed()` instead of `is_claimed()` for bad-claim indexing in `UserRegistry`

## 4.4.2

* Fixes `get_url` to fetch single SSM parameter by name instead of using path-based lookup (resolves authorization client creation failure)

## 4.4.1

* Fixes `authorization_path` default from `/prod/authorization/api-endpoint` to `/production/authorization/api-endpoint`

## 4.4.0

* Adds authorization sync to the user management pipeline
  * Syncs user permission grants to the Authorization Service after Flywheel role assignment
  * Translates Flywheel activity/role pairs into Authorization Service grant operations
  * Supports both center-scoped (study) and general authorizations
  * Gracefully disables sync when authorization client is unavailable
* Adds `authorization_path` config parameter for specifying the Authorization API endpoint URL via SSM

## 4.3.3

* Fixes case-sensitive email matching in `UserRegistry` that caused duplicate skeleton records
  * Email lookup index now uses case-insensitive keys (RFC 5321 compliance)
  * `has_email` method now compares emails case-insensitively
  * Original email casing is preserved on all stored records and COManage API calls
  * Resolves issue where differing capitalization (e.g., `First.Last@...` vs `first.last@...`) led to missed matches and unnecessary skeleton creation

## 4.3.2

* Skips REDCap role unassignment for users who have no role assignment in a project
  * Checks `export_user_role_assignments` before attempting to unassign, avoiding unnecessary API calls
  * No longer emits misleading success events for projects where the user was never assigned a role
  * Reduces noise in the REDCap disable notification email sent to support staff
  * Handles `REDCapConnectionError` from the membership check gracefully without blocking the disable flow
* Bumps `redcap_api` to 0.3.0
* Fixes flaky Hypothesis test in CLARiTI role property tests (slow `from_regex` strategy)

## 4.3.1

* Handles empty user list gracefully instead of failing with an error
  * Incremental pull-directory runs can produce empty user files, which is now expected
  * Logs an informational message and exits successfully when no users are present
  * Skips unnecessary infrastructure setup (COManage, SES, registry) for empty inputs
* Adds `__len__` method to `UserQueue` for queue size checks

## 4.3.0

* Adds inactive user disable flow across Flywheel, COmanage, and REDCap
  * Disables matching Flywheel users when a directory entry is marked inactive
  * Suspends matching COmanage registry persons with dry-run support
  * Removes REDCap role assignments from all REDCap projects across all centers
  * Each step is independent — failure of one does not block the others
* Adds automatic re-enable of previously suspended COmanage users when they reappear as active in the directory
* Adds summary notification email to support staff listing REDCap projects that need manual user suspension
* Adds service-specific event categories for disable actions: Flywheel User Disabled, COmanage User Suspended, REDCap User Disabled
* Adds `find_user_by_email` and `disable_user` to `FlywheelProxy`
* Adds `suspend` and `re_enable` to `UserRegistry` with dry-run support

## 4.2.2

* Rebuilt for updated common libraries (adds `data-freeze` datatype, relaxes primary study mode restriction)

## 4.2.1

* Removes domain-only near-miss detection from blocking skeleton creation, reducing false positives at large institutions
* Requires name match (combined signal or name-only) before flagging a near-miss candidate
* Filters self-matches from near-miss detection where case-insensitive email matches identify the user's own registry record
* Changes near-miss event emission to only report combined signal and name-only categories, suppressing pure domain-only rows

## 4.2.0

* Adds domain-aware near-miss detection to identify potential duplicate registry records by parent domain
* Adds name-based near-miss detection to find candidates by normalized full name
* Adds wrong-IdP detection to identify users who claimed via fallback IdP instead of their institutional IdP
* Adds multi-email skeleton creation, passing both auth and contact emails when creating registry records
* Adds optional `domain_config_file` gear input for domain relationship and IdP configuration
* Adds `DomainRelationshipConfig` and `IdPDomainConfig` models for configurable domain resolution
* Adds new event categories: Domain Near-Miss, Name Near-Miss, Combined Signal Near-Miss, Wrong IdP Selection
* Adds parent-domain and normalized-name index lookups in `UserRegistry` for fallback matching

## 4.1.1

* Fixes 409 error handling in project lookup when gear account lacks access to an existing project
  * Logs a clear permissions warning instead of a misleading "Failed to create project" error
* Adds project caching in GroupAdaptor to avoid repeated API calls for the same project during a single gear execution

## 4.1.0

* Implements general authorization support for non-center-specific resources
  * Enables users to receive Flywheel project access for ADRC Portal pages based on directory permissions
  * Processes page resources and assigns roles to page stub projects in nacc admin group
  * Collects error events for missing projects and authorization map entries
  * Continues processing when errors occur, preventing single failures from blocking other authorizations
* Implements dashboard authorization support for study-specific dashboards
  * Enables users to receive Flywheel project access for dashboard resources based on directory permissions
  * Processes dashboard resources and assigns roles to dashboard stub projects in center groups
  * Completes authorization flow for dashboard resources parsed in version 4.0.0
* Adds name whitespace stripping to `PersonName` and `RegistryPerson` models
  * Adds field validator to `PersonName` to strip whitespace from first_name and last_name
  * Adds whitespace stripping in `RegistryPerson.from_name_and_email()` and `primary_name()` property
  * Provides defense-in-depth to ensure names are normalized throughout the system
  * Prevents issues with name matching in COManage registry and Flywheel when REDCap data contains trailing spaces

## 4.0.3

* Fixes Path type handling in input file path retrieval
  * Wraps `context.config.get_input_path()` return values with `Path()` to ensure Path objects
  * Resolves `AttributeError: 'str' object has no attribute 'stem'` when generating error filenames
  * Addresses type mismatch where `fw-gear` library returns strings despite Path type hint

## 4.0.2

* Fixes user entry validation to correctly handle polymorphic user types
  * Updates `UserEntryList` to use union type `list[CenterUserEntry | ActiveUserEntry | UserEntry]`
  * Removes incorrect conditional logic that assumed all active users are center users
  * Enables Pydantic to automatically discriminate between user types based on fields present
  * Allows active users without center affiliation (missing `org_name`, `adcid`, `study_authorizations`) to validate as `ActiveUserEntry`
* Fixes authorization role assignment to prevent `read-only` from overriding custom roles
  * Modifies `AuthMap.__get_roles` to exclude `read-only` from view activities when submit-audit roles are present
  * Prevents Flywheel tools issue where `read-only` role overrides custom roles like `upload` and `curate`
  * Fixes logic bug where empty `submit_roles` list was blocking all view role assignments

## 4.0.1

* Skipped

## 4.0.0

* **BREAKING CHANGE**: Refactors user entry model hierarchy to support general authorizations
  * Renames `ActiveUserEntry` to `CenterUserEntry` for center-affiliated users
  * Creates new `ActiveUserEntry` base class for users with general authorizations
  * Changes `CenterUserEntry` to extend `ActiveUserEntry` and adds `study_authorizations` field
  * Removes `RegisteredUserEntry` class - registration state now tracked via `registry_person` field
* Adds support for general (non-study-specific) authorizations
  * Introduces `Authorizations` model for general resource access
  * Adds `PageResource` and `DashboardResource` types alongside existing `DatatypeResource`
  * Enables authorization parsing for web pages and dashboards at general and study scopes
* Refactors authorization field naming in `DirectoryAuthorizations` for clarity
  * Renames fields to follow pattern: `{scope}_{resource_type}_{resource_name}_access_level`
  * Changes datatype fields (e.g., `adrc_enrollment_access_level` → `adrc_datatype_enrollment_access_level`)
  * Splits `web_report_access` checkbox into separate `general_page_web_access_level` and `adrc_dashboard_reports_access_level`
  * Adds dashboard fields (e.g., `clariti_dashboard_pay_access_level`, `clariti_dashboard_ror_access_level`)
* Improves `StudyAccessMap` to handle multiple resource types
  * Adds `add_general_access()` method for general authorizations
  * Renames `add()` to `add_study_access()` for clarity
  * Adds `get_authorizations()` for general authorizations and `get_study_authorizations()` for study-specific
  * Changes internal storage from `access_level_map` to `study_access_level_map`
* Enhances user registration workflow
  * Changes registration from creating new object to mutating existing entry via `register()` method
  * Stores full `RegistryPerson` object instead of just registry ID string
  * Adds `is_registered` property and `registry_id` property for cleaner access
  * Adds `set_fw_user()` method to attach Flywheel user object to entry
* Refactors user processing pipeline
  * Splits `UpdateUserProcess` into general user updates and `UpdateCenterUserProcess` for center-specific logic
  * Changes process signatures to use `ActiveUserEntry` instead of `RegisteredUserEntry`
  * Adds validation checks for registered state before processing
  * Improves separation of concerns between general and center user authorization
* Adds robust field parsing for authorization resources
  * Implements `__handle_datatype_resource()`, `__handle_page_resource()`, and `__handle_dashboard_resource()` methods
  * Adds support for multi-token resource names converted to kabob-case
  * Improves genetic datatype expansion to multiple studies (NCRAD, GWAS, etc.)
* Improves validation and error handling
  * Adds `convert_adcid()` validator to handle empty strings and "NA" values
  * Makes `adcid` field optional to support non-center users
  * Adds validators for web access and ADRC reports access levels from checkbox field
  * Removes `complete` field requirement from directory authorizations
* Updates gear entry point to use `CenterUserEntry` instead of `ActiveUserEntry` for active users

## 3.4.1

* Improves error notification emails with clickable project links
* Adds project name in format `group/project` (e.g., `nacc/user-admin`) to error notifications
* Adds direct URL link to project in Flywheel for easier access to error CSV files
* Populates `center_id` and `registry_id` columns in error CSV when data is available

## 3.4.0

* Updates to Python 3.12 and switches to use `fw-gear` instead of `flywheel-gear-toolkit` (now deprecated)
* Changes error notification system to export errors to CSV file instead of sending large email notifications
* Adds CSV export functionality that creates `{input-filename}-errors.csv` with detailed error information
* Replaces consolidated email notifications with simple notification email that references the CSV file
* Improves scalability by avoiding AWS SES message size limits for large error sets
* Provides downloadable error reports that can be reviewed in spreadsheet applications

## 3.3.0

* Adds automatic notification batching to handle large error notifications
* Splits notifications exceeding AWS SES 256 KB limit into multiple emails
* Adds batch indicators (e.g., "batch 1/3") to batched notifications
* Prevents notification failures when processing many users with errors

## 3.2.2

* Fixes email notification template to display affected user count and list
* Adds `affected_users_count` field to notification data model
* Updates AWS SES template documentation with correct variable names
* Adds section to list individual affected user emails in notifications

## 3.2.1

* Consolidates notification parameter configuration to use single path `/prod/notifications`
* Updates `NotificationParameters` to include both `sender` and `support_emails` as required fields
* Renames `sender_path` parameter to `notifications_path` in manifest
* Removes redundant `support_emails_path` parameter

## 3.2.0

* Adds automated error notification system with consolidated email notifications to support staff
* Adds event collection and categorization for user processing errors
* Adds support for configurable support email addresses via Parameter Store
* Adds integration tests for error handling scenarios

## 3.1.1

* Rebuilt for comanage API changes
  
## 3.1.0

* Change how redcap project authorizations are checked so that each project is checked.
* Change logging so that only logs when user authorizations match no redcap project submission activity.

## 3.0.4

* Fixes check for REDCap authorizations
* Adds authorization application for distribution projects

## 3.0.3

* Fixes contains check for authorizations
* Improves log output of user authorizations

## 3.0.2

* Makes changes to reflect changes to the authorization scheme in the NACC directory. Adds handling of authorizations for particular studies, and expands the allowed data types.
  
## 2.1.2

* Rebuilt for ssm-parameter-store update
* Updates to use new center metadata structure for studies
  
## 2.1.0

* Changes authorization mapping lookup so that authorization rules will match a study qualified project if only general pipeline rules are defined.

## 2.0.0

* Changes check for claimed record by relaxing requirement that record includes an OIDC asserted email address.
* Updates to read in files with `utf-8-sig` to handle BOM encoding
* Add error handling for CoManageMessage validation errors in user registry.
* Add error handling for RegistryError errors in user management gear.

## 1.4.10

* Updates to use redcap_api-0.1.1
  
## 1.4.9

* Updates to pull REDCap API code from library instead
* Fixes an error pulling the full list of coperson records when the record count
  is a multiple of the page size.

## 1.4.8

* Find the SSO authentication email from claimed registry record
  
## 1.4.6

* Enable automated REDCap user management based on the permissions set in NACC directory

## 1.4.4

* Change so only enqueues a user entry in created-user queue immediately after creation.
  Prevents multiple emails to users who haven't logged in.

## 1.4.3

* Enable sending "user created" email when "none" is selected for notifications.
* Update python dependencies.
  
## 1.4.2

* Remove premature "changing email" logging

## 1.4.1

* Remove "user has not logged in" logging

## [1.4.0](https://github.com/naccdata/flywheel-gear-extensions/pull/114)

* Changes user management to implement discrete processes over queues of user
  entries from the NACC directory.
* Adds modes for follow-up notifications: send none, send by date, send all.
* Disables REDCap user management
* Adds error handling when adding a user fails in FW
* Adds this CHANGELOG

##

## 1.1.4 and earlier

* Undocumented
