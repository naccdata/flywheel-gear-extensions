"""Tests for BatchSchedulerVisitor center selection."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from batch_scheduler_app.run import BatchSchedulerVisitor
from gear_execution.gear_execution import GearExecutionError


def make_context(**opts: Any) -> Any:
    return SimpleNamespace(config=SimpleNamespace(opts=opts))


@pytest.fixture
def visitor():
    nacc_group = MagicMock()
    nacc_group.get_center_map.return_value.group_ids.return_value = {
        "alpha",
        "beta",
        "gamma-dlb",
    }
    with patch.object(BatchSchedulerVisitor, "admin_group", return_value=nacc_group):
        yield BatchSchedulerVisitor(client=MagicMock(), config_input=MagicMock())


class TestGetCenterIds:
    def test_include_centers(self, visitor):
        context = make_context(include_centers="alpha, beta")
        assert visitor.get_center_ids(context) == ["alpha", "beta"]

    def test_include_centers_with_exclude_studies(self, visitor):
        context = make_context(include_centers="alpha, beta", exclude_studies="dlb")
        assert visitor.get_center_ids(context) == ["alpha", "beta"]

    @pytest.mark.parametrize("exclude_studies", [None, "dlb"])
    def test_include_with_exclude_centers_raises(self, visitor, exclude_studies):
        context = make_context(
            include_centers="alpha",
            exclude_centers="beta",
            exclude_studies=exclude_studies,
        )
        with pytest.raises(GearExecutionError):
            visitor.get_center_ids(context)

    def test_exclude_lists_use_base_behavior(self, visitor):
        context = make_context(exclude_centers="alpha", exclude_studies="-dlb")
        assert visitor.get_center_ids(context) == ["beta"]

    def test_no_filters_returns_all_centers(self, visitor):
        assert set(visitor.get_center_ids(make_context())) == {
            "alpha",
            "beta",
            "gamma-dlb",
        }
