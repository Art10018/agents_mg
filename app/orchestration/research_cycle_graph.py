"""LangGraph wrapper for research cycle."""

from uuid import UUID

from langgraph.graph import END, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.orchestration.research_cycle import run_research_cycle
from app.orchestration.state import GraphState


def build_research_graph(session: AsyncSession):
    """Minimal LangGraph — single node delegates to full pipeline."""

    async def run_cycle_node(state: GraphState) -> GraphState:
        result = await run_research_cycle(
            session,
            user_id=state.get("user_id"),
            watchlist=state.get("watchlist"),
            send_telegram=False,
        )
        return {
            **state,
            "daily_verdict": result.get("verdict"),
            "recommendation_id": UUID(result["recommendation_id"]) if result.get("recommendation_id") else None,
            "errors": state.get("errors", []),
        }

    graph = StateGraph(GraphState)
    graph.add_node("research_cycle", run_cycle_node)
    graph.set_entry_point("research_cycle")
    graph.add_edge("research_cycle", END)
    return graph.compile()


async def invoke_research_graph(session: AsyncSession, user_id: UUID | None = None, watchlist: list[str] | None = None):
    compiled = build_research_graph(session)
    initial: GraphState = {
        "run_id": None,  # type: ignore
        "user_id": user_id,
        "watchlist": watchlist or DEFAULT_WATCHLIST,
        "errors": [],
    }
    return await compiled.ainvoke(initial)
