"""
Cookbook: Hello World — LangGraph 版
对应 PocketFlow: pocketflow-hello-world/

最简 StateGraph：单个节点 + 单次 LLM 调用
"""

import os
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


class State(TypedDict):
    question: str
    answer: str


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


def answer_node(state: State) -> dict:
    response = llm.invoke(state["question"])
    return {"answer": response.content}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("answer", answer_node)
    graph.add_edge(START, "answer")
    graph.add_edge("answer", END)
    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    result = graph.invoke({
        "question": "In one sentence, what's the end of universe?",
        "answer": "",
    })
    print("Question:", result["question"])
    print("Answer:", result["answer"])
