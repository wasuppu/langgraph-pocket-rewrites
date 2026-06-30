"""
Cookbook: 多轮对话 — LangGraph 版
对应 PocketFlow: pocketflow-chat/

最简单的聊天循环：用户输入 → LLM 回复 → 循环
使用 conditional_edges 实现"continue" 自环
"""

import os
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    messages: List[dict]


def chat_node(state: State) -> dict:
    if not state.get("messages"):
        state["messages"] = []
        print("Welcome to the chat! Type 'exit' to end the conversation.")

    user_input = input("\nYou: ")

    if user_input.lower() == "exit":
        print("\nGoodbye!")
        return {"messages": [{"role": "stop", "content": "exit"}]}

    # 构建对话上下文
    conversation = ""
    for msg in state["messages"]:
        role = "User" if msg["role"] == "user" else "Assistant"
        conversation += f"{role}: {msg['content']}\n"
    conversation += f"User: {user_input}\nAssistant:"

    response = llm.invoke(conversation)
    print(f"\nAssistant: {response.content}")

    return {"messages": [
        {"role": "user", "content": user_input},
        {"role": "assistant", "content": response.content},
    ]}


def route_after_chat(state: State) -> str:
    last = state["messages"][-1] if state["messages"] else None
    if last and last.get("role") == "stop":
        return "end"
    return "continue"


def create_graph():
    graph = StateGraph(State)
    graph.add_node("chat", chat_node)
    graph.add_edge(START, "chat")
    graph.add_conditional_edges("chat", route_after_chat, {
        "continue": "chat",
        "end": END,
    })
    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    graph.invoke({"messages": []})
