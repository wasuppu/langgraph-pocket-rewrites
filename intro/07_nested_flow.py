"""
示例 07：LangGraph 子图（嵌套流程）
对应 PocketFlow：07_nested_flow.py

PocketFlow vs LangGraph 关键区别：
- PocketFlow: Flow 本身就是 Node 的子类，可直接嵌入父 Flow
- LangGraph:  用 StateGraph 作为子图，通过 add_node 嵌入父图
"""

from typing import TypedDict
from langgraph.graph import StateGraph, START, END

# ========== State ==========


class MainState(TypedDict):
    raw_input: str
    data: str
    format_valid: bool
    length_valid: bool
    result: str


# ========== 子图：数据验证 ==========


def validate_format_node(state: MainState) -> dict:
    data = state.get("data", "")
    is_valid = len(data) > 0
    print(f"  [子流程-格式验证] 数据 '{data}' 格式{'有效' if is_valid else '无效'}")
    return {"format_valid": is_valid}


def validate_length_node(state: MainState) -> dict:
    data = state.get("data", "")
    is_valid = len(data) <= 100
    print(f"  [子流程-长度验证] 长度 {len(data)}，{'通过' if is_valid else '超限'}")
    return {"length_valid": is_valid}


def create_validation_subgraph():
    """等价于 PocketFlow: validate_format >> validate_length → Flow"""
    subgraph = StateGraph(MainState)
    subgraph.add_node("validate_format", validate_format_node)
    subgraph.add_node("validate_length", validate_length_node)
    subgraph.add_edge(START, "validate_format")
    subgraph.add_edge("validate_format", "validate_length")
    subgraph.add_edge("validate_length", END)
    return subgraph.compile()


# ========== 主图 ==========


def prepare_node(state: MainState) -> dict:
    raw_input = state.get("raw_input", "")
    cleaned = raw_input.strip()
    print(f"[主流程-准备] 清洗数据：'{raw_input}' → '{cleaned}'")
    return {"data": cleaned}


def process_node(state: MainState) -> dict:
    data = state["data"]
    format_ok = state.get("format_valid", False)
    length_ok = state.get("length_valid", False)

    if format_ok and length_ok:
        result = f"成功处理数据：{data}"
    else:
        result = f"数据验证未通过，跳过处理"
    print(f"[主流程-处理] {result}")
    print(f"[主流程-完成] {result}")
    return {"result": result}


def create_main_graph():
    """等价于 PocketFlow: prepare >> validation_flow >> process"""
    validation_subgraph = create_validation_subgraph()

    graph = StateGraph(MainState)
    graph.add_node("prepare", prepare_node)
    graph.add_node("validation", validation_subgraph)
    graph.add_node("process", process_node)

    graph.add_edge(START, "prepare")
    graph.add_edge("prepare", "validation")
    graph.add_edge("validation", "process")
    graph.add_edge("process", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_main_graph()
    print("=== 嵌套 Flow 示例 ===\n")
    graph.invoke(
        {
            "raw_input": "  LangGraph 是构建有状态 LLM 应用的框架  ",
            "data": "",
            "format_valid": False,
            "length_valid": False,
            "result": "",
        }
    )
