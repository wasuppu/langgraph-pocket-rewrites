"""
案例 01：聊天机器人 (ChatBot) — LangGraph 版
对应 PocketFlow：01_chatbot.py

模式：链式 + 循环
演示：
- 三个节点组成多轮对话循环：GetInput → CallLLM → SendReply → (循环)
- 对话历史存储在 state["history"] 中
- 输入 "quit" 退出对话

PocketFlow vs LangGraph 关键区别：
- PocketFlow: post() 返回 "end" 直接终止流程
- LangGraph:  conditional_edges 返回 END 结束图执行
"""

from typing import TypedDict, List, Annotated
import operator
from langgraph.graph import StateGraph, START, END

# ========== 模拟 LLM ==========


def mock_call_llm(history: list) -> str:
    last_msg = history[-1]["content"] if history else ""
    last_lower = last_msg.lower()

    if "你好" in last_msg or "hello" in last_lower:
        return "你好！我是 LangGraph 聊天助手，有什么可以帮你的？"
    elif "langgraph" in last_lower:
        return "LangGraph 是 LangChain 推出的有状态多角色 LLM 应用框架，支持图编排、状态持久化和人工干预。"
    elif "谢谢" in last_msg:
        return "不客气！还有其他问题吗？"
    else:
        return f"你说的是「{last_msg}」，这个话题很有趣！你还想了解什么？"


# ========== State ==========


class State(TypedDict):
    history: Annotated[list, operator.add]  # 对话历史


# ========== 节点定义 ==========


def get_input_node(state: State) -> dict:
    user_input = input("You: ")
    return {"history": [{"role": "user", "content": user_input}]}


def call_llm_node(state: State) -> dict:
    response = mock_call_llm(state["history"])
    return {"history": [{"role": "assistant", "content": response}]}


def send_reply_node(state: State) -> dict:
    reply = state["history"][-1]["content"]
    print(f"AI: {reply}")
    return {}


# --- 路由函数 ---


def route_after_input(state: State):
    """等价于 PocketFlow: post() 返回 "end" 或 "default" """
    last_msg = state["history"][-1]["content"]
    if last_msg.lower() == "quit":
        return END
    return "default"


def route_after_reply(state: State):
    return "continue"


def create_graph():
    graph = StateGraph(State)
    graph.add_node("get_input", get_input_node)
    graph.add_node("call_llm", call_llm_node)
    graph.add_node("send_reply", send_reply_node)

    graph.add_edge(START, "get_input")

    # 条件路由：quit → END / default → call_llm
    graph.add_conditional_edges(
        "get_input",
        route_after_input,
        {"default": "call_llm", END: END},
    )

    graph.add_edge("call_llm", "send_reply")
    graph.add_conditional_edges(
        "send_reply",
        route_after_reply,
        {"continue": "get_input"},
    )

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()

    print("=== LangGraph 聊天机器人 ===")
    print("输入 'quit' 退出对话\n")
    graph.invoke({"history": []})

    print("\n对话结束！")
