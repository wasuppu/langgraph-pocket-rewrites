"""
Cookbook: LLM 流式输出 — LangGraph 版
对应 PocketFlow: pocketflow-llm-streaming/

LangGraph 原生支持流式：使用 astream 或 stream_mode
本例展示带用户中断的流式输出
"""

import os
import threading
import time
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    prompt: str
    interrupt_event: threading.Event
    result: str


def stream_node(state: State) -> dict:
    """同 PocketFlow StreamNode —— 流式输出，支持用户中断"""
    interrupt_event = state.get("interrupt_event")
    if interrupt_event is None:
        interrupt_event = threading.Event()

    def wait_for_interrupt():
        input("Press ENTER at any time to interrupt streaming...\n")
        interrupt_event.set()

    listener = threading.Thread(target=wait_for_interrupt)
    listener.start()

    full_response = ""
    for chunk in llm.stream(state["prompt"]):
        if interrupt_event.is_set():
            print("\nUser interrupted streaming.")
            break
        content = chunk.content if hasattr(chunk, "content") else str(chunk)
        print(content, end="", flush=True)
        full_response += content
        time.sleep(0.02)

    interrupt_event.set()
    listener.join()
    return {"result": full_response}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("stream", stream_node)
    graph.add_edge(START, "stream")
    graph.add_edge("stream", END)
    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    graph.invoke({
        "prompt": "What's the meaning of life?",
        "interrupt_event": threading.Event(),
        "result": "",
    })
