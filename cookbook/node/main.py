"""
Cookbook: Node 基本用法 — LangGraph 版
对应 PocketFlow: pocketflow-node/

演示节点函数的核心模式：从 state 读取 → 调用 LLM → 写回 state
"""

import os
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


class State(TypedDict):
    data: str
    summary: str


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


def summarize_node(state: State) -> dict:
    prompt = f"Summarize this text in 20 words:\n{state['data']}"
    response = llm.invoke(prompt)
    return {"summary": response.content}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("summarize", summarize_node)
    graph.add_edge(START, "summarize")
    graph.add_edge("summarize", END)
    return graph.compile()


if __name__ == "__main__":
    text = """
    PocketFlow is a minimalist LLM framework that models workflows as a Nested Directed Graph.
    Nodes handle simple LLM tasks, connecting through Actions for Agents.
    Flows orchestrate these nodes for Task Decomposition, and can be nested.
    It also supports Batch processing and Async execution.
    """

    graph = create_graph()
    result = graph.invoke({"data": text, "summary": ""})

    print("\nInput text:", text)
    print("\nSummary:", result["summary"])
