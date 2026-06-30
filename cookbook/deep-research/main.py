"""
Cookbook: 深度研究 (Deep Research) — LangGraph 版
对应 PocketFlow: pocketflow-deep-research/

递归 Map-Reduce: Planner → Researcher(Send) → Synthesizer → (research → Planner)
最多 2 轮循环，每轮生成 3 个搜索查询，聚合后自动生成研究报告
"""

import sys
import os
import operator
import yaml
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


def search_web(query: str, max_results: int = 3) -> str:
    """同 PocketFlow utils.search_web"""
    results = DDGS().text(query, max_results=max_results)
    return "\n\n".join([
        f"Title: {r['title']}\nURL: {r['href']}\nSnippet: {r['body']}"
        for r in results
    ])


# ========== State ==========


class State(TypedDict):
    topic: str
    feedback: str
    current_queries: List[str]
    notes: Annotated[List[str], operator.add]
    loop_count: int
    report: str


class SingleQuery(TypedDict):
    query: str


# ========== 节点 ==========


def planner_node(state: State) -> dict:
    """同 PocketFlow PlannerNode"""
    topic = state["topic"]
    feedback = state.get("feedback", "")

    if not feedback:
        instruction = f"Generate 3 diverse search queries to research: '{topic}'."
    else:
        instruction = (
            f"We are researching '{topic}'.\n"
            f"Gaps to fill: {feedback}\n\n"
            f"Generate 3 search queries to fill these gaps."
        )

    prompt = f"""{instruction}

Output ONLY yaml:
```yaml
queries:
  - "query 1"
  - "query 2"
  - "query 3"
```"""
    resp = llm.invoke(prompt)
    yaml_str = resp.content.split("```yaml")[1].split("```")[0].strip()
    queries = yaml.safe_load(yaml_str)["queries"]

    print(f"  🔍 Planner: {queries}")
    return {"current_queries": queries}


def route_to_researcher(state: State):
    return [Send("researcher", {"query": q}) for q in state["current_queries"]]


def researcher_node(state: SingleQuery) -> dict:
    """同 PocketFlow ResearcherNode.exec()"""
    query = state["query"]
    print(f"  🌐 Searching: {query}")
    raw = search_web(query)
    extracted = llm.invoke(
        f"Extract key facts relevant to this query. Be brief.\n\n"
        f"Query: {query}\nSearch result:\n{raw}"
    )
    return {"notes": [f"Q: {query}\nFacts: {extracted.content}"]}


def aggregator_node(state: State) -> dict:
    """聚合 researcher 结果后进入 synthesizer"""
    print(f"  📚 Researcher: collected {len(state['notes'])} sets of notes")
    return {}


def synthesizer_node(state: State) -> dict:
    """同 PocketFlow SynthesizerNode"""
    topic = state["topic"]
    notes = state.get("notes", [])
    loops = state.get("loop_count", 0)

    if loops >= 2:
        notes_text = "\n---\n".join(notes)
        report = llm.invoke(
            f"Write a concise research report on '{topic}' using these notes:\n{notes_text}"
        )
        print("  ✅ Synthesizer: report complete")
        return {"report": report.content}

    notes_text = "\n---\n".join(notes)
    prompt = f"""We are researching: "{topic}"

Notes collected:
{notes_text}

Is the information sufficient for a comprehensive report?

Output ONLY yaml:
```yaml
action: research
feedback: "what's missing"
```
OR
```yaml
action: finalize
content: "the final report in markdown"
```"""
    resp = llm.invoke(prompt)
    yaml_str = resp.content.split("```yaml")[1].split("```")[0].strip()
    result = yaml.safe_load(yaml_str)

    if result["action"] == "research":
        print(f"  🤔 Synthesizer: gaps found — {result.get('feedback', '')}")
        return {
            "loop_count": loops + 1,
            "feedback": result.get("feedback", ""),
        }
    else:
        print("  ✅ Synthesizer: report complete")
        return {"report": result["content"]}


def route_after_synthesizer(state: State) -> str:
    if state.get("report"):
        return "finalize"
    return "research"


def create_graph():
    graph = StateGraph(State)
    graph.add_node("planner", planner_node)
    graph.add_node("researcher", researcher_node)
    graph.add_node("aggregator", aggregator_node)
    graph.add_node("synthesizer", synthesizer_node)

    graph.add_edge(START, "planner")
    graph.add_conditional_edges("planner", route_to_researcher, ["researcher"])
    graph.add_edge("researcher", "aggregator")
    graph.add_edge("aggregator", "synthesizer")
    graph.add_conditional_edges("synthesizer", route_after_synthesizer, {
        "research": "planner",
        "finalize": END,
    })

    return graph.compile()


if __name__ == "__main__":
    default_topic = "The current state of quantum computing in 2025"
    topic = default_topic
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            topic = arg[2:]
            break

    print(f"🤔 Researching: {topic}\n")

    graph = create_graph()
    result = graph.invoke({
        "topic": topic, "feedback": "", "current_queries": [],
        "notes": [], "loop_count": 0, "report": "",
    })

    print("\n📄 Final Report:\n")
    print(result.get("report", "No report generated."))
