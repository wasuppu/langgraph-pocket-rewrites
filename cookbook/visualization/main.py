"""
Cookbook: 可视化 — LangGraph 版
对应 PocketFlow: pocketflow-visualization/

LangGraph 内置 Mermaid 图可视化。
PocketFlow 需要自己实现遍历逻辑，LangGraph 直接调用 .get_graph().draw_mermaid()。
"""

import os
from langgraph.graph import StateGraph, START, END
from typing import TypedDict


class State(TypedDict):
    text: str
    result: str


def node_a(state: State) -> dict:
    return {"result": "A"}


def node_b(state: State) -> dict:
    return {"result": "B"}


def node_c(state: State) -> dict:
    return {"result": "C"}


def route_ab(state: State) -> str:
    return "b"


def route_bc(state: State) -> str:
    if len(state.get("text", "")) > 5:
        return "c"
    return "a"


def create_graph():
    graph = StateGraph(State)
    graph.add_node("a", node_a)
    graph.add_node("b", node_b)
    graph.add_node("c", node_c)

    graph.add_edge(START, "a")
    graph.add_conditional_edges("a", route_ab, {"b": "b"})
    graph.add_conditional_edges("b", route_bc, {"c": "c", "a": "a"})
    graph.add_edge("c", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    print("=== LangGraph Mermaid Visualization ===\n")
    print(graph.get_graph().draw_mermaid())

    # 保存为 PNG
    output_dir = "./viz"
    os.makedirs(output_dir, exist_ok=True)

    png_data = graph.get_graph().draw_mermaid_png()
    png_path = os.path.join(output_dir, "flow_visualization.png")
    with open(png_path, "wb") as f:
        f.write(png_data)
    print(f"\nVisualization saved to {png_path}")
