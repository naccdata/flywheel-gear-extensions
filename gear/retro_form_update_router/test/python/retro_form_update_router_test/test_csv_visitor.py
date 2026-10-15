"""Tests for the update request CSV visitor."""

from configs.ingest_configs import ModuleConfigs
from outputs.error_writer import ListErrorWriter
from retro_form_update_router_app.csv_visitor import UpdateRequestCSVVisitor

HEADER = [
    "naccid",
    "module",
    "ptid",
    "adcid",
    "visitnum",
    "visitdate",
    "packet",
    "formver",
]


def create_visitor(
    module_configs: ModuleConfigs, error_writer: ListErrorWriter
) -> UpdateRequestCSVVisitor:
    return UpdateRequestCSVVisitor(
        module="UDS",
        module_configs=module_configs,
        id_column="naccid",
        error_writer=error_writer,
    )


class TestUpdateRequestCSVVisitor:
    def test_valid_header(self, uds_module_configs, error_writer):
        visitor = create_visitor(uds_module_configs, error_writer)
        assert visitor.visit_header([*HEADER, "extra"])
        assert not error_writer.has_errors()

    def test_missing_header_fields(self, uds_module_configs, error_writer):
        visitor = create_visitor(uds_module_configs, error_writer)
        assert not visitor.visit_header(
            [field for field in HEADER if field != "naccid"]
        )
        errors = error_writer.errors().list()
        assert len(errors) == 1
        assert errors[0].error_code == "missing-field"

    def test_collects_rows(self, uds_module_configs, error_writer):
        visitor = create_visitor(uds_module_configs, error_writer)
        row = {"naccid": "NACC000001", "module": "uds"}
        assert visitor.visit_row(row, line_num=1)
        assert visitor.rows == [(1, row)]
