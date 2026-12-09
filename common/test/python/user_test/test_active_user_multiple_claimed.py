"""Tests for ActiveUserProcess when several claimed persons match one email.

The person whose Flywheel user logged in most recently is registered;
when no user has logged in the first claimed person is used. Every
multi-person case is reported as a duplicate-records event listing all
registry IDs.
"""

from typing import Dict, List, Optional
from unittest.mock import Mock

import pytest
from flywheel.models.user import User

from users.authorizations import Authorizations
from users.event_models import EventCategory, EventType, UserEventCollector
from users.user_entry import CenterUserEntry, PersonName
from users.user_processes import ActiveUserProcess, UserProcessEnvironment
from users.user_registry import RegistryPerson


def make_claimed_person(registry_id: Optional[str]) -> Mock:
    """Creates a mock claimed RegistryPerson."""
    person = Mock(spec=RegistryPerson)
    person.is_suspended.return_value = False
    person.is_claimed.return_value = True
    person.registry_id.return_value = registry_id
    person.creation_date = "2024-01-01"
    return person


def make_fw_user(last_login: Optional[str]) -> Mock:
    """Creates a mock Flywheel user with the given lastlogin."""
    user = Mock(spec=User)
    user.lastlogin = last_login
    return user


@pytest.fixture
def fw_users() -> Dict[str, Mock]:
    """Flywheel users by user id; tests add entries."""
    return {}


@pytest.fixture
def environment(fw_users):
    """Mock environment whose find_user looks up in fw_users."""
    env = Mock(spec=UserProcessEnvironment)
    env.user_registry = Mock()
    env.notification_client = Mock()
    env.find_user = Mock(side_effect=lambda user_id: fw_users.get(user_id))
    return env


@pytest.fixture
def collector():
    return UserEventCollector()


@pytest.fixture
def entry():
    return CenterUserEntry(
        name=PersonName(first_name="Alice", last_name="Smith"),
        email="alice@example.com",
        auth_email="alice.auth@example.com",
        active=True,
        approved=True,
        org_name="Test Center",
        adcid=100,
        authorizations=Authorizations(),
        study_authorizations=[],
    )


def visit(environment, collector, entry, persons: List[Mock]) -> None:
    environment.user_registry.get.return_value = persons
    ActiveUserProcess(environment, collector).visit(entry)


def duplicate_events(collector):
    return collector.get_events_for_category(EventCategory.DUPLICATE_USER_RECORDS)


class TestMultipleClaimedPersons:
    def test_only_logged_in_person_is_chosen(
        self, environment, collector, entry, fw_users
    ):
        fw_users["A"] = make_fw_user(None)
        fw_users["B"] = make_fw_user("2025-03-01T10:00:00+00:00")
        visit(
            environment,
            collector,
            entry,
            [make_claimed_person("A"), make_claimed_person("B")],
        )

        assert entry.registry_id == "B"
        events = duplicate_events(collector)
        assert len(events) == 1
        assert events[0].event_type == EventType.ERROR.value
        assert "A" in events[0].message and "B" in events[0].message
        assert "Chose B" in events[0].message
        assert "most recent" in events[0].message

    def test_most_recent_login_wins(self, environment, collector, entry, fw_users):
        fw_users["A"] = make_fw_user("2025-03-01T10:00:00+00:00")
        fw_users["B"] = make_fw_user("2025-04-01T10:00:00Z")
        visit(
            environment,
            collector,
            entry,
            [make_claimed_person("A"), make_claimed_person("B")],
        )

        assert entry.registry_id == "B"
        events = duplicate_events(collector)
        assert len(events) == 1
        assert "A" in events[0].message and "B" in events[0].message
        assert "Chose B" in events[0].message

    def test_neither_logged_in_uses_first(
        self, environment, collector, entry, fw_users
    ):
        fw_users["B"] = make_fw_user(None)
        visit(
            environment,
            collector,
            entry,
            [make_claimed_person("A"), make_claimed_person("B")],
        )

        assert entry.registry_id == "A"
        events = duplicate_events(collector)
        assert len(events) == 1
        assert "A" in events[0].message and "B" in events[0].message
        assert "Chose A" in events[0].message
        assert "no Flywheel user has logged in" in events[0].message

    def test_person_without_registry_id_is_skipped(
        self, environment, collector, entry, fw_users
    ):
        fw_users["B"] = make_fw_user("2025-03-01T10:00:00+00:00")
        visit(
            environment,
            collector,
            entry,
            [make_claimed_person(None), make_claimed_person("B")],
        )

        assert entry.registry_id == "B"
        assert len(duplicate_events(collector)) == 1

    def test_single_claimed_person_unchanged(
        self, environment, collector, entry, fw_users
    ):
        fw_users["A"] = make_fw_user("2025-03-01T10:00:00+00:00")
        visit(environment, collector, entry, [make_claimed_person("A")])

        assert entry.registry_id == "A"
        assert duplicate_events(collector) == []
        assert not collector.has_errors()
        environment.find_user.assert_not_called()
