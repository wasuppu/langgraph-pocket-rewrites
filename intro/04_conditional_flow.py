"""
示例 04：LangGraph 条件分支
对应 PocketFlow：04_conditional_flow.py

PocketFlow vs LangGraph 关键区别：
- PocketFlow: node - "action" >> target (post() 返回 action 字符串)
- LangGraph:  add_conditional_edges() + 路由函数返回节点名

这是两种框架最大的语法差异之一。
LangGraph 需要单独写一个路由函数来决定下一步走哪个节点。
"""

from typing import TypedDict, Literal
from langgraph.graph import StateGraph, START, END


class State(TypedDict):
    score: int
    decision: str
    result: str


# --- 节点函数 ---

def review_node(state: State) -> dict:
    """等价于 PocketFlow ReviewNode"""
    score = state.get("score", 0)
    print(f"[Review] 审核分数：{score}")
    decision = "approve" if score >= 60 else "reject"
    return {"decision": decision}


# --- 路由函数（LangGraph 特有） ---
# PocketFlow 中，post() 返回 action 字符串来决定下一个节点。
# LangGraph 中，需要一个独立的路由函数来返回下一个节点名。

def route_after_review(state: State) -> Literal["approve", "reject"]:
    """等价于 PocketFlow: review - "approve" >> approve / review - "reject" >> reject"""
    return state["decision"]


def approve_node(state: State) -> dict:
    print("[Approve] 审核通过！恭喜！")
    return {"result": "审核通过"}


def reject_node(state: State) -> dict:
    print("[Reject] 审核未通过，请重试。")
    return {"result": "审核未通过"}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("review", review_node)
    graph.add_node("approve", approve_node)
    graph.add_node("reject", reject_node)

    graph.add_edge(START, "review")

    # LangGraph 用 add_conditional_edges 替代 PocketFlow 的 - "action" >> 语法
    graph.add_conditional_edges(
        "review",
        route_after_review,
        {
            "approve": "approve",
            "reject": "reject",
        },
    )

    graph.add_edge("approve", END)
    graph.add_edge("reject", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()

    print("--- 测试 1：分数 80 ---")
    result1 = graph.invoke({"score": 80, "decision": "", "result": ""})
    print(f"结果：{result1['result']}\n")

    print("--- 测试 2：分数 45 ---")
    result2 = graph.invoke({"score": 45, "decision": "", "result": ""})
    print(f"结果：{result2['result']}")
