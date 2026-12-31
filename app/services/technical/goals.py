"""Explicit, versioned learning-goal recommendations.

Recommendations are catalog candidates, not claims that cards are imported.
Goal selection never changes a question, rubric, evidence or technical verdict.
No personal/job-history data is requested, read or persisted here.
"""
from dataclasses import dataclass

from .catalog import PACKS, PROFILES


@dataclass(frozen=True)
class Recommendation:
    question_id: str
    revision: str


GOALS_V1 = {
    "decision-quality": (
        "cohort-weighting", "report-cutoff", "cohort-experiment", "deadline-scope",
        "order-totals", "snapshot-pagination",
    ),
    "collaboration": (
        "conditional-commitment", "deadline-scope", "purpose-limited-sharing",
        "report-cutoff",
    ),
    "safe-delivery": (
        "deadline-scope", "conditional-commitment", "purpose-limited-sharing",
        "save-proof", "tenant-object-authorization", "expand-contract-migration",
        "payment-retry",
    ),
    "reliability": (
        "report-cutoff", "payment-retry", "save-proof", "transactional-event",
        "bounded-backlog", "stale-cache-refill", "publication", "concurrent-write",
        "snapshot-pagination",
    ),
}


def recommend_v1(role: str, goal: str) -> tuple[Recommendation, ...]:
    """List eligible version-bound candidates in curated order.

    The caller still has to locate an active matching seed card and invoke the
    normal fingerprint gate. Unknown role/goal is an error, not a fallback.
    """
    if role not in PROFILES:
        raise ValueError("Unknown career role")
    if goal not in GOALS_V1:
        raise ValueError("Unknown learning goal")
    eligible = PROFILES[role].eligible
    keys = [question_id for question_id in GOALS_V1[goal] if question_id in eligible]
    # v1 goals are explicitly pinned, not silently upgraded when a catalog
    # changes. A newer rubric needs a separately reviewed goal-plan revision.
    if any(key not in PACKS or PACKS[key].revision != "1" for key in keys):
        raise ValueError("Catalog revision mismatch for learning goal v1")
    return tuple(Recommendation(key, "1") for key in keys)
