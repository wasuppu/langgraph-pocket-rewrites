"""
示例 10：LangGraph 循环/自校正模式
对应 PocketFlow：10_loop_pattern.py

PocketFlow vs LangGraph 关键区别：
- PocketFlow: post() 返回 action 指向前序节点形成循环
- LangGraph:  conditional_edges + 路由函数返回节点名实现循环
"""

from typing import TypedDict
from langgraph.graph import StateGraph, START, END


class State(TypedDict):
    question: str
    attempt: int
    current_answer: str
    final_answer: str


def generate_node(state: State) -> dict:
    """等价于 PocketFlow GenerateNode"""
    attempt = state.get("attempt", 0) + 1

    quality_map = {
        1: "LangGraph 是一个框架。",
        2: "LangGraph 是一个 LLM 框架，用于构建应用。",
        3: "LangGraph 是 LangChain 推出的有状态多角色 LLM 应用框架，支持图编排、状态管理和持久化。",
    }
    answer = quality_map.get(attempt, quality_map[3])
    print(f"  [生成] 第 {attempt} 次尝试：{answer}")
    return {"attempt": attempt, "current_answer": answer}


def check_node(state: State) -> dict:
    """等价于 PocketFlow CheckNode"""
    answer = state["current_answer"]
    score = len(answer)
    is_good = score >= 30
    print(f"  [检查] 长度 = {score}，{'合格' if is_good else '不合格'}")
    if is_good:
        return {"final_answer": answer}
    return {}


def route_after_check(state: State):
    """
    等价于 PocketFlow:
      check - "retry" >> generate
      check - "accept" >> output
    """
    if state.get("final_answer"):
        return "accept"
    return "retry"


def output_node(state: State) -> dict:
    answer = state["final_answer"]
    print(f"\n  [输出] 最终回答：{answer}")
    return {}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("generate", generate_node)
    graph.add_node("check", check_node)
    graph.add_node("output", output_node)

    graph.add_edge(START, "generate")
    graph.add_edge("generate", "check")

    graph.add_conditional_edges(
        "check",
        route_after_check,
        {
            "retry": "generate",
            "accept": "output",
        },
    )

    graph.add_edge("output", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()

    print("=== 循环/自校正模式示例 ===\n")
    result = graph.invoke(
        {
            "question": "什么是 LangGraph？",
            "attempt": 0,
            "current_answer": "",
            "final_answer": "",
        }
    )

    print(f"\n总尝试次数：{result['attempt']}")
