"""Follow-up scheduling is deterministic: no LLM, values derived from the request,
and the visit row is only committed if the calendar event was created."""
import importlib
from contextlib import contextmanager

import pytest
from fastapi import HTTPException

from models.agents import FollowUpRequest

# `services.scheduling_service` is also the name of the instance exported by the package,
# so import the module explicitly to patch its globals.
scheduling_module = importlib.import_module("services.scheduling_service")
scheduling_service = scheduling_module.scheduling_service

_START = "2030-01-10T09:00:00Z"
_END = "2030-01-10T09:20:00Z"
_EVENT = {"htmlLink": "https://calendar.example/evt-1", "eventId": "evt-1"}


def _request(**over) -> FollowUpRequest:
    base = dict(
        patient_serial_number="P-1",
        visit_date=_START,
        visit_type="followup",
        summary="Blood pressure recheck",
        start_time=_START,
        end_time=_END,
        description="Bring the home BP log",
    )

    return FollowUpRequest(**{**base, **over})


class _FakeDb:
    """Stands in for db_manager: records whether the transaction committed or rolled back."""

    def __init__(self):
        self.outcome = None

    @contextmanager
    def transaction(self):
        try:
            yield "conn"
            self.outcome = "committed"
        except Exception:
            self.outcome = "rolled_back"
            raise


@pytest.fixture
def world(monkeypatch):
    calls: list[tuple[str, dict]] = []
    db = _FakeDb()

    def create_visit(**kwargs):
        calls.append(("create_visit", kwargs))

        return "visit-1"

    def create_event(**kwargs):
        calls.append(("create_event", kwargs))

        return _EVENT

    monkeypatch.setattr(scheduling_module, "db_manager", db)
    monkeypatch.setattr(scheduling_module.visit_repository, "create_visit", create_visit)
    monkeypatch.setattr(scheduling_module.google_calendar_service, "create_event", create_event)

    return calls, db


def test_schedules_the_visit_then_the_event_with_values_derived_from_the_request(world):
    calls, db = world

    result = scheduling_service.schedule_followup(_request(), "D-1")

    assert [name for name, _ in calls] == ["create_visit", "create_event"]
    assert calls[0][1] == dict(
        patient_serial_number="P-1", doctor_serial_number="D-1", visit_type="followup",
        location="Clinic A", visit_date=_START, status="scheduled",
        chief_complaint="Blood pressure recheck", duration_minutes=20, conn="conn",
    )
    assert calls[1][1] == dict(
        doctor_serial="D-1", summary="Blood pressure recheck",
        start_time=_START, end_time=_END, description="Bring the home BP log",
    )
    assert result == {
        "success": True, "message": "Visit scheduled successfully",
        "visit_id": "visit-1", "calendar_event": _EVENT,
    }
    assert db.outcome == "committed"


@pytest.mark.parametrize("end_time", [
    "2030-01-10T09:00:00Z",   # same as start
    "2030-01-10T08:30:00Z",   # before start
    "2030-01-10T09:03:00Z",   # 3 minutes: under the 5 minute minimum
    "2030-01-10T14:00:00Z",   # 5 hours: over the 240 minute maximum
    "not-a-date",
])
def test_invalid_time_window_is_rejected_before_anything_is_written(world, end_time):
    calls, db = world

    with pytest.raises(HTTPException) as exc:
        scheduling_service.schedule_followup(_request(end_time=end_time), "D-1")

    assert exc.value.status_code == 422
    assert calls == []
    assert db.outcome is None


def test_calendar_failure_rolls_the_visit_back(world, monkeypatch):
    calls, db = world

    def not_connected(**kwargs):
        raise HTTPException(status_code=403, detail="Google Calendar not connected")

    monkeypatch.setattr(scheduling_module.google_calendar_service, "create_event", not_connected)

    with pytest.raises(HTTPException) as exc:
        scheduling_service.schedule_followup(_request(), "D-1")

    assert exc.value.status_code == 403
    assert [name for name, _ in calls] == ["create_visit"]
    assert db.outcome == "rolled_back"


def test_visit_insert_returning_nothing_is_an_error_and_skips_the_calendar(world, monkeypatch):
    calls, db = world
    monkeypatch.setattr(scheduling_module.visit_repository, "create_visit", lambda **kw: None)

    with pytest.raises(HTTPException) as exc:
        scheduling_service.schedule_followup(_request(), "D-1")

    assert exc.value.status_code == 500
    assert calls == []
    assert db.outcome == "rolled_back"


def test_scheduling_makes_no_llm_call():
    assert not hasattr(scheduling_module, "openai_client")
    assert not hasattr(scheduling_module, "SCHEDULING_TOOLS")
