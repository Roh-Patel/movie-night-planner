from langgraph.graph import StateGraph, END
from backend.graph.state import MovieNightState
from backend.graph.nodes import (
    parse_constraints_node,
    search_tmdb_node,
    check_availability_node,
    broaden_constraints_node,
    can_broaden,
    rank_and_explain_node,
    deepen_search_node
)


def route_after_check(state: MovieNightState) -> str:
    if len(state["available"]) >= 3:
        return "rank"

    page, total_pages = state["tmdb_page_depth"], state["tmdb_total_pages"]
    if page < 4 and page < total_pages:
        return "deepen"

    if state["search_attempts"] < 2 and can_broaden(state["constraints"]):
        return "broaden"

    return "rank"

def build_graph():
    graph = StateGraph(MovieNightState)

    graph.add_node("parse_constraints", parse_constraints_node)
    graph.add_node("search_tmdb", search_tmdb_node)
    graph.add_node("check_availability", check_availability_node)
    graph.add_node("deepen_search", deepen_search_node)
    graph.add_node("broaden_constraints", broaden_constraints_node)
    graph.add_node("rank_and_explain", rank_and_explain_node)

    graph.set_entry_point("parse_constraints")
    graph.add_edge("parse_constraints", "search_tmdb")
    graph.add_edge("search_tmdb", "check_availability")
    graph.add_conditional_edges(
        "check_availability", route_after_check,
        {"deepen": "deepen_search", "broaden": "broaden_constraints", "rank": "rank_and_explain"},
    )
    graph.add_edge("deepen_search", "search_tmdb")
    graph.add_edge("broaden_constraints", "search_tmdb")
    graph.add_edge("rank_and_explain", END)

    return graph.compile()
