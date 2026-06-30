"""
示例 05：LangGraph 节点间状态通信
对应 PocketFlow：05_shared_store.py

PocketFlow vs LangGraph 关键区别：
- PocketFlow: 所有节点共享一个 shared dict，通过 prep 读、post 写
- LangGraph:  每个节点返回一个 dict，LangGraph 自动合并到全局 state
  （默认用"覆盖"策略合并，可以用 Annotated 自定义 reducer）

这是理解 LangGraph 数据流的核心：节点返回的 dict 是"增量更新"，
框架会自动将它们合并进全局状态。
"""

from typing import TypedDict
from langgraph.graph import StateGraph, START, END


class State(TypedDict):
    question: str
    language: str
    translated_question: str
    answer: str


def input_node(state: State) -> dict:
    """等价于 PocketFlow InputNode: 写入初始数据到 state"""
    print("[Input] 准备用户数据")
    data = {"question": "什么是 LangGraph？", "language": "zh"}
    print(
        f"[Input] 写入 state: question='{data['question']}', language='{data['language']}'"
    )
    return data  # LangGraph 自动将此 dict 合并到全局 state


def translate_node(state: State) -> dict:
    """等价于 PocketFlow TranslateNode: 从 state 读，处理后写回"""
    question = state["question"]
    language = state["language"]

    if language == "zh":
        translated = "What is LangGraph?"
    else:
        translated = question
    print(f"[Translate] 翻译结果：{translated}")
    print(f"[Translate] 写入 shared: translated_question='{translated}'")
    return {"translated_question": translated}


def answer_node(state: State) -> dict:
    """等价于 PocketFlow AnswerNode"""
    question = state["translated_question"]
    answer = f"Answer to '{question}': LangGraph is a framework for building stateful, multi-actor applications with LLMs."
    print(f"[Answer] 生成回答：{answer}")
    print(f"[Answer] 写入 shared: answer='{answer}'")
    return {"answer": answer}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("input", input_node)
    graph.add_node("translate", translate_node)
    graph.add_node("answer", answer_node)

    graph.add_edge(START, "input")
    graph.add_edge("input", "translate")
    graph.add_edge("translate", "answer")
    graph.add_edge("answer", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    # 注意：LangGraph 可以只传入必要的初始字段
    result = graph.invoke(
        {
            "question": "",
            "language": "",
            "translated_question": "",
            "answer": "",
        }
    )
    print("\n--- state 最终状态 ---")
    for key, value in result.items():
        print(f"  {key}: {value}")
