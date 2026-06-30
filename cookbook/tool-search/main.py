"""
Cookbook: 搜索工具 — LangGraph 版
对应 PocketFlow: pocketflow-tool-search/

Search → AnalyzeResults
使用 ddgs 真实搜索，LLM 分析结果生成总结和后续查询建议
"""

import os
import yaml
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model
from ddgs import DDGS


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


def search_web(query: str, num_results: int = 5) -> str:
    results = DDGS().text(query, max_results=num_results)
    return "\n\n".join([
        f"Title: {r['title']}\nURL: {r['href']}\nSnippet: {r['body']}"
        for r in results
    ])


class State(TypedDict):
    query: str
    num_results: int
    search_results: str
    analysis: dict | None


def search_node(state: State) -> dict:
    """同 PocketFlow SearchNode —— 使用 ddgs 真实搜索"""
    query = state.get("query", "")
    num_results = state.get("num_results", 5)

    if not query:
        return {"search_results": ""}

    results = search_web(query, num_results)
    return {"search_results": results}


def analyze_results_node(state: State) -> dict:
    """同 PocketFlow AnalyzeResultsNode —— LLM 分析搜索结果"""
    query = state.get("query", "")
    results = state.get("search_results", "")

    if not results:
        return {
            "analysis": {
                "summary": "No search results to analyze",
                "key_points": [],
                "follow_up_queries": [],
            }
        }

    prompt = f"""Analyze these search results for the query '{query}':

{results}

Output in YAML format:
```yaml
summary: |
    One paragraph summary of findings
key_points:
    - Key finding 1
    - Key finding 2
    - Key finding 3
follow_up_queries:
    - Suggested follow-up query 1
    - Suggested follow-up query 2
```"""
    resp = llm.invoke(prompt)
    yaml_str = resp.content.split("```yaml")[1].split("```")[0].strip()
    analysis = yaml.safe_load(yaml_str)

    print("\nSearch Analysis:")
    print("\nSummary:", analysis["summary"])
    print("\nKey Points:")
    for point in analysis["key_points"]:
        print(f"- {point}")
    print("\nSuggested Follow-up Queries:")
    for q in analysis["follow_up_queries"]:
        print(f"- {q}")

    return {"analysis": analysis}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("search", search_node)
    graph.add_node("analyze_results", analyze_results_node)

    graph.add_edge(START, "search")
    graph.add_edge("search", "analyze_results")
    graph.add_edge("analyze_results", END)

    return graph.compile()


if __name__ == "__main__":
    query = input("Enter search query: ")
    if not query:
        print("Error: Query is required")
    else:
        graph = create_graph()
        graph.invoke({
            "query": query, "num_results": 5,
            "search_results": "", "analysis": None,
        })
