"""Own MCP server: exposes the NextRole tools over stdio.

Run: uv run python -m nextrole.mcp_server
stdout is the MCP channel, so nothing may print there; logs go to logs/nextrole.log and stderr.
"""
from mcp.server.mcpserver import MCPServer  # mcp 2.x name of FastMCP

from nextrole import config
from nextrole.analysis import gap_with_coverage
from nextrole.guard import check_user_input
from nextrole.monitoring import logger, setup_logging
from nextrole.tools.esco_mapping import map_to_esco as _map_to_esco
from nextrole.tools.job_search import search_job_postings as _search_job_postings
from nextrole.tools.occupation import (
    get_occupation_requirements as _get_occupation_requirements,
)

MAX_K = 20
MAX_SKILLS = 200  # per list, keeps one call cheap (map_to_esco embeds every skill)

server = MCPServer(
    "nextrole",
    instructions=(
        "IT career tools on a knowledge base of synthetic job ads with ESCO skills. "
        "Typical flow: get_occupation_requirements -> map_to_esco (user skills) -> "
        "compute_skill_gap -> search_job_postings for evidence."
    ),
)


def _error(tool: str, message: str) -> dict:
    """Error as a normal result, so the client sees a clear message instead of a crash."""
    logger.warning("rejected: %s", message, extra={"step": f"mcp:{tool}"})
    return {"error": message}


def _check_text(text: str | None, field: str) -> str | None:
    """Error message for invalid text input, None if ok."""
    if not isinstance(text, str):
        return f"{field}: must be a string."
    guard = check_user_input(text)
    return None if guard.ok else f"{field}: {guard.reason}"


def _check_skills(skills: list[str] | None, field: str, required: bool = True) -> str | None:
    if not skills:
        return f"{field}: list must not be empty." if required else None
    if len(skills) > MAX_SKILLS:
        return f"{field}: too many skills ({len(skills)}, max {MAX_SKILLS})."
    for skill in skills:
        if error := _check_text(skill, field):
            return error
    return None


@server.tool()
def search_job_postings(role: str, esco_label: str | None = None, k: int = 5) -> dict:
    """Search the job ads for a role and return the best matching ads (one hit per ad).

    Args:
        role: Role or skills to search for, in English, e.g. "Web developer".
        esco_label: Optional occupation filter, e.g. the "occupation" from get_occupation_requirements.
        k: Number of ads to return (1-20).

    Returns: {"query", "hits": [{"ad_id", "esco_label", "score", "snippet"}]} or {"error"}.
    The score is a Chroma distance (lower = better), or an RRF score (bigger = better)
    if config.USE_HYBRID_FOR_ANALYSIS is on.
    """
    tool = "search_job_postings"
    if error := _check_text(role, "role") or (esco_label and _check_text(esco_label, "esco_label")):
        return _error(tool, error)
    if not 1 <= k <= MAX_K:
        return _error(tool, f"k: must be between 1 and {MAX_K}.")
    try:
        result = _search_job_postings(role, esco_label, k).model_dump()
    except (ValueError, RuntimeError) as e:
        return _error(tool, str(e))
    logger.info("role=%r esco_label=%r hits=%d", role, esco_label, len(result["hits"]), extra={"step": f"mcp:{tool}"})
    return result


@server.tool()
def get_occupation_requirements(role: str) -> dict:
    """Find the ESCO occupation that best matches a target role, with its required and optional skills.

    Args:
        role: Target role in English, e.g. "Data engineer".

    Returns: {"query", "occupation", "esco_id", "match_score", "ad_count", "required",
    "optional", "votes"} or {"error"}. Required = skill in >= 30% of the occupation's ads.
    """
    tool = "get_occupation_requirements"
    if error := _check_text(role, "role"):
        return _error(tool, error)
    try:
        result = _get_occupation_requirements(role).model_dump()
    except (ValueError, RuntimeError) as e:
        return _error(tool, str(e))
    logger.info("role=%r -> %s", role, result["occupation"], extra={"step": f"mcp:{tool}"})
    return result


@server.tool()
def map_to_esco(skills: list[str]) -> dict:
    """Map free-text skills (e.g. from a CV) to the closest ESCO skill names.

    Args:
        skills: Skill names, e.g. ["Python", "REST APIs", "PostgreSQL"].

    Returns: {"matches": [{"cv_skill", "esco_skill", "distance", "matched"}]} or {"error"}.
    distance is the cosine distance, smaller = more similar.
    matched=false means no close ESCO skill was found and esco_skill is the original skill.
    """
    tool = "map_to_esco"
    if error := _check_skills(skills, "skills"):
        return _error(tool, error)
    try:
        result = _map_to_esco(skills).model_dump()
    except (ValueError, RuntimeError) as e:
        return _error(tool, str(e))
    logger.info("skills=%d", len(skills), extra={"step": f"mcp:{tool}"})
    return result


@server.tool()
def compute_skill_gap(
    user_skills: list[str],
    required_skills: list[str],
    optional_skills: list[str] | None = None,
) -> dict:
    """Compare the user's skills with the required (and optional) skills of an occupation.

    Use cv_skill and esco_skill of every match from map_to_esco as user_skills, and the lists from
    get_occupation_requirements. Skills with an equal (case-insensitive) or similar name count as present,
    see "matches"; so do required skills that the user's skills clearly cover (e.g. "SQL" covers
    "use query languages"), see "coverage".

    Args:
        user_skills: Skills the user has.
        required_skills: Skills the target occupation requires.
        optional_skills: Optional nice-to-have skills.

    Returns: {"have", "missing", "optional_missing", "coverage": [{"required_skill",
    "covered_by", "reason"}], "matches": [{"required_skill", "user_skill", "method", "similarity"}]}
    or {"error"}.
    """
    tool = "compute_skill_gap"
    error = (
        _check_skills(user_skills, "user_skills")
        or _check_skills(required_skills, "required_skills")
        or _check_skills(optional_skills, "optional_skills", required=False)
    )
    if error:
        return _error(tool, error)
    try:
        # Same coverage-before-gap step as the agent and the analysis pipeline
        coverage, gap, matches = gap_with_coverage(user_skills, required_skills, optional_skills)
    except RuntimeError as e:
        return _error(tool, str(e))
    result = {
        **gap.model_dump(),
        "coverage": coverage.model_dump()["covered"],
        "matches": [m.model_dump() for m in matches],
    }
    logger.info("missing=%d covered=%d", len(result["missing"]), len(result["coverage"]),
                extra={"step": f"mcp:{tool}"})
    return result


def main() -> None:
    setup_logging()  # file + StreamHandler, which writes to stderr (never stdout)
    if not config.OPENROUTER_API_KEY:
        logger.warning("OPENROUTER_API_KEY is not set; search and map_to_esco will fail.")
    logger.info("starting MCP server 'nextrole' (stdio)")
    server.run("stdio")


if __name__ == "__main__":
    main()
