"""Test set of the RAG evaluation: one question per IT occupation, in English and German.

Reference = the top required skills of the occupation, taken from the CSV (ESCO names, so they are
English for both languages; the judge compares across languages).
"""
from collections import Counter

import pandas as pd

from nextrole import config
from nextrole.text_utils import parse_skills

N_REFERENCE_SKILLS = 10
MIN_ADS = 10  # occupations with fewer ads are left out: their "required" skills are mostly chance
FALLBACK_AD_CHARS = 4000  # for the cost estimate if the CSV is missing

# ESCO occupation label (lower case) -> German job name for "Welche Skills braucht man als ...?"
GERMAN_ROLES = {
    "information and communications technology service managers": "IT-Service-Manager",
    "mathematicians, actuaries and statisticians": "Mathematiker oder Statistiker",
    "graphic and multimedia designers": "Grafik- und Multimediadesigner",
    "information technology trainers": "IT-Trainer",
    "systems analysts": "Systemanalytiker",
    "software developers": "Softwareentwickler",
    "web and multimedia developers": "Web- und Multimediaentwickler",
    "applications programmers": "Anwendungsprogrammierer",
    "software and applications developers and analysts not elsewhere classified":
        "Softwareentwickler oder -analytiker in einem Spezialgebiet",
    "database designers and administrators": "Datenbankentwickler und -administrator",
    "systems administrators": "Systemadministrator",
    "computer network professionals": "Netzwerkspezialist",
    "database and network professionals not elsewhere classified":
        "Datenbank- und Netzwerkspezialist in einem Spezialgebiet",
    "information and communications technology operations technicians": "IT-Betriebstechniker",
    "information and communications technology user support technicians": "IT-Supporttechniker",
    "computer network and systems technicians": "Netzwerk- und Systemtechniker",
    "web technicians": "Webtechniker",
}


def plain_role(label: str) -> str:
    """'Database designers and administrators' -> 'database designer and administrator'."""
    words = []
    for word in label.split():
        core, comma = word.rstrip(","), "," if word.endswith(",") else ""
        if not core.isupper():  # keep abbreviations like ICT
            core = core.lower()
            if core.endswith("ies"):
                core = core[:-3] + "y"
            elif core.endswith("s") and not core.endswith("ss") and len(core) > 3:
                core = core[:-1]
        words.append(core + comma)
    return " ".join(words)


def _texts(label: str, skills: list[str], language: str) -> tuple[str, str] | None:
    """(question, reference), or None if there is no German name for the occupation."""
    listed = ", ".join(skills)
    if language == "de":
        name = GERMAN_ROLES.get(label.lower())
        if name is None:
            return None
        return f"Welche Skills braucht man als {name}?", f"Als {name} braucht man diese Skills: {listed}."
    role = plain_role(label)
    article = "an" if role[0].lower() in "aeiou" else "a"
    return f"What skills does {article} {role} need?", f"{article.capitalize()} {role} needs these skills: {listed}."


def build_testset() -> list[dict]:
    """English and German question for every occupation with enough ads, most ads first."""
    df = pd.read_csv(config.JOBSET_CSV)
    testset = []
    for label, n_ads in df["esco_label"].value_counts().items():
        if n_ads < MIN_ADS:
            continue
        ads = df[df["esco_label"] == label]
        counts = Counter(s for value in ads["esco_skills"] for s in set(parse_skills(value)))
        required = [s for s, n in counts.most_common() if n / n_ads >= config.REQUIRED_SKILL_SHARE]
        skills = required[:N_REFERENCE_SKILLS]
        if not skills:
            continue
        for language in ("en", "de"):
            texts = _texts(label, skills, language)
            if texts is None:
                print(f"No German name for '{label}' (GERMAN_ROLES): only the English question is used.")
                continue
            testset.append({
                "occupation": label,
                "language": language,
                "ads": int(n_ads),
                "question": texts[0],
                "reference": texts[1],
                "reference_skills": skills,
            })
    return testset


def mean_ad_chars() -> float:
    """Average length of a job ad, for the cost estimate."""
    if not config.JOBSET_CSV.exists():
        return FALLBACK_AD_CHARS
    return float(pd.read_csv(config.JOBSET_CSV, usecols=["job_ad"])["job_ad"].str.len().mean())
