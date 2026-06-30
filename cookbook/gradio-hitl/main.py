"""
Cookbook: Gradio 人工介入 (HITL) — LangGraph 版
对应 PocketFlow: pocketflow-gradio-hitl/

Gradio ChatInterface + LangGraph 后台处理
用户消息 → LangGraph 图执行（线程池）→ 流式返回
"""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
import os

import gradio as gr
from gradio import ChatMessage

from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)

chatflow_thread_pool = ThreadPoolExecutor(max_workers=5, thread_name_prefix="chatflow_worker")


class ChatState(dict):
    query: str
    history: list
    queue: Queue
    flow_queue: Queue


def think_node(state: ChatState) -> dict:
    thought = f"Analyzing query: {state['query']}"
    state["flow_queue"].put(thought)
    return {}


def chat_node(state: ChatState) -> dict:
    query = state["query"]
    history = state.get("history", [])

    context = ""
    for m in history[-8:]:
        if isinstance(m, dict):
            context += f"{m.get('role', 'user')}: {m.get('content', '')}\n"

    prompt = f"{context}User: {query}\nAssistant:"
    response = llm.invoke(prompt).content

    state["queue"].put(response)
    return {}


def create_graph():
    graph = StateGraph(ChatState)
    graph.add_node("think", think_node)
    graph.add_node("chat", chat_node)

    graph.add_edge(START, "think")
    graph.add_edge("think", "chat")
    graph.add_edge("chat", END)

    return graph.compile()


def chat_fn(message, history, user_uuid):
    print(f"Conversation ID: {str(user_uuid)}\nHistory: {history}\nQuery: {message}\n---")

    chat_queue = Queue()
    flow_queue = Queue()

    shared = {
        "conversation_id": str(user_uuid),
        "query": message,
        "history": history,
        "queue": chat_queue,
        "flow_queue": flow_queue,
    }

    graph = create_graph()
    chatflow_thread_pool.submit(graph.invoke, shared)

    start_time = time.time()
    thought_response = ChatMessage(content="", metadata={"title": "Flow Log", "id": 0, "status": "pending"})
    yield thought_response

    accumulated_thoughts = ""
    while True:
        thought = flow_queue.get()
        if thought is None:
            break
        accumulated_thoughts += f"- {thought}\n\n"
        thought_response.content = accumulated_thoughts.strip()
        yield thought_response
        flow_queue.task_done()

    thought_response.metadata["status"] = "done"
    thought_response.metadata["duration"] = time.time() - start_time
    yield thought_response

    while True:
        msg = chat_queue.get()
        if msg is None:
            break
        yield [thought_response, ChatMessage(content=msg)]
        chat_queue.task_done()


with gr.Blocks(fill_height=True, theme="ocean") as demo:
    uuid_state = gr.State(uuid.uuid4())

    chatbot = gr.Chatbot(type="messages", scale=1)

    gr.ChatInterface(
        fn=chat_fn,
        type="messages",
        additional_inputs=[uuid_state],
        chatbot=chatbot,
        title="LangGraph Gradio Demo",
    )

if __name__ == "__main__":
    demo.launch()
