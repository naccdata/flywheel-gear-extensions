"""CSV visitor for reading retrospective form update requests."""

import logging
from typing import Any, Dict, List, Tuple

from configs.ingest_configs import ModuleConfigs
from inputs.csv_reader import CSVVisitor
from nacc_common.field_names import FieldNames
from outputs.error_writer import ErrorWriter
from outputs.errors import missing_field_error

log = logging.getLogger(__name__)


class UpdateRequestCSVVisitor(CSVVisitor):
    """Collects the update request rows from the input CSV file."""

    def __init__(
        self,
        *,
        module: str,
        module_configs: ModuleConfigs,
        id_column: str,
        error_writer: ErrorWriter,
    ) -> None:
        """
        Args:
            module: the module label
            module_configs: ingest configs for the module
            id_column: the participant identifier column (i.e. naccid)
            error_writer: the error writer for the input file
        """
        self.__module = module
        self.__module_configs = module_configs
        self.__error_writer = error_writer
        self.__req_fields = set(module_configs.required_fields)
        self.__req_fields.update(
            [id_column, FieldNames.MODULE, module_configs.date_field]
        )
        self.__rows: List[Tuple[int, Dict[str, Any]]] = []

    @property
    def rows(self) -> List[Tuple[int, Dict[str, Any]]]:
        """Returns the list of (line number, row) read from the CSV file."""
        return self.__rows

    def visit_header(self, header: List[str]) -> bool:
        """Checks that the header has all required fields.

        Args:
            header: the list of header names

        Returns:
            True if the header has all required fields, False otherwise
        """
        if not self.__req_fields.issubset(set(header)):
            self.__error_writer.write(missing_field_error(self.__req_fields))
            return False

        return True

    def visit_row(self, row: Dict[str, Any], line_num: int) -> bool:
        """Collects the row for processing.

        Args:
            row: the dictionary for the row
            line_num: the line number of the row

        Returns:
            True if the row was collected
        """
        self.__rows.append((line_num, row))
        return True
