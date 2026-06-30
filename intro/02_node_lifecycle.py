"""
示例 02：LangGraph 节点的执行模型
对应 PocketFlow：02_node_lifecycle.py

PocketFlow vs LangGraph 关键区别：
- PocketFlow: Node 三阶段 prep → exec → post，职责分离
- LangGraph:  单个函数完成全部逻辑，更灵活但需要自己组织
- PocketFlow: exec 不能访问 shared（纯计算）
- LangGraph:  节点函数直接访问整个 state，没有硬性隔离

理解这一点是掌握两种框架差异的关键。
"""

from typing import TypedDict
from langgraph.graph import StateGraph, START, END


class State(TypedDict):
    text: str
    summary: str


def summarize_node(state: State) -> State:
    """
    等价于 PocketFlow SummarizeNode:
      prep → 从 state 读取 text
      exec → 执行核心逻辑（模拟摘要）
      post → 将结果写回 state["summary"]

    注意 LangGraph 没有 prep/exec/post 的硬性分离，
    但你可以自己按注释分段，保持代码清晰。
    """
    # --- prep: 从 state 读取 ---
    text = state.get("text", "")
    print(f"[prep] 从 state 读取文本，长度 = {len(text)} 字符")

    # --- exec: 核心逻辑（这里用简单截取模拟摘要）---
    summary = text[:50] + "..." if len(text) > 50 else text
    print(f"[exec] 生成摘要：{summary}")

    # --- post: 写回 state，返回更新 ---
    print(f"[post] 摘要已写入 state['summary']")
    return {"summary": summary}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("summarize", summarize_node)
    graph.add_edge(START, "summarize")
    graph.add_edge("summarize", END)
    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    result = graph.invoke({
        "text": (
            "PocketFlow 是一个仅 100 行代码、零依赖的 LLM 应用框架。"
            "它通过 Node 和 Flow 两个核心抽象，覆盖了 LLM 应用开发中几乎所有的主流模式。"
        ),
        "summary": "",
    })
    print(f"\n最终结果：{result['summary']}")
