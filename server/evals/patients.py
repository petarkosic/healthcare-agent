"""The only place a golden-dataset patient key maps to a seeded email (and so to a name).

Keys follow the patient insert order in scripts/seed_demo_data.py. Golden files,
reports and fixture keys use `pt-NN`, never an email or a name.
"""

_LOCAL_PARTS = [
    "john.anderson", "emma.bell", "michael.cooper", "sophie.dawson", "robert.edwards",
    "olivia.foster", "daniel.griffin", "ava.harrison", "james.irwin", "lily.johnson",
    "carlos.rivera", "priya.sharma", "grace.kim", "helena.vasquez", "diego.mendoza",
    "fatima.hassan", "nathan.brooks", "marcus.thompson", "owen.fletcher", "amara.osei",
    "brendan.walsh", "yuki.tanaka", "serena.patel", "victor.petrov", "tyler.morgan",
    "isabella.rossi", "derek.chan", "monica.reyes", "samuel.okafor", "wendy.park",
]

PATIENT_EMAILS: dict[str, str] = {
    f"pt-{i:02d}": f"{local}@gmail.com" for i, local in enumerate(_LOCAL_PARTS, start=1)
}


def email_for(patient_key: str, case_id: str) -> str:
    try:
        return PATIENT_EMAILS[patient_key]
    except KeyError:
        raise ValueError(f"{case_id}: unknown patient key {patient_key!r}") from None


def patient_name_tokens() -> set[str]:
    """Lowercase first and last names of every seeded patient."""
    return {part for local in _LOCAL_PARTS for part in local.split(".")}
