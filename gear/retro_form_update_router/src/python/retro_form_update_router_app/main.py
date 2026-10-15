"""Defines Retrospective Form Update Router."""

import logging
from datetime import datetime
from typing import TextIO

from configs.ingest_configs import FormProjectConfigs
from flywheel_adaptor.flywheel_proxy import ProjectAdaptor
from inputs.csv_reader import read_csv
from outputs.error_writer import ListErrorWriter

from retro_form_update_router_app.csv_visitor import UpdateRequestCSVVisitor
from retro_form_update_router_app.redcap_requests import UpdateRequestRepository

log = logging.getLogger(__name__)


def run(
    *,
    input_file: TextIO,
    module: str,
    form_configs: FormProjectConfigs,
    retro_project: ProjectAdaptor,
    ingest_project: ProjectAdaptor,
    adcid: int,
    request_repo: UpdateRequestRepository,
    error_writer: ListErrorWriter,
    gear_name: str,
    request_timestamp: datetime,
) -> bool:
    """Runs the Retrospective Form Update Router process.

    Args:
        input_file: the input CSV file stream with update requests
        module: the module label
        form_configs: form ingest configs
        retro_project: the retrospective-form project (gear runs on)
        ingest_project: the ingest-form project of the same center/study
        adcid: the center ADCID
        request_repo: REDCap repository to record update requests
        error_writer: error writer for the input file
        gear_name: gear name
        request_timestamp: timestamp of the update request (input file)

    Returns:
        True if all requests in the input file were processed without errors
    """
    module_configs = form_configs.module_configs[module]

    visitor = UpdateRequestCSVVisitor(
        module=module,
        module_configs=module_configs,
        id_column=form_configs.primary_key,
        error_writer=error_writer,
    )
    success = read_csv(
        input_file=input_file,
        error_writer=error_writer,
        visitor=visitor,
        clear_errors=True,
    )
    if not success:
        return False

    log.info(
        "Read %s %s update requests for ADCID %s, requested at %s",
        len(visitor.rows),
        module,
        adcid,
        request_timestamp,
    )

    # TODO: process the update requests in stages 2-4
    # (retro_project, ingest_project, request_repo and gear_name are used there)

    return success
