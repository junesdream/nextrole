"""Profile of a user: target role, CV (opt-in) and skills.

Role and CV are the same memory items the Streamlit Profile page writes. The skill list is
stored in the profile_skills table (schema in users.py). A role that should not be remembered
belongs to the login session only (sessions.set_target_role).
"""
import json
from contextlib import closing

from pydantic import BaseModel

from nextrole import config, sessions, users
from nextrole.guard import check_user_input

MAX_SKILLS = 100
MAX_SKILL_CHARS = 100


class Profile(BaseModel):
    target_role: str
    cv_text: str  # "" unless the user opted in to storing the CV
    skills: list[str]


def check_cv(cv_text: str) -> str | None:
    """Error message, or None. Length only: injection patterns would block normal CVs."""
    if not cv_text.strip():
        return "The CV is empty. Paste text or upload a PDF with selectable text."
    if len(cv_text) > config.MAX_CV_CHARS:
        return f"The CV is too long ({len(cv_text)} chars, max {config.MAX_CV_CHARS})."
    return None


def clean_skills(skills: list[str]) -> list[str]:
    """Stripped, without empty entries and case-insensitive duplicates."""
    unique: dict[str, str] = {}
    for skill in skills:
        if name := skill.strip():
            unique.setdefault(name.casefold(), name)
    return list(unique.values())


def get_profile(user_id: int, session_role: str = "") -> Profile:
    """session_role (SessionUser.target_role) goes before the remembered role."""
    memories = users.get_memories(user_id)
    with closing(users._connect()) as conn:
        row = conn.execute("SELECT skills FROM profile_skills WHERE user_id = ?", (user_id,)).fetchone()
    return Profile(
        target_role=session_role or memories.get("target_role", ""),
        cv_text=memories.get("cv", ""),
        skills=json.loads(row["skills"]) if row else [],
    )


def save_profile(
    user_id: int,
    target_role: str,
    cv_text: str,
    skills: list[str],
    remember_role: bool,
    remember_cv: bool,
    session_id: str | None = None,
) -> list[str]:
    """Check everything, then save. Raises ValueError with all problems. Returns the saved skills.

    The CV may be empty if there are skills or a stored CV. Without remember_role the role is
    kept for the login session session_id.
    """
    errors = []
    if not target_role.strip():
        errors.append("Please enter a target role.")
    else:
        try:
            users.validate_memory("target_role", target_role)
        except ValueError as e:
            errors.append(f"Target role not accepted: {e}")
    skills = clean_skills(skills)
    if cv_text.strip():
        if cv_error := check_cv(cv_text):
            errors.append(cv_error)
    elif not skills and not users.has_stored_cv(user_id):
        errors.append("Add your CV or at least one skill.")

    if len(skills) > MAX_SKILLS:
        errors.append(f"Too many skills ({len(skills)}, max {MAX_SKILLS}).")
    else:
        # Skills go into prompts later, so each one passes the input guard
        for skill in skills:
            guard = check_user_input(skill, max_chars=MAX_SKILL_CHARS)
            if not guard.ok:
                errors.append(f"Skill not accepted ({skill[:30]}): {guard.reason}")
                break
    if errors:
        raise ValueError(" ".join(errors))

    users.save_profile(user_id, target_role, cv_text, remember_role, remember_cv)
    if session_id:
        sessions.set_target_role(session_id, user_id, "" if remember_role else target_role.strip())
    with closing(users._connect()) as conn, conn:
        conn.execute(
            """INSERT INTO profile_skills (user_id, skills) VALUES (?, ?)
               ON CONFLICT (user_id) DO UPDATE SET skills = excluded.skills""",
            (user_id, json.dumps(skills, ensure_ascii=False)),
        )
    return skills
