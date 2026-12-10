"""Functions for extracting event data from QC status log files."""

import logging
from datetime import datetime
from typing import Optional

from flywheel.models.file_entry import FileEntry

from event_capture.models import SubmitEventData
from nacc_common.data_identification import DataIdentification
from nacc_common.qc_report import extract_visit_keys

log = logging.getLogger(__name__)


def extract_event_from_log(
    log_file: FileEntry, submission_timestamp: Optional[datetime] = None
) -> SubmitEventData | None:
    """Extract event data from a QC status log file.

    Tries two methods to extract visit metadata:
    1. From file.info.visit (newer files created by identifier_lookup)
    2. From filename parsing (older files without metadata)

    Args:
        log_file: The QC status log file to process
        submission_timestamp: the submission time to use. Defaults to the
            creation time of the current version of the file.

    Returns:
        SubmitEventData object if extraction successful, None otherwise
    """
    # Try to get visit metadata from file custom info first (newer files)
    visit_metadata = DataIdentification.from_visit_info(log_file)

    # Fall back to parsing filename if metadata not found (older files)
    if not visit_metadata:
        try:
            visit_metadata = _extract_from_filename(log_file.name)
        except (TypeError, ValueError) as error:
            log.warning(
                f"Could not extract visit metadata from {log_file.name}: {error}"
            )
            return None

    if not visit_metadata:
        log.warning(f"Could not extract visit metadata from {log_file.name}")
        return None

    # Default submission timestamp is the file creation time
    return SubmitEventData(
        visit_metadata=visit_metadata,
        submission_timestamp=submission_timestamp or log_file.created,
    )


def _extract_from_filename(filename: str) -> DataIdentification | None:
    """Extract visit metadata from QC status log filename.

    Uses the standard QC filename pattern from nacc_common.qc_report.
    Parses filenames matching pattern: ptid_date_module_qc-status.log
    Example: 110001_2024-01-15_UDS_qc-status.log

    Args:
        filename: The QC status log filename

    Returns:
        DataIdentification if filename matches pattern, None otherwise

    Raises:
        TypeError: If filename does not match the expected QC log pattern
        ValueError: If extracted fields fail validation
    """
    # Create a mock file object with just the name to use extract_visit_keys
    mock_file = type("obj", (object,), {"name": filename})()

    visit_keys = extract_visit_keys(mock_file)
    return DataIdentification.from_visit_metadata(
        ptid=visit_keys.ptid,
        date=visit_keys.date,
        module=visit_keys.module,
        visitnum=None,  # Not available in filename
        packet=None,  # Not available in filename
    )
