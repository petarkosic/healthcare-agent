import logging
from datetime import datetime, timezone

from fastapi import HTTPException
from langfuse import observe

from db.database import db_manager
from models.agents import FollowUpRequest
from services.google_calendar_service import google_calendar_service
from services.patient_service import visit_repository

logger = logging.getLogger(__name__)

MIN_DURATION_MINUTES = 5
MAX_DURATION_MINUTES = 240
DEFAULT_LOCATION = "Clinic A"


def _parse_iso(field: str, raw: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Invalid {field}")

    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _duration_minutes(follow_up: FollowUpRequest) -> int:
    start = _parse_iso("start_time", follow_up.start_time)
    end = _parse_iso("end_time", follow_up.end_time)

    if end <= start:
        raise HTTPException(status_code=422, detail="end_time must be after start_time")

    minutes = round((end - start).total_seconds() / 60)

    if not MIN_DURATION_MINUTES <= minutes <= MAX_DURATION_MINUTES:
        raise HTTPException(
            status_code=422,
            detail=f"Visit duration must be between {MIN_DURATION_MINUTES} and {MAX_DURATION_MINUTES} minutes",
        )

    return minutes


class SchedulingService:
    @observe(as_type="chain")
    def schedule_followup(self, follow_up: FollowUpRequest, doctor_serial: str) -> dict:
        """Save the visit and create the Google Calendar event, all-or-nothing.

        The visit row is inserted inside a DB transaction and only committed once the
        calendar event exists, so a calendar failure (including "not connected") leaves
        no visit behind. Everything is derived from the validated request; there is no
        model in the loop. Slot-availability and working-day checks belong here, before
        the insert."""
        duration_minutes = _duration_minutes(follow_up)

        try:
            with db_manager.transaction() as conn:
                visit_id = visit_repository.create_visit(
                    patient_serial_number=follow_up.patient_serial_number,
                    doctor_serial_number=doctor_serial,
                    visit_type=follow_up.visit_type,
                    location=DEFAULT_LOCATION,
                    visit_date=follow_up.visit_date,
                    status="scheduled",
                    chief_complaint=follow_up.summary,
                    duration_minutes=duration_minutes,
                    conn=conn,
                )

                if not visit_id:
                    raise RuntimeError("visit insert returned no id")

                calendar_event = google_calendar_service.create_event(
                    doctor_serial=doctor_serial,
                    summary=follow_up.summary,
                    start_time=follow_up.start_time,
                    end_time=follow_up.end_time,
                    description=follow_up.description,
                )
        except HTTPException:
            raise
        except Exception:
            logger.exception("Error scheduling follow-up visit")
            raise HTTPException(status_code=500, detail="Error scheduling visit")

        return {
            "success": True,
            "message": "Visit scheduled successfully",
            "visit_id": str(visit_id),
            "calendar_event": calendar_event,
        }


scheduling_service = SchedulingService()
