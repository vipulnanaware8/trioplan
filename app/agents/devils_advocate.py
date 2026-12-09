"""Devil's Advocate: checks the draft for mistakes and risks and decides whether to send it back.

Two layers: deterministic code checks (always run, fully testable) and an LLM risk critique
for problems code cannot see. If the LLM is unavailable, the code checks still protect the user.
"""

import logging
from datetime import date

from app.agents.llm import LLMClient, LLMError
from app.agents.prompts import DEVILS_ADVOCATE_SYSTEM, review_prompt
from app.models.plan import Issue, PlanDraft, Review, RiskReport, verdict_for
from app.models.request import EventRequest
from app.validators import run_all_checks

logger = logging.getLogger(__name__)


class DevilsAdvocate:
    """The reviewing agent."""

    def __init__(self, llm: LLMClient | None) -> None:
        self._llm = llm

    async def review(
        self, draft: PlanDraft, request: EventRequest, today: date, round_no: int
    ) -> Review:
        """Review a draft and return the issues found plus a verdict."""
        issues = run_all_checks(draft, request, today)
        issues += await self._critique(draft, request, today, issues)
        return Review(round=round_no, issues=issues, verdict=verdict_for(issues))

    async def _critique(
        self, draft: PlanDraft, request: EventRequest, today: date, automated: list[Issue]
    ) -> list[Issue]:
        if self._llm is None:
            return []
        try:
            report = await self._llm.generate(
                agent="devils_advocate",
                system=DEVILS_ADVOCATE_SYSTEM,
                prompt=review_prompt(draft, request, today, automated),
                schema=RiskReport,
                temperature=0.1,
            )
        except LLMError:
            logger.warning("Risk critique unavailable; using automated checks only.")
            return []
        return [
            Issue(
                code=f"R{number}",
                section=finding.section,
                severity=finding.severity,
                message=finding.message,
                suggested_fix=finding.suggested_fix,
                source="llm",
            )
            for number, finding in enumerate(report.findings, start=1)
        ]
