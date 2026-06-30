"""
Cookbook: Flow 编排 — LangGraph 版
对应 PocketFlow: pocketflow-flow/

交互式文本转换：Input → Transform → (循环或退出)
用 conditional_edges 实现分支路由，纯状态流转，不使用 LLM。
"""

from typing import TypedDict
from langgraph.graph import StateGraph, START, END


class State(TypedDict):
    text: str
    choice: str


def text_input_node(state: State) -> dict:
    # 等价于 PocketFlow TextInput.prep(): 如果 text 不存在则获取
    text = state.get("text", "")
    if not text:
        text = input("\nEnter text to convert: ")

    # 等价于 PocketFlow TextInput.post(): 每次都展示菜单获取选项
    print("\nChoose transformation:")
    print("1. Convert to UPPERCASE")
    print("2. Convert to lowercase")
    print("3. Reverse text")
    print("4. Remove extra spaces")
    print("5. Exit")
    choice = input("\nYour choice (1-5): ")

    return {"text": text, "choice": choice}


def route_after_input(state: State) -> str:
    if state.get("choice") == "5":
        return "exit"
    return "transform"


def text_transform_node(state: State) -> dict:
    text = state["text"]
    choice = state["choice"]

    if choice == "1":
        result = text.upper()
    elif choice == "2":
        result = text.lower()
    elif choice == "3":
        result = text[::-1]
    elif choice == "4":
        result = " ".join(text.split())
    else:
        result = "Invalid option!"

    print("\nResult:", result)

    if input("\nConvert another text? (y/n): ").lower() == "y":
        return {"text": "", "choice": ""}  # 清空 text 触发重新输入
    return {"choice": "exit"}  # 退出信号


def route_after_transform(state: State) -> str:
    if state.get("choice") == "exit":
        return "exit"
    return "input"


def create_graph():
    graph = StateGraph(State)
    graph.add_node("text_input", text_input_node)
    graph.add_node("text_transform", text_transform_node)

    graph.add_edge(START, "text_input")
    graph.add_conditional_edges(
        "text_input",
        route_after_input,
        {
            "transform": "text_transform",
            "exit": END,
        },
    )
    graph.add_conditional_edges(
        "text_transform",
        route_after_transform,
        {
            "input": "text_input",
            "exit": END,
        },
    )
    return graph.compile()


if __name__ == "__main__":
    print("\nWelcome to Text Converter!")
    print("=========================")
    graph = create_graph()
    graph.invoke({"text": "", "choice": ""})
    print("\nThank you for using Text Converter!")
