"""Entry script for Retrospective Form Update Router."""

import logging
from typing import Optional

from configs.ingest_configs import FormProjectConfigs, load_form_ingest_configurations
from error_logging.error_logger import get_submission_timestamp
from flywheel_adaptor.flywheel_proxy import ProjectAdaptor, ProjectError
from fw_gear import GearContext
from gear_execution.gear_execution import (
    ClientWrapper,
    GearBotClient,
    GearEngine,
    GearExecutionEnvironment,
    GearExecutionError,
    InputFileWrapper,
)
from inputs.context_parser import get_config
from inputs.parameter_store import ParameterError, ParameterStore
from keys.keys import DefaultValues
from outputs.error_writer import ListErrorWriter
from pydantic import ValidationError
from redcap_api.redcap_parameter_store import REDCapParameters

from retro_form_update_router_app.main import run
from retro_form_update_router_app.redcap_requests import (
    UpdateRequestRepository,
    UpdateRequestRepositoryError,
)

log = logging.getLogger(__name__)


class RetroFormUpdateRouterVisitor(GearExecutionEnvironment):
    """Visitor for the Retrospective Form Update Router gear."""

    def __init__(
        self,
        *,
        client: ClientWrapper,
        file_input: InputFileWrapper,
        form_configs_input: InputFileWrapper,
        request_repo: UpdateRequestRepository,
    ):
        """
        Args:
            client: Flywheel SDK client wrapper
            file_input: update requests CSV file wrapper
            form_configs_input: forms module configurations file wrapper
            request_repo: REDCap repository to record update requests
        """
        super().__init__(client=client)
        self.__file_input = file_input
        self.__form_configs_input = form_configs_input
        self.__request_repo = request_repo

    @classmethod
    def create(
        cls, context: GearContext, parameter_store: Optional[ParameterStore] = None
    ) -> "RetroFormUpdateRouterVisitor":
        """Creates a Retrospective Form Update Router execution visitor.

        Args:
            context: The gear context.
            parameter_store: The parameter store
        Returns:
          the execution environment
        Raises:
          GearExecutionError if any expected inputs are missing
        """
        assert parameter_store, "Parameter store expected"

        client = GearBotClient.create(context=context, parameter_store=parameter_store)

        file_input = InputFileWrapper.create(input_name="input_file", context=context)
        assert file_input, "missing expected input, input_file"

        form_configs_input = InputFileWrapper.create(
            input_name="form_configs_file", context=context
        )
        assert form_configs_input, "missing expected input, form_configs_file"

        redcap_param_path: str = get_config(
            gear_context=context,
            key="redcap_parameter_path",
            default="/redcap/aws/retro-form-updates",
        )

        try:
            redcap_params = parameter_store.get_parameters(
                param_type=REDCapParameters, parameter_path=redcap_param_path
            )
        except ParameterError as error:
            raise GearExecutionError(f"Parameter error: {error}") from error

        try:
            request_repo = UpdateRequestRepository.create(redcap_params)
        except UpdateRequestRepositoryError as error:
            raise GearExecutionError(error) from error

        return RetroFormUpdateRouterVisitor(
            client=client,
            file_input=file_input,
            form_configs_input=form_configs_input,
            request_repo=request_repo,
        )

    def __load_form_configs(self, module: str) -> FormProjectConfigs:
        """Loads the form ingest configs and validates the module.

        Args:
            module: the module label

        Returns:
            the form ingest configs

        Raises:
            GearExecutionError if failed to load configs or module not supported
        """
        try:
            form_configs = load_form_ingest_configurations(
                self.__form_configs_input.filepath
            )
        except ValidationError as error:
            raise GearExecutionError(
                "Error reading form configurations file "
                f"{self.__form_configs_input.filename}: {error}"
            ) from error

        if (
            module not in form_configs.accepted_modules
            or not form_configs.module_configs.get(module)
        ):
            raise GearExecutionError(
                f"Unsupported module {module} : {self.__file_input.filename}"
            )

        return form_configs

    def __get_ingest_project(self, retro_project: ProjectAdaptor) -> ProjectAdaptor:
        """Finds the ingest-form project matching the retrospective-form
        project (including any study suffix).

        Args:
            retro_project: the retrospective-form project

        Returns:
            the ingest-form project adaptor

        Raises:
            GearExecutionError if the ingest project not found
        """
        ingest_prj_label = retro_project.label.replace(
            DefaultValues.LEGACY_PRJ_LABEL, DefaultValues.FORM_PRJ_LABEL, 1
        )
        try:
            ingest_project = ProjectAdaptor.create(
                proxy=self.proxy,
                group_id=retro_project.group,
                project_label=ingest_prj_label,
            )
        except ProjectError as error:
            raise GearExecutionError(
                "Error in retrieving ingest project "
                f"{retro_project.group}/{ingest_prj_label}: {error}"
            ) from error

        log.info("Ingest project %s/%s", ingest_project.group, ingest_project.label)
        return ingest_project

    def run(self, context: GearContext) -> None:
        """Runs the Retrospective Form Update Router app.

        Args:
            context: the gear execution context

        Raises:
            GearExecutionError if errors occur while processing the input
        """
        module = self.__file_input.get_module_name_from_file_suffix()
        if not module:
            raise GearExecutionError(
                f"Expect module suffix in input file name: {self.__file_input.filename}"
            )
        module = module.upper()

        form_configs = self.__load_form_configs(module)

        file = self.__file_input.file_entry(context=context)
        retro_project = self.get_project_adaptor(file.parents.project)
        if not retro_project.label.startswith(DefaultValues.LEGACY_PRJ_LABEL):
            raise GearExecutionError(
                f"Gear must run on a {DefaultValues.LEGACY_PRJ_LABEL} project, "
                f"input file is in {retro_project.group}/{retro_project.label}"
            )

        try:
            adcid = retro_project.get_pipeline_adcid()
        except ProjectError as error:
            raise GearExecutionError(error) from error

        ingest_project = self.__get_ingest_project(retro_project)

        gear_name = self.get_gear_name(context, "retro-form-update-router")
        error_writer = ListErrorWriter(
            container_id=file.file_id, fw_path=self.proxy.get_lookup_path(file)
        )

        with open(
            self.__file_input.filepath, mode="r", encoding="utf-8-sig"
        ) as csv_file:
            success = run(
                input_file=csv_file,
                module=module,
                form_configs=form_configs,
                retro_project=retro_project,
                ingest_project=ingest_project,
                adcid=adcid,
                request_repo=self.__request_repo,
                error_writer=error_writer,
                gear_name=gear_name,
                request_timestamp=get_submission_timestamp(file),
            )

        context.metadata.add_qc_result(
            self.__file_input.file_input,
            name="validation",
            state="PASS" if success else "FAIL",
            data=error_writer.errors().model_dump(by_alias=True),
        )
        context.metadata.add_file_tags(self.__file_input.file_input, tags=gear_name)


def main():
    """Main method for Retrospective Form Update Router."""

    GearEngine.create_with_parameter_store().run(gear_type=RetroFormUpdateRouterVisitor)


if __name__ == "__main__":
    main()
