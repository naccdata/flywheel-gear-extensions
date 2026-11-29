"""Tests for batch scheduler project selection."""

from types import SimpleNamespace
from typing import Dict, List, Optional
from unittest.mock import MagicMock, patch

import pytest
from flywheel.rest import ApiException

from batch_scheduler_app.main import (
    find_source_projects,
    normalize_studies,
    resolve_target,
    run,
)
from gear_execution.gear_trigger import BatchRunInfo


def make_project(group: str, label: str, num_files: int = 5) -> SimpleNamespace:
    """Create a fake Flywheel project."""
    return SimpleNamespace(
        id=f"{group}-{label}-id",
        label=label,
        group=group,
        stats=SimpleNamespace(number_of=SimpleNamespace(acquisition_files=num_files)),
    )


def make_proxy(projects: List[SimpleNamespace]) -> MagicMock:
    """Create a mock proxy over the given projects.

    `find_projects_with_pattern` returns all projects in the group,
    emulating a loose prefix match; `lookup` resolves `group/label`
    exactly.
    """
    by_path: Dict[str, SimpleNamespace] = {f"{p.group}/{p.label}": p for p in projects}

    def find(pattern: str, group_id: Optional[str] = None):
        prefix = pattern.lstrip("^")
        return [
            p for p in projects if p.group == group_id and p.label.startswith(prefix)
        ]

    def lookup(path: str):
        if path not in by_path:
            raise ApiException(status=404, reason=f"{path} not found")
        return by_path[path]

    proxy = MagicMock()
    proxy.find_projects_with_pattern.side_effect = find
    proxy.lookup.side_effect = lookup
    return proxy


def make_configs(
    target: Optional[str] = "accepted",
    batch_mode: str = "files",
    substitute: bool = True,
) -> BatchRunInfo:
    return BatchRunInfo.model_validate(
        {
            "source": "retrospective-form",
            "target": target,
            "substitute": substitute,
            "batch_mode": batch_mode,
            "batch_size": 100000,
            "gear_name": "test-gear",
            "gear_configs": {"source_id": "{{source}}", "target_id": "{{target}}"},
        }
    )


def run_pool(
    proxy: MagicMock,
    centers: List[str],
    configs: BatchRunInfo,
    exclude_studies: Optional[List[str]] = None,
    update_target_label: bool = True,
) -> Dict[str, str]:
    """Run the scheduler and return the {source label: target label} pool."""
    with patch(
        "batch_scheduler_app.main.schedule_batch_copy", return_value=None
    ) as schedule:
        run(
            proxy=proxy,
            centers=centers,
            time_interval=-1,
            batch_configs=configs,
            sender_email="sender@example.com",
            target_emails=["target@example.com"],
            retry_jobs=False,
            dry_run=False,
            exclude_studies=exclude_studies,
            update_target_label=update_target_label,
        )

    if not schedule.called:
        return {}

    pool = schedule.call_args.kwargs["centers"]
    return {
        f"{e.source.group}/{e.source.label}": f"{e.target.group}/{e.target.label}"
        for e in pool
    }


@pytest.fixture
def center_projects() -> List[SimpleNamespace]:
    return [
        make_project("alpha", "retrospective-form"),
        make_project("alpha", "retrospective-form-dlb"),
        make_project("alpha", "retrospective-form-ftld"),
        make_project("alpha", "retrospective-formx"),
        make_project("alpha", "accepted"),
        make_project("alpha", "accepted-dlb"),
        make_project("alpha", "accepted-ftld"),
    ]


class TestNormalizeStudies:
    def test_strips_hyphens_and_blanks(self):
        assert normalize_studies(["dlb", "-ftld", " -leads ", ""]) == {
            "dlb",
            "ftld",
            "leads",
        }


class TestFindSourceProjects:
    def test_finds_primary_and_study_projects(self, center_projects):
        proxy = make_proxy(center_projects)
        result = find_source_projects(
            proxy=proxy,
            center_id="alpha",
            source="retrospective-form",
            exclude_studies=set(),
        )
        assert {(p.label, study) for p, study in result} == {
            ("retrospective-form", None),
            ("retrospective-form-dlb", "dlb"),
            ("retrospective-form-ftld", "ftld"),
        }
        proxy.find_projects_with_pattern.assert_called_once_with(
            pattern="^retrospective-form", group_id="alpha"
        )

    def test_skips_excluded_studies(self, center_projects):
        proxy = make_proxy(center_projects)
        result = find_source_projects(
            proxy=proxy,
            center_id="alpha",
            source="retrospective-form",
            exclude_studies={"dlb"},
        )
        assert {p.label for p, _ in result} == {
            "retrospective-form",
            "retrospective-form-ftld",
        }

    def test_no_matches(self):
        proxy = make_proxy([make_project("alpha", "accepted")])
        assert (
            find_source_projects(
                proxy=proxy,
                center_id="alpha",
                source="retrospective-form",
                exclude_studies=set(),
            )
            == []
        )


class TestResolveTarget:
    def test_no_target_returns_source(self, center_projects):
        proxy = make_proxy(center_projects)
        source = center_projects[1]
        assert (
            resolve_target(
                proxy=proxy,
                center_id="alpha",
                source_project=source,
                target=None,
                study="dlb",
                update_target_label=True,
            )
            is source
        )
        proxy.lookup.assert_not_called()

    @pytest.mark.parametrize(
        "study, update, expected",
        [
            (None, True, "accepted"),
            (None, False, "accepted"),
            ("dlb", True, "accepted-dlb"),
            ("dlb", False, "accepted"),
        ],
    )
    def test_target_label(self, center_projects, study, update, expected):
        proxy = make_proxy(center_projects)
        target = resolve_target(
            proxy=proxy,
            center_id="alpha",
            source_project=center_projects[0],
            target="accepted",
            study=study,
            update_target_label=update,
        )
        assert target.label == expected

    def test_missing_target_raises(self, center_projects):
        proxy = make_proxy(center_projects)
        with pytest.raises(ApiException):
            resolve_target(
                proxy=proxy,
                center_id="alpha",
                source_project=center_projects[0],
                target="accepted",
                study="leads",
                update_target_label=True,
            )


class TestRunPool:
    def test_default_maps_study_targets(self, center_projects):
        pool = run_pool(make_proxy(center_projects), ["alpha"], make_configs())
        assert pool == {
            "alpha/retrospective-form": "alpha/accepted",
            "alpha/retrospective-form-dlb": "alpha/accepted-dlb",
            "alpha/retrospective-form-ftld": "alpha/accepted-ftld",
        }

    def test_exact_target_when_update_disabled(self, center_projects):
        pool = run_pool(
            make_proxy(center_projects),
            ["alpha"],
            make_configs(),
            update_target_label=False,
        )
        assert pool == {
            "alpha/retrospective-form": "alpha/accepted",
            "alpha/retrospective-form-dlb": "alpha/accepted",
            "alpha/retrospective-form-ftld": "alpha/accepted",
        }

    def test_exact_target_when_substitute_disabled(self, center_projects):
        pool = run_pool(
            make_proxy(center_projects),
            ["alpha"],
            make_configs(substitute=False),
            update_target_label=True,
        )
        assert pool == {
            "alpha/retrospective-form": "alpha/accepted",
            "alpha/retrospective-form-dlb": "alpha/accepted",
            "alpha/retrospective-form-ftld": "alpha/accepted",
        }

    @pytest.mark.parametrize("excluded", ["dlb", "-dlb"])
    def test_exclude_studies(self, center_projects, excluded):
        pool = run_pool(
            make_proxy(center_projects),
            ["alpha"],
            make_configs(),
            exclude_studies=[excluded],
        )
        assert "alpha/retrospective-form-dlb" not in pool
        assert "alpha/retrospective-form-ftld" in pool

    def test_missing_study_target_skips_only_that_project(self):
        projects = [
            make_project("alpha", "retrospective-form"),
            make_project("alpha", "retrospective-form-dlb"),
            make_project("alpha", "accepted"),
        ]
        pool = run_pool(make_proxy(projects), ["alpha"], make_configs())
        assert pool == {"alpha/retrospective-form": "alpha/accepted"}

    def test_no_target_uses_source(self, center_projects):
        pool = run_pool(
            make_proxy(center_projects), ["alpha"], make_configs(target=None)
        )
        assert pool == {
            "alpha/retrospective-form": "alpha/retrospective-form",
            "alpha/retrospective-form-dlb": "alpha/retrospective-form-dlb",
            "alpha/retrospective-form-ftld": "alpha/retrospective-form-ftld",
        }

    def test_empty_study_project_skipped_in_files_mode(self):
        projects = [
            make_project("alpha", "retrospective-form"),
            make_project("alpha", "retrospective-form-dlb", num_files=0),
            make_project("alpha", "accepted"),
            make_project("alpha", "accepted-dlb"),
        ]
        pool = run_pool(make_proxy(projects), ["alpha"], make_configs())
        assert pool == {"alpha/retrospective-form": "alpha/accepted"}

    def test_empty_study_project_kept_in_projects_mode(self):
        projects = [
            make_project("alpha", "retrospective-form"),
            make_project("alpha", "retrospective-form-dlb", num_files=0),
            make_project("alpha", "accepted"),
            make_project("alpha", "accepted-dlb"),
        ]
        pool = run_pool(
            make_proxy(projects), ["alpha"], make_configs(batch_mode="projects")
        )
        assert "alpha/retrospective-form-dlb" in pool

    def test_multiple_centers(self, center_projects):
        projects = [
            *center_projects,
            make_project("beta", "retrospective-form"),
            make_project("beta", "accepted"),
        ]
        pool = run_pool(make_proxy(projects), ["alpha", "beta"], make_configs())
        assert pool["beta/retrospective-form"] == "beta/accepted"
        assert len(pool) == 4

    def test_no_projects_does_not_schedule(self):
        pool = run_pool(
            make_proxy([make_project("alpha", "accepted")]), ["alpha"], make_configs()
        )
        assert pool == {}
