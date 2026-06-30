"""
案例 12：Agentic Coding — LangGraph 版
对应 PocketFlow：12_agentic_coding/

模式：搜索智能体（DecideAction → Search → DecideAction 循环）
演示：
- DecideAction：决定下一步是搜索还是回答
- Search：执行搜索
- Answer（SafeAnswer）：生成最终回答，支持重试 + 兜底

PocketFlow 项目结构: utils/ + nodes.py + flow.py + main.py
LangGraph: 单文件, 节点 = 函数, 图 = StateGraph
"""

import operator
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END

# ========== 工具函数（等价于 PocketFlow utils/）==========


def call_llm(prompt: str) -> str:
    """模拟 LLM（等价于 utils/call_llm.py）"""
    if "SEARCH" in prompt.upper() or "搜索" in prompt:
        if "已有信息" in prompt and len(prompt) > 200:
            return "ANSWER"
        return "SEARCH PocketFlow 设计模式"
    if "ANSWER" in prompt.upper() or "回答" in prompt:
        return "PocketFlow 是一个 100 行代码的极简 LLM 框架，支持多种设计模式。"
    return f"模拟回复：{prompt[:50]}..."


def search_web(query: str) -> list[str]:
    """模拟网页搜索（等价于 utils/search_web.py）"""
    mock_db = {
        "PocketFlow": [
            "PocketFlow 是一个 100 行代码的极简 LLM 框架",
            "支持 Node、Flow、BatchNode、AsyncNode 等核心抽象",
        ],
        "设计模式": [
            "六大设计模式：链式调用、条件分支、循环重试、嵌套子流程、批量处理、并行执行",
        ],
    }
    results = []
    for key, values in mock_db.items():
        if key.lower() in query.lower():
            results.extend(values)
    return results or [f"未找到关于 '{query}' 的结果"]


# ========== State ==========


class State(TypedDict):
    question: str
    context: Annotated[List[str], operator.add]
    search_query: str
    answer: str


# ========== 节点定义 ==========


def decide_action_node(state: State) -> dict:
    """等价于 PocketFlow DecideAction"""
    question = state["question"]
    context = state.get("context", [])

    prompt = f"""问题：{question}
已有信息：{context}
请决定下一步：SEARCH <关键词> 或 ANSWER。"""
    decision = call_llm(prompt)
    print(f"[Decide] LLM 决策：{decision}")

    if "SEARCH" in decision.upper():
        return {"search_query": decision.replace("SEARCH", "").strip()}

    return {"search_query": ""}  # 清除旧值，让路由走到 answer


def route_after_decide(state: State):
    """等价于 PocketFlow: decide - "search" >> search / decide - "answer" >> answer"""
    if state.get("search_query"):
        return "search"
    return "answer"


def search_node(state: State) -> dict:
    """等价于 PocketFlow Search"""
    query = state.get("search_query", state["question"])
    print(f"[Search] 搜索：{query}")
    results = search_web(query)
    for r in results:
        print(f"  - {r}")
    return {"context": results}


def answer_node(state: State) -> dict:
    """等价于 PocketFlow Answer / SafeAnswer"""
    question = state["question"]
    context = state.get("context", [])

    if not question:
        return {"answer": "抱歉，当前无法生成答案，请稍后再试。"}

    prompt = f"""请基于以下信息回答问题：
{context}

问题：{question}"""
    answer = call_llm(prompt)
    return {"answer": answer}


def create_graph(safe_mode: bool = False):
    """等价于 PocketFlow flow.py: create_agent_flow()"""
    graph = StateGraph(State)

    graph.add_node("decide_action", decide_action_node)
    graph.add_node("search", search_node)
    graph.add_node("answer", answer_node)

    graph.add_edge(START, "decide_action")

    graph.add_conditional_edges(
        "decide_action",
        route_after_decide,
        {
            "search": "search",
            "answer": "answer",
        },
    )

    graph.add_edge("search", "decide_action")  # 搜索后回到决策
    graph.add_edge("answer", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()

    print("=== Agentic Coding 示例 ===\n")
    print(f"问题：PocketFlow 有哪些设计模式？\n")

    result = graph.invoke({"question": "PocketFlow 有哪些设计模式？"})

    print(f"\nAnswer: {result.get('answer')}")
