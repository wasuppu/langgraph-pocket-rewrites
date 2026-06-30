"""
Cookbook: 新闻简报策展 — LangGraph 版
对应 PocketFlow: pocketflow-newsletter/

SearchTopic(Send) → Synthesize
Send API 为每个主题搜索，LLM 合成最终简报
"""

import sys
import os
import operator
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
from langchain.chat_models import init_chat_model
from ddgs import DDGS


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)

TOPICS = ["AI agents", "open-source LLMs", "AI regulation"]


def search_web(query: str) -> str:
    results = DDGS().text(query, max_results=3)
    return "\n\n".join([
        f"Title: {r['title']}\nURL: {r['href']}\nSnippet: {r['body']}"
        for r in results
    ])


class State(TypedDict):
    topics: List[str]
    notes: Annotated[List[str], operator.add]
    newsletter: str


class SingleTopic(TypedDict):
    topic: str


def prepare(state: State) -> dict:
    print(f"🤔 Curating newsletter from {len(state['topics'])} topics...\n")
    return {}


def route_to_search(state: State):
    return [Send("search_topic", {"topic": t}) for t in state["topics"]]


def search_topic(state: SingleTopic) -> dict:
    topic = state["topic"]
    print(f"  🌐 Searching: {topic}")
    raw = search_web(topic)
    summary = llm.invoke(
        f"Summarize these search results about '{topic}' in 2-3 bullet points:\n{raw}"
    ).content
    return {"notes": [f"## {topic}\n{summary}"]}


def synthesize_node(state: State) -> dict:
    notes = "\n\n".join(state["notes"])
    newsletter = llm.invoke(
        f"Turn these research notes into a concise newsletter in markdown format:\n\n{notes}"
    ).content
    return {"newsletter": newsletter}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("prepare", prepare)
    graph.add_node("search_topic", search_topic)
    graph.add_node("synthesize", synthesize_node)

    graph.add_edge(START, "prepare")
    graph.add_conditional_edges("prepare", route_to_search, ["search_topic"])
    graph.add_edge("search_topic", "synthesize")
    graph.add_edge("synthesize", END)

    return graph.compile()


if __name__ == "__main__":
    topics = list(TOPICS)
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            topics.append(arg[2:])

    graph = create_graph()
    result = graph.invoke({"topics": topics, "notes": [], "newsletter": ""})

    print("\n📰 Newsletter:\n")
    print(result.get("newsletter", "No newsletter generated."))
