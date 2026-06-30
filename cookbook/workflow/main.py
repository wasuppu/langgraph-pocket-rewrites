"""
Cookbook: 写作工作流 — LangGraph 版
对应 PocketFlow: pocketflow-workflow/

链式 pipeline: 大纲 → 初稿 → 润色 → 终稿
三个节点顺序执行，state 自动传递中间结果
"""

import sys
import os
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    topic: str
    outline: str
    draft: str
    final_article: str


def outline_node(state: State) -> dict:
    prompt = f"Create a detailed outline for an article about {state['topic']}"
    response = llm.invoke(prompt)
    return {"outline": response.content}


def write_draft_node(state: State) -> dict:
    prompt = f"Write content based on this outline:\n{state['outline']}"
    response = llm.invoke(prompt)
    return {"draft": response.content}


def review_node(state: State) -> dict:
    prompt = f"Review and improve this draft:\n{state['draft']}"
    response = llm.invoke(prompt)
    return {"final_article": response.content}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("outline", outline_node)
    graph.add_node("write_draft", write_draft_node)
    graph.add_node("review", review_node)

    graph.add_edge(START, "outline")
    graph.add_edge("outline", "write_draft")
    graph.add_edge("write_draft", "review")
    graph.add_edge("review", END)

    return graph.compile()


if __name__ == "__main__":
    topic = "AI Safety"
    for arg in sys.argv[1:]:
        topic = " ".join(sys.argv[1:])
        break

    print(f"\n=== Starting Article Workflow on Topic: {topic} ===\n")

    graph = create_graph()
    result = graph.invoke({
        "topic": topic,
        "outline": "",
        "draft": "",
        "final_article": "",
    })

    print("\n=== Workflow Completed ===\n")
    print(f"Topic: {result['topic']}")
    print(f"Outline Length: {len(result['outline'])} characters")
    print(f"Draft Length: {len(result['draft'])} characters")
    print(f"Final Article Length: {len(result['final_article'])} characters")
