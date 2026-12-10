"""Strategies for determining when a QC status log was first submitted.

A QC status log is rewritten on every upload, re-upload and QC run, and each
rewrite is a new Flywheel file version. The `created` time of the file entry
describes only the current version, so it is the time of the latest run, not
of the first upload. The history of the file keeps a `created` time for every
version.

A strategy is a callable that takes a log file and returns the time to use as
its submission time.
"""

import logging
from datetime import datetime
from typing import Callable

from flywheel.models.file_entry import FileEntry

from flywheel_adaptor.flywheel_proxy import FlywheelProxy

log = logging.getLogger(__name__)

SubmissionTimeStrategy = Callable[[FileEntry], datetime]


def log_created_time(log_file: FileEntry) -> datetime:
    """Returns the creation time of the current version of the log file.

    Args:
        log_file: the QC status log file

    Returns:
        the `created` time of the file entry
    """
    return log_file.created


class FirstVersionTime:
    """Strategy that returns the creation time of the first file version.

    Falls back to the creation time of the current version, with a
    warning, if the version history cannot be read or does not begin
    with version 1. The result is never later than the creation time of
    the current version.
    """

    def __init__(self, proxy: FlywheelProxy) -> None:
        self.__proxy = proxy

    def __call__(self, log_file: FileEntry) -> datetime:
        """Returns the earlier of the first version and the current version
        creation times.

        Args:
            log_file: the QC status log file

        Returns:
            the submission time for the log file
        """
        try:
            versions = self.__proxy.get_file_versions(log_file.file_id)
            if not versions:
                log.warning(
                    "No version history for %s, using current version time",
                    log_file.name,
                )
                return log_file.created

            first_version = versions[0]
            if first_version.version != 1:
                log.warning(
                    "Version 1 of %s not in expected position, "
                    "using current version time",
                    log_file.name,
                )
                return log_file.created

            return min(first_version.created, log_file.created)
        except Exception as error:
            log.warning(
                "Cannot read version history for %s, using current version time: %s",
                log_file.name,
                error,
            )
            return log_file.created
