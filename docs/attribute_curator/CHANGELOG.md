# Changelog

All notable changes to this gear are documented in this file.

## 1.5.1
* Rebuilt for dependency updates: `flywheel-sdk` 23.0.0, `fw-gear` 0.3.8 and refreshed lockfile (#558, #571, #572)

## 1.5.0

* Updates `nacc-attribute-deriver` to `2.6.0` - adds BDS derived demographics (`NACCSEX`, `NACCLANG`, `NACCLANGX`, `NACCHISP`, `NACCNIHR`, written only for subjects with no UDS visits), DS module informative missingness, and `NACCDS`
* Curates BDS files after UDS (moved from `pass1` to `pass0`), since the BDS demographics depend on whether the subject has UDS visits
* Skips BDS files of participants with UDS visits (UDS always wins), checked before the curation tag so it also applies when not force curating
    * No curation is written, and any curated metadata (`derived`, `resolved`, `affiliate`) and the curation tag left from an earlier run are removed, so the files are not passed on downstream
    * Each skipped file is logged as a warning and the total is logged at the end of the run; skipped files are not curation failures and are not written to `curation-failures.csv`
* Back-propagates the subject-level BDS demographics onto BDS files (participants without UDS visits only, per the above)
* Back-propagates `NACCDS` onto UDS files, alongside `NACCFTD` and `NACCLBDM`
* Applies the V1-3 values for quasi-cross-sectional variables to UDS files only; other modules have their own `FORMVER` numbering (e.g. BDS 1.0) and are no longer treated as UDS V1-3
* BDS files now fail curation when the subject has no NP form (2.6.0 raises an error for `NACCDAGE` instead of setting 999)
    * The failure is reported in `curation-failures.csv` and the file's curation tag is removed, so it is curated again on the next run (e.g. once the NP form has been submitted)
    * NP (`pass2`) is curated before BDS (`pass0`), so an NP form already on the subject is always found
* BDS needs to be re-curated for all subjects, and every subject with DS forms needs to be re-curated so the A1D carry-forward chains through all of their visits

## 1.4.4

* Updates `nacc-attribute-deriver` to `2.5.1` - fixes UDSv4 `FTLD`, `CDOMMEM`, `CDOMATTN` and `OTHCILLIF` falling back to -4 (DED matrix key mismatches), UDSv4 `NACCALZP` and `NACCETPR` values, follow-up `GEN*`/`SEXORN*` checkboxes inheriting boxes from the previous visit, and V1-3 `TOBAC30` being overwritten by the V4 `TOBAC100` gate
* Derived values change for the variables listed above, so curation needs to be re-run over already-curated files to pick them up

## 1.4.3

* Updates `nacc-attribute-deriver` to `2.5.0` - adds `NACCNIHR` and `NACCEDULVL` as quasi-cross-sectional, fixes `NACCLANGX` never resolving for V1-3, stops V4 packets overwriting known cross-sectional values with unknowns, fills NP gate sub-values when the gate is 0, and a round of falsy-zero and UDSv4 diagnosis bugfixes
* Applies the V1-3 values for quasi-cross-sectional variables during back-propagation - files whose own `FORMVER` is below 4 take the value from `subject.info.derived.cross-sectional-v1v3`, while V4 files keep the subject-level value
    * Previously back-propagation wrote a single subject-level value onto every file, so an I4 packet rewrote the participant's V1-3 rows with their V4 answers
    * Files with no readable `FORMVER`, and every variable that is not quasi-cross-sectional, are unaffected
* Fixes previous-record state bleeding from one subject into the next - the curator instance is reused for every subject in a worker process, so the previous record and scope are now cleared at the start of `pre_curate`
    * Affected the first file of a subject when it shared a scope with the last curated file of the preceding subject, which could feed the wrong record to missingness and derived work
* Derived values change for the variables listed above, so curation needs to be re-run over already-curated files to pick them up

## 1.4.2

* Handles Flywheel project reload 404s gracefully so a transient project fetch failure no longer aborts the gear (#502)

## 1.4.1

* Updates `nacc-attribute-deriver` to `2.4.1` - bugfixes and removal of NACCNVST

## 1.4.0

* Updates `nacc-attribute-deriver` to `2.4.0` - adds D1c form variables and various bugfixes related to I4/FVP V4 behavior

## 1.3.11 - 1.3.12

* Updates `nacc-attribute-deriver` to `2.3.6` - fixes bug with checking for legacy NCRAD biomarker rounds

## 1.3.10

* Updates `nacc-attribute-deriver` to `2.3.5` - allows legacy NCRAD biomarker rounds to automatically pass embargo
* Deletes `uds-participant` tag from subjects who had all their UDS visits deleted

## 1.3.7 - 1.3.9

* Updates `nacc-attribute-deriver` to `2.3.4` - includes D1b-relatex bugfixes
* Adds DS scope

## 1.3.6

* Updates `nacc-attribute-deriver` to `2.3.1` - NIAGADS logic tweak

## 1.3.5

* Updates `nacc-attribute-deriver` to `2.3.0`, which requires major updates for full freeze
* Adds NCRAD Biomarker scopes
* Updates to check if metadata has changed, and only updates the file/subject info if so - significantly reduces number of API calls
* Simplifies how back-propagation scopes are defined, and adds cross-module variables to MLST scope

## 1.3.4

* Updates `nacc-attribute-deriver` to `2.2.1`

## 1.3.3

* Updates `nacc-attribute-deriver` to `2.2.0` which has significant refactoring, but minimum change to the gear itself
* Moves file-level `affiliate` to be metadata instead of a tag for better compatibility with the ETL process
* Tweaks to support BDS now being actively curated

## 1.3.2

* Updates `nacc-attribute-deriver` to `2.1.4` for another round of fixes

## 1.3.1

* Updates `nacc-attribute-deriver` to `2.1.3` for B1a support and a multitude of other fixes
* Updates gear to support B1a forms scope
* Updates to pre-compute latest UDS DOB and write to `subject.info.working.cross-sectional.birthmo/birthyr` to account for inconsistent dates across forms. Done here (as opposed to inside the `nacc-attribute-deriver`) because many things rely on DOB being accurate in the first pass
    * In order to support pre-computation across the files, we switch to use a sorted list instead of a heap. In general a sorted list actually makes more sense for how it's being used here anyways.
* Updates to pass center status for cross-module derivations (needed for variables like `NACCACTV`) - as such, gear assumes all files belong to a single center

## 1.3.0

* Updates `nacc-attribute-deriver` to `2.1.2` which updates how the drugs list is mapped
    * Adds `_uds_visitdate` to table for scopes in the same session as an UDS visit to support this
* Updates to report an error when two forms in the same scope have the same visitdate; fails the whole subject
* Refactors scheduling models

## 1.2.1

* Updates `nacc-attribute-deriver` to `2.1.1` which updates how V1 drugs are handled

## 1.2.0

* Updates `nacc-attribute-deriver` to `2.1.0`
    * Reorders COVID/CLS pass to support this
* Optimized through significant refactoring of when and how dataviews are used
    * Instead of creating a heap upfront, iterate over the subjects and run the dataview per subject to **include the file.info data**
        * Significnatly reduces the API calls since we no longer have to reload every single file to get `file.info` (at the cost of more dataviews, but number of subjects is far less than number of files)
            * As a benchmark, the test center went from taking ~2 hours to ~1 hour 20 minutes for curation
        * Reason we don't just query for `file.info` upfront is that it would likely result in memory issues due to size of `file.info`
        * Only loss is we no longer know how many subjects/files we are curating over at the beginning, and is a little slower when only curating a select few subjects since it now iterates over the entire project no matter what (but it is relatively fast to just skip over everything, and in production we will almost always curate all subjects) 
* Untags previously affiliated subjects if their status changes
* Reverts `rxclass_concepts` to being an input file now that Batch Scheduler (`1.2.0+`) can support input files; removes gear's reliancy on the gearbot
* Updates to Python 3.12 and switches to use `fw-gear` instead of `flywheel-gear-toolkit` (now deprecated)

## 1.1.1

* Updates `nacc-attribute-deriver` to `2.0.0`
* Updates to keep track of scope in `ProcessedFile` so it only has to be calculated once
* Updates to handle BDS and COVID scopes

## 1.1.0

* Updates `nacc-attribute-deriver` to `2.0.0rc5`
* Refactors to only push data at end of subject heap in order to reduce number of API calls
* Skip curation of files that failed their scopes' QC metrics to account for some things accidentally getting copied over
* Ensures the curation tag is only applied to files that were successfully curated
* Writes errors to file instead of throwing error and failing gear
* Adds `uds-participant` tag to all UDS subjects

## 1.0.3 - 1.0.5

* RC versions of `nacc-attribute-deriver` to `2.0.0rc*` which handles various minor bugs encountered running on full data

## 1.0.2 / 1.0.1

* Updates `rxclass_concepts` to be pulled from S3

## 1.0.0

* Updates `nacc-attribute-deriver` to `2.0.0rc1`, which introduces major refactoring and the remaining derived variables + missingness support
* Adds additional form scopes. MP required a few additional refactors:
    * Updates to support curating over dicom and nifti files, and expands the `filename_pattern` to `filename_patterns` to support multiple patterns
    * Adds `img_study_date` to use the `file.info.header.dicom.StudyDate` field for image file ordering
    * Adds `file.info._filename` as temporary metadata added to the table for deriver use (needed for curation of images file locators)
* Queries RxClass API for V4+ A4 derived variable calculations, and passes to the deriver through the table under `_rxclass`
    * Adds optional input JSON `rxclass_concepts` to provide cached results to skip querying, since this step takes a while otherwise
* Adds loop for missingness logic
    * Passes the previous record to the deriver to support missingness needs through the table under `_prev_record`
* Updates function names from `pre/post_process` to `pre/post_curate`
* Parameterizes number of workers

## 0.4.4

* Updates `nacc-attribute-deriver` to `1.4.3`, which fixes mutability bug causing subjects with no pre-existing metadata to not have its curation updated (usually result of isolated form without UDS/BDS/MDS visit and thus no enrollment data)

## 0.4.3

* Update to also catch `MissingRequiredError`

## 0.4.2

* Updates `nacc-attribute-deriver` to `1.4.2`, which exposes curation rules by scope
* Updates backpropagation logic to handle NP and UDS-specific derived variables
* Adds CLS, FTLD, and LBD scopes (scope not yet used in `1.4.2` of `nacc-attribute-deriver` and ignored)
* Reports version of the attribute deriver for better tracking
* Updates to pass `subject_table` (FW subject.info) around heap evaluation instead of reloading on every file, reducing API calls
    * Also ensures/enforces subject metadata is not updated until ALL files have been curated
* Compiles regex for faster execution

## 0.4.1

* Updates `nacc-attribute-deriver` to `1.4.1`
* Updates to handle MEDS (scope not yet used in `1.4.1` of `nacc-attribute-deriver` and ignored)
* Adds `debug` argument to reduce verbosity of logging statements
* Splits out scheduler models - updates curation `post_process` to take in `FileModel` instead of string `file_id` so it can access the filename without making an API call

## 0.4.0

* Updates nacc-attribute-deriver to `1.4.0`
* Updates to tag affiliates

## 0.3.2

* Updates how metadata deletions are handled to reduce overhead
* Fixes DictProxy error on reporting failed files

## 0.3.1

* Updates how the SDK client is set for multiprocessing - gives each worker its own instance
* Updates to keep track of files that failed to be curated instead of just immediately dying, and report at end
* Fixes bug with decorator `api_retry` not returning the returned function value

## 0.3.0

* Adds the `historic_apoe` namespace, which requires a 3rd pass category
* Updates `nacc_attribute_deriver` to `1.3.0`, which fixes several bugs found while regression testing
* Refactored to generalize curation/scheduling workflow
* Refactors to support pre/post-processing passes
    * For Form Curator this is used to back-propogate cross-sectional variables

## 0.2.9

* Wraps subject metadata wiping in retry block

## 0.2.8

* Fixes issue where `<container>.delete_info` fails if there is no metadata

## 0.2.7

* Adds ability to blacklist NACCIDs from being curated
* Adds the `ncrad_samples` scope
* Adds configuration to apply a tag to each curated file, and will skip curation on subsequent passes if the file has this tag
* Adds the `force_curate` config option to force curation regardless, which also wipes the curation metadata

## 0.2.6

* Moves the `get_subject` call to beginning of loop to avoid calling it for every file in the same subject-specific heap

## 0.2.5

* Adds retry of 3 on curating file

## 0.2.4

* Updates `nacc_attribute_deriver` to `1.2.2`
* Removes rows from ViewResponseModel where all fields are null
* Fixes issue where multiprocessing was failing silently on exception

## 0.2.3

* Ignores unexpected files instead of throwing an exception.
* Fixes regular expression used to identify curation passes by file name.
* Updates nacc-attribute-deriver to v1.2.1
  
## 0.1.0

* Initial release for curator gear using the nacc-attribute-deriver package.
* Adds this CHANGELOG
  