"""Shared test helpers for the form scheduler tests."""

import json
from typing import List, Optional

from flywheel.models.file_entry import FileEntry

from test_mocks.mock_flywheel import MockFile, MockProjectAdaptor


class MockProjectAdaptorForQueue(MockProjectAdaptor):
    """Extended MockProject for FormSchedulerQueue integration testing."""

    def __init__(
        self,
        label: str,
        project_id: str = "project-123",
        group: str = "dummy-center",
        pipeline_adcid: int = 42,
        files: Optional[List[FileEntry]] = None,
    ):
        super().__init__(label)
        self.__project_id = project_id
        self.__group = group
        self._pipeline_adcid = pipeline_adcid
        if files:
            for file in files:
                self._MockProjectAdaptor__files[file.name] = file  # type: ignore

    @property
    def id(self) -> str:
        return self.__project_id

    @property
    def group(self) -> str:
        return self.__group

    @property
    def project(self):
        """Return self as project for compatibility."""
        return self

    def get_pipeline_adcid(self) -> int:
        """Get pipeline ADCID."""
        return self._pipeline_adcid

    def iter_files(self, **kwargs):
        """Iterate over files with optional filtering."""
        file_filter = kwargs.get("filter")
        if file_filter:
            return filter(file_filter, self.files)
        return iter(self.files)

    def read_dataview(self, view):
        """Mock dataview reading for finalization pipeline."""

        # Return empty result for simplicity in integration tests
        class MockResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self):
                return json.dumps({"data": []}).encode()

        return MockResponse()


class MockFileForQueue(MockFile):
    """Extended MockFile that handles tag operations for queue testing."""

    def __init__(self, *args, **kwargs):
        # Extract tags before calling super().__init__
        tags = kwargs.pop("tags", [])
        super().__init__(*args, **kwargs)
        self.tags = tags

    def delete_tag(self, tag, **kwargs):
        """Mock delete_tag method."""
        if tag in self.tags:
            self.tags.remove(tag)

    def reload(self, *args, **kwargs):
        """Mock reload method."""
        return self
