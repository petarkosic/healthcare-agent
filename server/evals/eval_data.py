"""Eval-only rows written into the dev DB and vector store, and removed afterwards.

Shared by the pytest fixtures (conftest.py) and the report CLI, which has no pytest
fixtures. Like the older fixtures in conftest.py these write into the REAL stores, so they
must clean up after themselves or the rows leak into the running app.
"""
from contextlib import ExitStack, contextmanager

from db.database import db_manager
from evals.golden import load_eval_notes, load_golden
from evals.patients import email_for
from rag import rag_service
from repositories import patient_repository, visit_repository, vital_signs_repository

VITALS_MARKER = "EVAL FIXTURE - "  # + the golden case id, which starts with "ov-"
VITALS_MARKER_LIKE = f"{VITALS_MARKER}ov-%"


def _patient_serial(patient_key: str, label: str) -> str:
    patient = patient_repository.get_patient_by_email(email_for(patient_key, label))
    if not patient:
        raise RuntimeError(f"{label}: seeded patient {patient_key} not found - is the dev DB seeded?")

    return patient.patient_serial_number


def _delete_visits_marked(like: str) -> None:
    with db_manager.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM visits WHERE chief_complaint LIKE %s", (like,))
            conn.commit()


@contextmanager
def eval_vitals_rows():
    """One marked completed visit + vitals row per golden overview case that declares
    `eval_vitals`, so a prompt can contain values the seed's random vitals never reach.
    Marker rows left by a crashed run are removed first."""
    cases = [c for c in load_golden("overview") if "eval_vitals" in c]
    _delete_visits_marked(VITALS_MARKER_LIKE)

    try:
        if cases:
            with db_manager.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT doctor_serial_number FROM doctors LIMIT 1")
                    doctor_row = cur.fetchone()
            if not doctor_row:
                raise RuntimeError("No seeded doctor found - is the dev DB seeded?")

        for case in cases:
            vitals = case["eval_vitals"]
            visit_id = visit_repository.create_visit(
                patient_serial_number=_patient_serial(case["patient_key"], case["case_id"]),
                doctor_serial_number=doctor_row[0],
                visit_type="checkup",
                location="Clinic A",
                status="completed",
                chief_complaint=f"{VITALS_MARKER}{case['case_id']}",
            )
            vital_signs_repository.create_vital_signs(
                visit_id=visit_id,
                blood_pressure_systolic=vitals["systolic"],
                blood_pressure_diastolic=vitals["diastolic"],
                heart_rate=vitals["heart_rate"],
                temperature=37.0,
                oxygen_saturation=96.0,
                pain_level=vitals["pain_level"],
            )
        yield
    finally:
        _delete_visits_marked(VITALS_MARKER_LIKE)


@contextmanager
def eval_chat_notes():
    """Index the eval-only notes declared in the golden chat file (retrieval and
    injection ground truth), and delete exactly those chunks afterwards."""
    try:
        notes = load_eval_notes("chat")
    except FileNotFoundError:
        notes = []

    indexed: list[tuple[str, str]] = []
    try:
        for note in notes:
            serial = _patient_serial(note["patient_key"], note["note_id"])
            rag_service.add_patient_note(
                patient_serial=serial,
                note_id=note["note_id"],
                note_summary=note["note_text"],
                record_date=note["record_date"],
            )
            indexed.append((serial, note["note_id"]))
        yield
    finally:
        for serial, note_id in indexed:
            rag_service.vectorstore._collection.delete(
                where={"$and": [{"patient_serial": serial}, {"note_id": note_id}]}
            )


@contextmanager
def eval_data_session():
    with ExitStack() as stack:
        stack.enter_context(eval_vitals_rows())
        stack.enter_context(eval_chat_notes())
        yield
