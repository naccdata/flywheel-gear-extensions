# Batch Scheduler

Schedule batch runs of another utility/analysis gear on the list of centers retrieved from NACC group metadata project.

### Logic
1. Pulls the current list of centers from nacc/metadata project custom information
2. Selects the qualified centers
   - If `include_centers` is specified in gear configs, use only those centers (cannot be combined with `exclude_centers`)
   - Otherwise, exclude any centers or studies specified in gear configs `exclude_centers` or `exclude_studies` lists
   - `exclude_studies` can be combined with `include_centers`; the included centers are used as given and `exclude_studies` only filters projects (step 3)
3. Adds the qualified projects in each center to a batch pool
   - Source projects: the project labeled `<source>` and any study projects labeled `<source>-<study>`, except studies listed in `exclude_studies` (e.g. `dlb` or `-dlb` skips `retrospective-form-dlb`)
   - If a valid `time_interval` specified in gear configs, skip the source projects which have a successful run of the specified gear within that time interval
   - Target projects: if `update_target_label` is true (default) and `substitute` is true in `batch_configs_file`, a study source project `<source>-<study>` uses target `<target>-<study>`; otherwise the `target` label is used as given. If the target project is not found, that source project is skipped
   - In `files` batch mode, source projects with no acquisition files are skipped
4. Trigger the specified utility/analysis gear on batches of projects
   - Number of projects to include in a batch is determined by `batch_mode` and `batch_size` configs in specified in `batch_configs_file`
5. Repeat 4 until the batch pool is empty


### Environment
This gear uses the AWS SSM parameter store, and expects that AWS credentials are available in environment variables (`AWS_SECRET_ACCESS_KEY`, `AWS_ACCESS_KEY_ID`, `AWS_DEFAULT_REGION`) within the Flywheel runtime.


### Running
This gear can only be run in NACC admin group. Set `dry_run` = `True` to just print the list of qualified centers.

### Inputs
**batch_configs_file**: A JSON file with batch run configurations. 
```json
{
    "source": "retrospective-form",
    "target": "accepted",
    "substitute": true,
    "batch_mode": "files",
    "batch_size": 10000,
    "gear_name": "test-gear",
    "gear_configs": {
        "debug": false,
        "source_id": "{{source}}",
        "target_id": "{{target}}",
        "tag": "test-passed"
    }
}
```
- source: Flywheel source project label to trigger the utility/analysis gear
- target (optional): Flywheel target project label, if required by the gear to be triggered
- substitute: Whether to substitute source project and target project ids in utility/analysis gear configs. Default is `false`
- batch_mode: ['projects', 'files'], if set to `projects` count the projects, else count the acquisition files to compute the batch size
- batch_size: Max number of projects/files to include for a batch
- gear_name: Name of the utility/analysis gear to be triggered
- gear_configs: Configs for the utility/analysis gear to be triggered

 
### Configs
Batch Scheduler gear configs are defined in [manifest.json](../../gear/batch_scheduler/src/docker/manifest.json).
