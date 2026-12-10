"""Mocked classes of common Flywheel-related code for local testing.

Currently mocking is minimal, Flywheel objects in particular should
avoid getting called as much as possible for local testing due to their
complexity.
"""

import copy
import re
from datetime import datetime
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Sequence, Union

from flywheel.file_spec import FileSpec
from flywheel.models.file_entry import FileEntry
from flywheel.rest import ApiException
from pydantic import BaseModel, field_validator

from flywheel_adaptor.flywheel_proxy import FlywheelProxy, ProjectAdaptor


class MockFile(FileEntry):
    """Pydantic to mock a Flywheel file object."""

    def __init__(
        self,
        name: str,
        parent_id: str = "",
        info: Optional[Dict[str, Any]] = None,
        contents: str = "",
        created: Optional[datetime] = None,
        modified: Optional[datetime] = None,
        file_id: str = "",
        acquisition_id: str = "",
    ) -> None:
        info = info if info else {}
        super().__init__(
            name=name,
            info=info,
            file_id=file_id or None,
            parents=MockParents(acquisition=acquisition_id or None),  # type: ignore
        )
        self.contents = contents
        self.created = created if created is not None else datetime.now()
        self.__modified = modified if modified is not None else datetime.now()
        self.__parent_id = parent_id

    # name: str
    # info: Dict[str, Any] = {}
    # contents: str = ""

    @property
    def modified(self):
        return self.__modified

    @field_validator("info", mode="before")
    @classmethod
    def deep_copy_info(cls, info: Dict[str, Any]) -> Dict[str, Any]:
        """We need to deep copy info so it's "separated" from the local
        instance."""
        return copy.deepcopy(info)

    def reload(self, *args, **kwargs):
        return self

    def update_info(self, info: Dict[Any, Any], **kwargs) -> None:
        """Update info object."""
        self.info.update(info)

    def read(self, *args, **kwargs):
        """Read self by basically returning UTF-8 encoded JSON string."""
        return self.contents.encode("utf-8")


class MockProject(BaseModel):
    """Mock Flywheel project object."""

    id: str = "mock-project-id"
    label: str = "mock-project"
    group: str = "mock-group"
    info: Dict[str, Any] = {}

    def reload(self, *args, **kwargs):
        return self


class MockProjectAdaptor(ProjectAdaptor):
    """Mocked class of the ProjectAdaptor."""

    def __init__(
        self,
        label: str,
        files: Optional[Union[dict[str, MockFile], List[FileEntry]]] = None,
        info: Optional[dict[str, Any]] = None,
        group: Optional[str] = None,  # Accept but ignore for compatibility
    ):
        # Set default pipeline_adcid if not provided
        project_info = info if info else {"pipeline_adcid": 123}
        if "pipeline_adcid" not in project_info:
            project_info["pipeline_adcid"] = 123

        # Use provided group or default
        project_group = group if group else "mock-group"

        self._project = MockProject(label=label, group=project_group, info=project_info)  # type: ignore
        self._fw = None  # type: ignore

        # Handle files as either dict or list
        if files is None:
            self.__files: dict[str, FileEntry] = {}
        elif isinstance(files, dict):
            self.__files = files  # type: ignore
        else:
            # Convert list to dict using file names as keys
            self.__files = {file.name: file for file in files}

        self.__label = label

    @property
    def files(self) -> List[FileEntry]:
        """Get files."""
        return list(self.__files.values())

    @property
    def label(self) -> str:
        return self.__label

    @property
    def group(self) -> str:
        return self._project.group

    @property
    def id(self) -> str:
        return self._project.id

    def get_file(self, name: str) -> Optional[FileEntry]:
        """Get the file if it exists."""
        return self.__files.get(name, None)

    def add_file(self, file: FileEntry) -> None:
        self.__files[file.name] = file

    def upload_file(self, file: Union[FileSpec, Dict[str, Any]]) -> None:
        """Add file to files; replacing as needed."""
        if isinstance(file, FileSpec):
            mock_file = MockFile(name=file.name, contents=file.contents)  # type: ignore
            self.__files[file.name] = mock_file
        else:
            mock_file = MockFile(
                name=file["name"], contents=file["contents"], info=file.get("info", {})
            )
            self.__files[file["name"]] = mock_file

    def upload_file_contents(
        self, *, filename: str, contents: str, content_type: str = "text"
    ) -> Optional[FileEntry]:
        """Uploads a file to the project using filename and string contents.

        Args:
            filename: the file name
            contents: the string contents of the file
            content_type: the MIME content type (defaults to "text")

        Returns:
            the uploaded file entry, or None if upload failed
        """
        mock_file = MockFile(name=filename, contents=contents)
        self.__files[filename] = mock_file
        return mock_file

    def get_matching_files(self, query: str) -> List[FileEntry]:
        """Mock implementation of get_matching_files.

        Supports basic filtering by name pattern for QC status logs.
        """
        # Simple implementation: filter by name pattern
        if "qc-status.log" in query:
            return [f for f in self.files if f.name.endswith("_qc-status.log")]
        # Default: return all files
        return self.files

    def subjects(self):
        """Return empty list of subjects for testing."""
        return []

    def find_subject(self, label: str) -> None:
        """Return no matching subject for testing.

        Overrides ProjectAdaptor.find_subject, which reaches into
        `_project.subjects` and is not supported by MockProject.
        """
        return None

    def reload(self, *args, **kwargs):
        return self


class MockParents(BaseModel):
    """Mock parents object for Flywheel containers."""

    session: Optional[str] = None
    acquisition: Optional[str] = None
    subject: Optional[str] = None
    project: Optional[str] = None


class MockParentRef(BaseModel):
    """Mock parent reference."""

    id: str
    type: str = "acquisition"


class MockSession(BaseModel):
    """Mock Flywheel session container."""

    id: str
    label: str
    parents: MockParents = MockParents()

    def reload(self, *args, **kwargs):
        return self


class MockAcquisition(BaseModel):
    """Mock Flywheel acquisition container."""

    model_config = {"arbitrary_types_allowed": True}

    id: str
    label: str
    parents: MockParents
    files: List[FileEntry] = []
    info: Dict[str, Any] = {}
    uploads: List[Any] = []

    def reload(self, *args, **kwargs):
        """Returns a detached copy, like the Flywheel SDK."""
        return self.model_copy(deep=True)

    def update_info(self, info: Dict[str, Any], **kwargs) -> None:
        """Replaces each top-level key of info."""
        self.info.update(info)

    def upload_file(self, file_spec: Any) -> None:
        """Records the upload.

        A same-name upload adds a new version, so every upload is kept
        in order and the last one with a name is its latest version.
        """
        self.uploads.append(file_spec)


class MockFileVersion(BaseModel):
    """Mock of a file version as returned by
    FlywheelProxy.get_file_versions."""

    version: int
    created: datetime


class MockJob:
    """Mock Flywheel job whose state advances on each reload.

    The job starts in the first state of the sequence. Each call to
    reload() moves to the next state, staying in the last one.
    """

    def __init__(
        self,
        job_id: str = "job-1",
        states: Sequence[str] = ("complete",),
        gear_name: str = "test-gear",
        project_id: str = "project-1",
    ) -> None:
        self.id = job_id
        self.retried = None
        self.gear_info = SimpleNamespace(name=gear_name)
        self.parents = SimpleNamespace(project=project_id)
        self.reload_count = 0
        self._states = list(states)

    @property
    def state(self) -> str:
        return self._states[min(self.reload_count, len(self._states) - 1)]

    def reload(self) -> "MockJob":
        self.reload_count += 1
        return self


class MockFlywheelProxy(FlywheelProxy):
    """Mock FlywheelProxy for testing."""

    def __init__(self):
        """Initialize mock proxy."""
        self._containers: Dict[str, Any] = {}
        self._files: Dict[str, Any] = {}
        self._versions: Dict[str, List["MockFileVersion"]] = {}
        self._jobs: List[MockJob] = []

    def add_job(self, job: MockJob) -> None:
        """Registers a job so that find_job(s) and get_job_by_id find it."""
        self._jobs.append(job)

    def get_job_by_id(self, job_id: str) -> Optional[Any]:
        """Gets a registered job by ID, or None."""
        return next((job for job in self._jobs if job.id == job_id), None)

    def find_jobs(self, search_str: str) -> List[Any]:
        """Finds registered jobs matching the `field=|[a,b]` terms of the
        search string, as the server would for the job filters built by
        JobPoll.generate_search_string.

        Only the current state of each job is matched.

        Raises:
            ValueError: if the search has no terms or uses an unknown field
        """
        fields = {
            "state": lambda job: job.state,
            "gear_info.name": lambda job: job.gear_info.name,
            "parents.project": lambda job: job.parents.project,
        }
        terms = re.findall(r"([\w.]+)=\|\[([^\]]*)\]", search_str)
        if not terms:
            raise ValueError(f"No recognized filter terms in search: {search_str!r}")
        unknown = [name for name, _ in terms if name not in fields]
        if unknown:
            raise ValueError(
                f"Unsupported job filter field(s) {unknown} in search: {search_str!r}"
            )
        return [
            job
            for job in self._jobs
            if all(fields[name](job) in values.split(",") for name, values in terms)
        ]

    def find_job(self, search_str: str, **kwargs) -> Optional[Any]:
        """Finds the first registered job matching the search string."""
        jobs = self.find_jobs(search_str)
        return jobs[0] if jobs else None

    def add_file(self, file: Any) -> None:
        """Registers a file so that get_file can find it by file ID."""
        self._files[file.file_id] = file

    def get_file(self, file_id: str) -> Any:
        """Gets a registered file.

        Raises:
            ApiException: with status 404 if the file ID is unknown
        """
        if file_id not in self._files:
            raise ApiException(status=404, reason="Not Found")
        return self._files[file_id]

    def add_file_versions(
        self, file_id: str, versions: List["MockFileVersion"]
    ) -> None:
        """Registers the version history returned by get_file_versions."""
        self._versions[file_id] = versions

    def get_file_versions(self, file_id: str) -> Any:
        """Gets the registered versions of a file.

        Returns:
            the registered versions, or an empty list if none were registered
        """
        return self._versions.get(file_id, [])

    def get_acquisition(self, acquisition_id: str) -> Any:
        """Gets a registered acquisition.

        Raises:
            ApiException: with status 404 if the acquisition is unknown
        """
        if acquisition_id not in self._containers:
            raise ApiException(status=404, reason="Not Found")
        return self._containers[acquisition_id]

    def add_container(self, container_id: str, container: Any) -> None:
        """Add a container to the mock proxy.

        Args:
            container_id: The container ID
            container: The container object
        """
        self._containers[container_id] = container

    def get_container_by_id(self, container_id: str) -> Any:
        """Get a container by ID.

        Args:
            container_id: The container ID

        Returns:
            The container object

        Raises:
            KeyError: If container not found
        """
        if container_id not in self._containers:
            raise KeyError(f"Container {container_id} not found")
        return self._containers[container_id]


def create_mock_file_with_parent(
    name: str,
    parent_id: str,
    info: Optional[Dict[str, Any]] = None,
    contents: str = "",
    created: Optional[datetime] = None,
    modified: Optional[datetime] = None,
) -> MockFile:
    """Create a mock file with parent reference.

    Args:
        name: File name
        parent_id: Parent container ID
        info: File info metadata
        contents: File contents
        created: Creation timestamp

    Returns:
        MockFile with parent reference
    """
    file = MockFile(
        name=name, info=info, contents=contents, created=created, modified=modified
    )
    file.parent_ref = MockParentRef(id=parent_id)  # type: ignore[assignment]
    return file


def create_mock_acquisition_file(
    name: str, file_id: str, acquisition_id: str
) -> MockFile:
    """Create a mock file that has a file ID and an acquisition parent.

    Args:
        name: File name
        file_id: Flywheel file ID
        acquisition_id: ID of the acquisition containing the file

    Returns:
        MockFile with file_id and parents.acquisition set
    """
    return MockFile(name=name, file_id=file_id, acquisition_id=acquisition_id)


def create_mock_project_adaptor(
    label: str = "ingest-form-test",
    group: str = "test-center",
    pipeline_adcid: int = 123,
) -> MockProjectAdaptor:
    """Create a basic mock ProjectAdaptor for simple tests.

    Args:
        label: Project label
        group: Group/center name
        pipeline_adcid: Pipeline ADCID

    Returns:
        MockProject instance configured with the provided parameters
    """
    return MockProjectAdaptor(label=label)
