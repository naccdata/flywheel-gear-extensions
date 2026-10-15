"""Tests for the update request REDCap repository."""

from unittest.mock import MagicMock, patch

import pytest
from redcap_api.redcap_connection import REDCapConnectionError
from retro_form_update_router_app.redcap_requests import (
    UpdateRequestRepository,
    UpdateRequestRepositoryError,
)

PARAMETERS = {"url": "https://redcap.example.org/api/", "token": "token"}
PROJECT_CREATE = "retro_form_update_router_app.redcap_requests.REDCapProject.create"


class TestUpdateRequestRepository:
    def test_create(self):
        redcap_project = MagicMock()
        with patch(PROJECT_CREATE, return_value=redcap_project):
            repo = UpdateRequestRepository.create(PARAMETERS)  # type: ignore

        assert repo.redcap_project == redcap_project

    def test_create_connection_error(self):
        with (
            patch(PROJECT_CREATE, side_effect=REDCapConnectionError("unavailable")),
            pytest.raises(UpdateRequestRepositoryError),
        ):
            UpdateRequestRepository.create(PARAMETERS)  # type: ignore
