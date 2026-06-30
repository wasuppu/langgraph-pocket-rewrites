"""
Cookbook: 追踪 (Tracing) — LangGraph 版
对应 PocketFlow: pocketflow-tracing/

LangGraph 原生支持 LangSmith 追踪，同时也兼容 Langfuse 回调。
本例展示如何使用 Langfuse callback 追踪 LangGraph 执行。
"""

import os
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from dotenv import load_dotenv

load_dotenv()


class State(TypedDict):
    name: str
    greeting: str
    uppercase_greeting: str


def greeting_node(state: State) -> dict:
    """同 PocketFlow GreetingNode"""
    name = state.get("name", "World")
    greeting = f"Hello, {name}!"
    return {"greeting": greeting}


def uppercase_node(state: State) -> dict:
    """同 PocketFlow UppercaseNode"""
    greeting = state.get("greeting", "")
    return {"uppercase_greeting": greeting.upper()}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("greeting", greeting_node)
    graph.add_node("uppercase", uppercase_node)

    graph.add_edge(START, "greeting")
    graph.add_edge("greeting", "uppercase")
    graph.add_edge("uppercase", END)

    return graph.compile()


if __name__ == "__main__":
    print("🚀 Starting LangGraph Tracing Example")
    print("=" * 50)

    graph = create_graph()

    # === 方式 1: LangSmith（默认） ===
    # 设置环境变量后自动追踪:
    #   LANGCHAIN_TRACING_V2=true
    #   LANGCHAIN_API_KEY=your-key
    #   LANGCHAIN_PROJECT=your-project

    # === 方式 2: Langfuse callback ===
    # 如果 LANGFUSE_PUBLIC_KEY 在 .env 中，使用 Langfuse
    if os.getenv("LANGFUSE_PUBLIC_KEY"):
        from langfuse.langchain import CallbackHandler
        langfuse_handler = CallbackHandler()
        config = {"callbacks": [langfuse_handler]}
    else:
        config = {}

    shared = {"name": "LangGraph User", "greeting": "", "uppercase_greeting": ""}
    print(f"📥 Input: {shared}")

    try:
        result = graph.invoke(shared, config)
        print(f"📤 Output: {result}")
        print("✅ Flow completed successfully!")
        if result.get("uppercase_greeting"):
            print(f"🎉 Final greeting: {result['uppercase_greeting']}")
    except Exception as e:
        print(f"❌ Flow failed with error: {e}")
        raise

    print("\n📊 Check your Langfuse/LangSmith dashboard to see the trace!")
