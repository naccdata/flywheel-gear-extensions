"""Tests for the QC log submission time strategies."""

from datetime import datetime, timezone

from event_capture.submission_time import FirstVersionTime, log_created_time
from test_mocks.mock_flywheel import MockFile, MockFileVersion, MockFlywheelProxy

FIRST = datetime(2025, 8, 2, 12, 0, 0, tzinfo=timezone.utc)
CURRENT = datetime(2026, 3, 30, 9, 0, 0, tzinfo=timezone.utc)


def create_log_file() -> MockFile:
    return MockFile(
        name="110001_2025-07-01_uds_qc-status.log",
        file_id="log-1",
        created=CURRENT,
    )


class TestLogCreatedTime:
    def test_returns_current_version_created(self):
        assert log_created_time(create_log_file()) == CURRENT


class TestFirstVersionTime:
    def test_returns_first_version_created(self):
        proxy = MockFlywheelProxy()
        proxy.add_file_versions(
            "log-1",
            [
                MockFileVersion(version=1, created=FIRST),
                MockFileVersion(version=2, created=CURRENT),
            ],
        )

        assert FirstVersionTime(proxy)(create_log_file()) == FIRST

    def test_never_later_than_current_version(self):
        proxy = MockFlywheelProxy()
        proxy.add_file_versions(
            "log-1",
            [
                MockFileVersion(
                    version=1, created=datetime(2027, 1, 1, tzinfo=timezone.utc)
                )
            ],
        )

        assert FirstVersionTime(proxy)(create_log_file()) == CURRENT

    def test_no_versions_falls_back_with_warning(self, caplog):
        proxy = MockFlywheelProxy()

        assert FirstVersionTime(proxy)(create_log_file()) == CURRENT
        assert "No version history" in caplog.text

    def test_first_version_not_version_one_falls_back_with_warning(self, caplog):
        proxy = MockFlywheelProxy()
        proxy.add_file_versions("log-1", [MockFileVersion(version=2, created=FIRST)])

        assert FirstVersionTime(proxy)(create_log_file()) == CURRENT
        assert "not in expected position" in caplog.text

    def test_lookup_error_falls_back_with_warning(self, caplog):
        class FailingProxy(MockFlywheelProxy):
            def get_file_versions(self, file_id: str):
                raise RuntimeError("boom")

        assert FirstVersionTime(FailingProxy())(create_log_file()) == CURRENT
        assert "Cannot read version history" in caplog.text
