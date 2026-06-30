"""
案例 09：思维链推理 (Chain-of-Thought) — LangGraph 版
对应 PocketFlow：09_chain_of_thought.py

模式：循环 + 自检
演示：
- StepReason：逐步推理
- Verify：验证推理过程
- 发现错误时回到推理节点重做
- 验证通过后输出最终结论
"""

import operator
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END


# ========== 模拟 LLM 推理 ==========

def mock_reason(question: str, steps: list) -> str:
    reasoning_chain = [
        "STEP: 首先，LangGraph 的核心是 StateGraph：用 TypedDict 定义状态，函数式节点处理数据。",
        "STEP: 每个节点返回增量 dict 更新状态，LangGraph 自动合并，无需手动管理 state。",
        "STEP: 通过 add_edge 和 add_conditional_edges 编排节点间的执行顺序和分支逻辑。",
        "ANSWER: LangGraph 通过 StateGraph（类型化状态）+ 函数式节点（增量更新）+ 图编排（边和条件路由），"
        "实现了 LLM 应用的状态管理、流程控制、持久化等核心能力。",
    ]
    idx = min(len(steps), len(reasoning_chain) - 1)
    return reasoning_chain[idx]


def mock_verify(steps: list, latest: str) -> str:
    if "ANSWER" in latest:
        return "验证通过：推理过程完整，逻辑自洽。"
    if len(steps) < 2:
        return "验证通过，但推理不完整，请继续推理下一步。"
    return "验证通过：当前推理步骤正确。"


# ========== State ==========
# 注意：steps 使用 Annotated[List, operator.add] 实现 append 语义，
# 而不是默认的覆盖语义。这是 LangGraph 中"累加列表"的标准写法。

class State(TypedDict):
    question: str
    steps: Annotated[List[str], operator.add]
    latest_step: str
    answer: str


# ========== 节点定义 ==========

def step_reason_node(state: State) -> dict:
    """等价于 PocketFlow StepReason"""
    result = mock_reason(state["question"], state.get("steps", []))
    print(f"[推理] {result}")
    return {
        "steps": [result],
        "latest_step": result,
    }


def verify_node(state: State) -> dict:
    """等价于 PocketFlow Verify"""
    verification = mock_verify(state["steps"], state["latest_step"])
    print(f"[验证] {verification}")
    return {}


def route_after_verify(state: State):
    """等价于 PocketFlow: verify - "error" >> step_reason / "continue" >> step_reason / "ok" >> conclude"""
    latest = state["latest_step"]

    if "ANSWER" in latest:
        return "ok"

    return "continue"


def conclude_node(state: State) -> dict:
    """等价于 PocketFlow Conclude"""
    answer = state["steps"][-1]
    if "ANSWER:" in answer:
        answer = answer.split("ANSWER:")[1].strip()
    print(f"\n[结论] {answer}")
    return {"answer": answer}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("step_reason", step_reason_node)
    graph.add_node("verify", verify_node)
    graph.add_node("conclude", conclude_node)

    graph.add_edge(START, "step_reason")
    graph.add_edge("step_reason", "verify")

    graph.add_conditional_edges(
        "verify",
        route_after_verify,
        {
            "ok": "conclude",
            "continue": "step_reason",
        },
    )

    graph.add_edge("conclude", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()

    print("=== 思维链推理示例 ===\n")
    result = graph.invoke({
        "question": "LangGraph 如何实现 LLM 应用框架？",
        "steps": [],
        "latest_step": "",
        "answer": "",
    })

    print(f"\n推理步数：{len(result['steps'])}")
