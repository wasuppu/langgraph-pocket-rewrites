"""
案例 04：搜索智能体 — LangGraph 版
对应 PocketFlow：04_search_agent.py

模式：循环 + 条件分支
演示：
- Think → Act → Observe 的智能体核心循环
- ThinkNode 自主决策是否需要更多搜索
- 条件分支：need_more → 继续搜索 / enough → 生成答案
"""

from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END

# ========== 模拟工具函数 ==========

_SEARCH_DB = {
    "LangGraph 框架": [
        "LangGraph 是基于 LangChain 的有状态图编排框架",
        "支持 StateGraph、Send API、持久化等核心特性",
    ],
    "LangGraph 设计模式": [
        "支持链式调用、条件分支、循环重试、子图嵌套、并行处理",
        "所有模式都是 StateGraph + 函数式节点的自然组合",
    ],
    "LangGraph 安装": [
        "pip install langgraph 即可安装",
        "依赖 langchain-core 和 langgraph-checkpoint",
    ],
}


def mock_web_search(query: str) -> list[str]:
    results = []
    for key, values in _SEARCH_DB.items():
        if any(word in query for word in key.split()):
            results.extend(values)
    if not results:
        results = [f"未找到关于 '{query}' 的相关结果"]
    return results


_search_count = 0


def mock_call_llm(prompt: str) -> str:
    global _search_count
    if "请决定" in prompt or "决定" in prompt:
        _search_count += 1
        if _search_count <= 2:
            return "LangGraph 设计模式"
        return "ENOUGH"
    elif "搜索结果回答" in prompt or "基于" in prompt:
        return "LangGraph 是一个基于 LangChain 的有状态图编排框架，支持持久化和多种设计模式，通过 pip install langgraph 安装。"
    return prompt


# ========== State ==========


class State(TypedDict):
    question: str
    search_results: List[str]
    search_query: str
    answer: str


# ========== 节点定义 ==========


def think_node(state: State) -> dict:
    prompt = f"""问题：{state['question']}
已有信息：{state['search_results']}
请决定：还需要搜索什么？输出搜索关键词，或输出 ENOUGH 表示信息充分。"""
    decision = mock_call_llm(prompt)
    print(f"[Think] 决策：{decision}")
    if "ENOUGH" in decision:
        return {"search_query": ""}  # 清除旧值，让路由走到 enough 分支
    return {"search_query": decision}


def route_after_think(state: State):
    """等价于 PocketFlow: think - "enough" >> synthesize / think - "need_more" >> search"""
    if state.get("search_query"):
        return "need_more"
    return "enough"


def search_node(state: State) -> dict:
    query = state["search_query"]
    results = mock_web_search(query)
    print(f"[Search] 查询 '{query}'，找到 {len(results)} 条结果")
    for r in results:
        print(f"  - {r}")
    return {"search_results": results}


def synthesize_node(state: State) -> dict:
    prompt = (
        f"基于以下搜索结果回答问题...\n{state['question']}\n{state['search_results']}"
    )
    answer = mock_call_llm(prompt)
    print(f"[Synthesize] 最终答案：{answer}")
    return {"answer": answer}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("think", think_node)
    graph.add_node("search", search_node)
    graph.add_node("synthesize", synthesize_node)

    graph.add_edge(START, "think")

    graph.add_conditional_edges(
        "think",
        route_after_think,
        {
            "need_more": "search",
            "enough": "synthesize",
        },
    )

    graph.add_edge("search", "think")  # 搜索后回到思考
    graph.add_edge("synthesize", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()

    print("=== 搜索智能体示例 ===\n")
    result = graph.invoke(
        {
            "question": "LangGraph 是什么？有哪些设计模式？",
            "search_results": [],
            "search_query": "",
            "answer": "",
        }
    )

    print(f"\n最终答案：{result['answer']}")
