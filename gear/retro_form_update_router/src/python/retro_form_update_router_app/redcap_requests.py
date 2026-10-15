"""Defines the REDCap repository for retrospective form update requests."""

import logging

from redcap_api.redcap_connection import REDCapConnection, REDCapConnectionError
from redcap_api.redcap_parameter_store import REDCapParameters
from redcap_api.redcap_project import REDCapProject

log = logging.getLogger(__name__)


class UpdateRequestRepositoryError(Exception):
    """Exception class for update request repository errors."""


class UpdateRequestRepository:
    """Repository for update requests recorded in the REDCap project."""

    def __init__(self, redcap_project: REDCapProject) -> None:
        """
        Args:
            redcap_project: the REDCap project to record update requests
        """
        self.__redcap_project = redcap_project

    @classmethod
    def create(cls, parameters: REDCapParameters) -> "UpdateRequestRepository":
        """Connects to the REDCap project with the given parameters.

        Loading the project info verifies the connection, so a REDCap outage
        is detected before processing any requests.

        Args:
            parameters: REDCap project credentials

        Returns:
            the update request repository

        Raises:
            UpdateRequestRepositoryError if failed to connect to the project
        """
        try:
            redcap_project = REDCapProject.create(
                REDCapConnection.create_from(parameters)
            )
        except REDCapConnectionError as error:
            raise UpdateRequestRepositoryError(
                f"Failed to connect to update requests REDCap project: {error}"
            ) from error

        log.info(
            "Connected to update requests REDCap project %s - %s",
            redcap_project.pid,
            redcap_project.title,
        )

        return UpdateRequestRepository(redcap_project)

    @property
    def redcap_project(self) -> REDCapProject:
        """Returns the REDCap project."""
        return self.__redcap_project
