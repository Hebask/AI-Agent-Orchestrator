from __future__ import annotations

from app.agents.base import AgentResult, AgentState, BaseAgent
from app.core.config import settings
from app.services.search_service import search


class RetrievalAgent(BaseAgent):
    name = "retrieval"

    def run(self, state: AgentState) -> AgentResult:
        hits = search(user_id=state["user_id"], query=state["input"], top_k=settings.top_k)
        state["retrieval_hits"] = hits

        confidence = 0.85 if hits else 0.45
        return AgentResult(
            agent=self.name, status="ok", data={"hits": hits}, confidence=confidence, next=["final"]
        )
