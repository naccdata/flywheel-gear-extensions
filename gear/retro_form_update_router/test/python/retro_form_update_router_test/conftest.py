"""Shared fixtures for retro_form_update_router tests."""

import pytest
from configs.ingest_configs import (
    FormProjectConfigs,
    LabelTemplate,
    ModuleConfigs,
    UploadTemplateInfo,
)
from outputs.error_writer import ListErrorWriter


@pytest.fixture
def uds_module_configs() -> ModuleConfigs:
    return ModuleConfigs(
        initial_packets=["I", "I4"],
        followup_packets=["F"],
        versions=["4.0"],
        date_field="visitdate",
        hierarchy_labels=UploadTemplateInfo(
            session=LabelTemplate(template="FORMS-VISIT-${visitnum}"),
            acquisition=LabelTemplate(template="${module}", transform="upper"),
            filename=LabelTemplate(
                template="${subject}_${session}_${acquisition}.json"
            ),
        ),
        required_fields=[
            "ptid",
            "adcid",
            "visitnum",
            "visitdate",
            "packet",
            "formver",
        ],
    )


@pytest.fixture
def form_configs(uds_module_configs: ModuleConfigs) -> FormProjectConfigs:
    return FormProjectConfigs(
        primary_key="naccid",
        accepted_modules=["UDS"],
        module_configs={"UDS": uds_module_configs},
    )


@pytest.fixture
def error_writer() -> ListErrorWriter:
    return ListErrorWriter(container_id="file-id", fw_path="fw://group/project/file")
