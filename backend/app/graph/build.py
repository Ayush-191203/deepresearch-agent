from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from . import nodes
from .state import ResearchState, WorkerInput


def build_graph(checkpointer=None):
    g = StateGraph(ResearchState)
    g.add_node("planner", nodes.planner)
    g.add_node("human_review", nodes.human_review)
    g.add_node("researcher", nodes.researcher, input_schema=WorkerInput)
    g.add_node("critic", nodes.critic)
    g.add_node("writer", nodes.writer)

    g.add_edge(START, "planner")
    g.add_edge("planner", "human_review")
    g.add_conditional_edges("human_review", nodes.fan_out, ["researcher"])
    g.add_edge("researcher", "critic")
    g.add_conditional_edges("critic", nodes.route_after_critic, ["researcher", "writer"])
    g.add_edge("writer", END)
    return g.compile(checkpointer=checkpointer)
