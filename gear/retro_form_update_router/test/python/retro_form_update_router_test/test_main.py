"""Tests for the retro_form_update_router main run method."""

from datetime import datetime, timezone
from io import StringIO
from unittest.mock import MagicMock

from configs.ingest_configs import FormProjectConfigs
from outputs.error_writer import ListErrorWriter
from retro_form_update_router_app.main import run

CSV_HEADER = "naccid,module,ptid,adcid,visitnum,visitdate,packet,formver\n"
CSV_ROW = "NACC000001,uds,adrc1010,42,1,2010-01-15,I,3.0\n"


def run_with_input(
    content: str, form_configs: FormProjectConfigs, error_writer: ListErrorWriter
) -> bool:
    return run(
        input_file=StringIO(content),
        module="UDS",
        form_configs=form_configs,
        retro_project=MagicMock(),
        ingest_project=MagicMock(),
        adcid=42,
        request_repo=MagicMock(),
        error_writer=error_writer,
        gear_name="retro-form-update-router",
        request_timestamp=datetime(2026, 10, 15, tzinfo=timezone.utc),
    )


class TestRun:
    def test_reads_requests(self, form_configs, error_writer):
        assert run_with_input(CSV_HEADER + CSV_ROW, form_configs, error_writer)
        assert not error_writer.has_errors()

    def test_empty_file(self, form_configs, error_writer):
        assert not run_with_input("", form_configs, error_writer)
        assert error_writer.has_errors()

    def test_missing_required_columns(self, form_configs, error_writer):
        content = "naccid,module,ptid\nNACC000001,uds,adrc1010\n"
        assert not run_with_input(content, form_configs, error_writer)
        assert error_writer.has_errors()
