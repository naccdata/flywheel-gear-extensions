"""Tests for building the Flywheel site URL from the client host."""

from unittest.mock import Mock

import pytest

from gear_execution.gear_execution import (
    ClientWrapper,
    GearExecutionError,
    get_site_url,
)


class TestGetSiteUrl:
    """Tests for get_site_url."""

    @pytest.mark.parametrize(
        "host,expected",
        [
            # form produced by the SDK from an API key
            ("https://naccdata.flywheel.io:443/api", "https://naccdata.flywheel.io"),
            # no port, ends in characters that rstrip("/api") would remove
            ("https://host.example.ai/api", "https://host.example.ai"),
            ("https://flywheel.naccdata.org/api", "https://flywheel.naccdata.org"),
            ("https://flywheel.naccdata.org/api/", "https://flywheel.naccdata.org"),
            ("https://flywheel.naccdata.org", "https://flywheel.naccdata.org"),
            # non-default ports are kept
            (
                "https://flywheel.example.org:8443/api",
                "https://flywheel.example.org:8443",
            ),
            ("http://localhost:8080/api", "http://localhost:8080"),
            # default port for http
            ("http://localhost:80/api", "http://localhost"),
        ],
    )
    def test_site_url(self, host: str, expected: str):
        assert get_site_url(host) == expected

    @pytest.mark.parametrize("host", ["", "naccdata.flywheel.io", "/api"])
    def test_invalid_host(self, host: str):
        with pytest.raises(GearExecutionError):
            get_site_url(host)


class TestClientWrapperSiteUrl:
    """Tests for ClientWrapper.site_url."""

    def test_site_url_from_client_host(self):
        client = Mock()
        client.api_client.configuration.host = "https://naccdata.flywheel.io:443/api"

        assert ClientWrapper(client=client).site_url == "https://naccdata.flywheel.io"
