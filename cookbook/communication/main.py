"""
Cookbook: 节点间通信 — LangGraph 版
对应 PocketFlow: pocketflow-communication/

纯状态传递循环：TextInput → WordCounter → ShowStats → (继续或退出)
不使用 LLM，专注于展示 state 在节点间如何流动。
"""

from typing import TypedDict
from langgraph.graph import StateGraph, START, END


class Stats(TypedDict):
    total_texts: int
    total_words: int


class State(TypedDict):
    text: str
    stats: Stats


def text_input_node(state: State) -> dict:
    """等价于 PocketFlow TextInput: prep 获取输入, post 更新统计并返回 action"""
    user_input = input("Enter text (or 'q' to quit): ")

    # 初始化或更新统计（对应 PocketFlow TextInput.post()）
    stats = state.get("stats", {"total_texts": 0, "total_words": 0})
    if user_input != "q":
        stats["total_texts"] += 1

    return {"text": user_input, "stats": stats}


def route_after_input(state: State) -> str:
    if state["text"] == "q":
        return "exit"
    return "count"


def word_counter_node(state: State) -> dict:
    """等价于 PocketFlow WordCounter: exec 计算单词数, post 更新统计"""
    text = state["text"]
    word_count = len(text.split())

    stats = state["stats"]
    stats["total_words"] += word_count

    return {"stats": stats}


def show_stats_node(state: State) -> dict:
    """等价于 PocketFlow ShowStats: 展示统计信息"""
    stats = state["stats"]
    print(f"\nStatistics:")
    print(f"- Texts processed: {stats['total_texts']}")
    print(f"- Total words: {stats['total_words']}")
    avg = stats["total_words"] / stats["total_texts"]
    print(f"- Average words per text: {avg:.1f}\n")
    return {}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("text_input", text_input_node)
    graph.add_node("word_counter", word_counter_node)
    graph.add_node("show_stats", show_stats_node)

    graph.add_edge(START, "text_input")
    graph.add_conditional_edges("text_input", route_after_input, {
        "count": "word_counter",
        "exit": END,
    })
    graph.add_edge("word_counter", "show_stats")
    graph.add_edge("show_stats", "text_input")
    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    graph.invoke({"text": "", "stats": {"total_texts": 0, "total_words": 0}})
