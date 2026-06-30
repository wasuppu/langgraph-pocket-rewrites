"""
示例 03：LangGraph 链式调用（顺序边）
对应 PocketFlow：03_flow_chain.py

PocketFlow vs LangGraph 关键区别：
- PocketFlow: node_a >> node_b >> node_c（操作符重载）
- LangGraph:  graph.add_edge("a", "b") + add_edge("b", "c")
- 两种语法表达同样的意图：顺序执行节点链
"""

from typing import TypedDict
from langgraph.graph import StateGraph, START, END


class State(TypedDict):
    question: str
    answer: str
    formatted_answer: str


# --- PocketFlow 的 FetchNode ≈ LangGraph 的 fetch_node ---

def fetch_node(state: State) -> dict:
    question = state.get("question", "")
    print(f"[Fetch] 收到问题：{question}")
    return {"question": question}


# --- PocketFlow 的 ThinkNode ≈ LangGraph 的 think_node ---

def think_node(state: State) -> dict:
    question = state["question"]
    answer = f"关于「{question}」，LangGraph 的回答是：这是一个很好的问题！"
    print(f"[Think] 生成回答：{answer}")
    return {"answer": answer}


# --- PocketFlow 的 OutputNode ≈ LangGraph の output_node ---

def output_node(state: State) -> dict:
    answer = state["answer"]
    formatted = f"=== 回答 ===\n{answer}\n============"
    print(f"[Output] 格式化完成")
    print(formatted)
    return {"formatted_answer": formatted}


def create_graph():
    """等价于 fetch >> think >> output"""
    graph = StateGraph(State)
    graph.add_node("fetch", fetch_node)
    graph.add_node("think", think_node)
    graph.add_node("output", output_node)

    # LangGraph 用 add_edge 替代 PocketFlow 的 >> 操作符
    graph.add_edge(START, "fetch")
    graph.add_edge("fetch", "think")
    graph.add_edge("think", "output")
    graph.add_edge("output", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    graph.invoke({
        "question": "什么是 LangGraph？",
        "answer": "",
        "formatted_answer": "",
    })
