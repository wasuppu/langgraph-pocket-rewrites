"""
Cookbook: 带记忆的聊天 — LangGraph 版
对应 PocketFlow: pocketflow-chat-memory/

GetUserQuestion → Retrieve → Answer → (Embed → loop)
保留最近 3 轮对话，旧对话用 embedding 存档，检索最相关的历史
"""

import math
import os
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


# ========== 简易 Embedding + 向量索引 ==========


def get_embedding(text: str, dim: int = 64) -> list[float]:
    vec = [0.0] * dim
    for i, ch in enumerate(text):
        vec[hash(ch) % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine_sim(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


# ========== State ==========


class State(TypedDict):
    messages: List[dict]
    vector_items: List[dict]  # [{"conversation": [...], "embedding": [...]}]
    retrieved_conversation: list | None


# ========== 节点 ==========


def get_user_question_node(state: State) -> dict:
    """同 PocketFlow GetUserQuestionNode"""
    if not state.get("messages"):
        state["messages"] = []
        print("Welcome to the interactive chat! Type 'exit' to end the conversation.")

    user_input = input("\nYou: ")

    if user_input.lower() == "exit":
        print("\nGoodbye!")
        return {}

    return {"messages": [{"role": "user", "content": user_input}]}


def route_after_input(state: State) -> str:
    last = state["messages"][-1] if state["messages"] else None
    if last and last.get("role") == "user" and last["content"] != "exit":
        return "retrieve"
    return "end"


def retrieve_node(state: State) -> dict:
    """同 PocketFlow RetrieveNode —— 查找最相关的历史对话"""
    if not state.get("vector_items") or not state.get("messages"):
        return {}

    latest_user = next(
        (m for m in reversed(state["messages"]) if m["role"] == "user"),
        {"content": ""},
    )
    query = latest_user["content"]
    print(f"🔍 Finding relevant conversation for: {query[:30]}...")

    query_emb = get_embedding(query)
    items = state["vector_items"]
    best_idx, best_score = -1, -1
    for i, item in enumerate(items):
        score = cosine_sim(query_emb, item["embedding"])
        if score > best_score:
            best_score = score
            best_idx = i

    if best_idx >= 0:
        conv = items[best_idx]["conversation"]
        print(f"📄 Retrieved conversation (distance: {1 - best_score:.4f})")
        return {"retrieved_conversation": conv}

    return {}


def answer_node(state: State) -> dict:
    """同 PocketFlow AnswerNode"""
    messages = list(state["messages"])
    recent = messages[-6:] if len(messages) > 6 else messages

    conversation_text = ""
    if state.get("retrieved_conversation"):
        conversation_text += "Relevant past conversation:\n"
        for m in state["retrieved_conversation"]:
            conversation_text += f"{m['role'].upper()}: {m['content']}\n"
        conversation_text += "\nCurrent conversation:\n"

    for m in recent:
        conversation_text += f"{m['role'].upper()}: {m['content']}\n"
    conversation_text += "ASSISTANT:"

    response = llm.invoke(conversation_text)
    print(f"\nAssistant: {response.content}")
    return {"messages": [{"role": "assistant", "content": response.content}]}


def route_after_answer(state: State) -> str:
    if len(state["messages"]) > 6:
        return "embed"
    return "question"


def embed_node(state: State) -> dict:
    """同 PocketFlow EmbedNode —— 归档最旧的一对对话"""
    messages = list(state["messages"])
    if len(messages) <= 6:
        return {}

    oldest_pair = messages[:2]
    state["messages"] = messages[2:]

    user_msg = next((m for m in oldest_pair if m["role"] == "user"), {"content": ""})
    assistant_msg = next((m for m in oldest_pair if m["role"] == "assistant"), {"content": ""})
    combined = f"User: {user_msg['content']} Assistant: {assistant_msg['content']}"

    embedding = get_embedding(combined)
    items = list(state.get("vector_items", []))
    items.append({"conversation": oldest_pair, "embedding": embedding})

    print(f"✅ Added conversation to index at position {len(items) - 1}")
    print(f"✅ Index now contains {len(items)} conversations")

    return {"vector_items": items, "messages": messages}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("get_user_question", get_user_question_node)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("answer", answer_node)
    graph.add_node("embed", embed_node)

    graph.add_edge(START, "get_user_question")
    graph.add_conditional_edges("get_user_question", route_after_input, {
        "retrieve": "retrieve",
        "end": END,
    })
    graph.add_edge("retrieve", "answer")
    graph.add_conditional_edges("answer", route_after_answer, {
        "embed": "embed",
        "question": "get_user_question",
    })
    graph.add_edge("embed", "get_user_question")

    return graph.compile()


if __name__ == "__main__":
    print("=" * 50)
    print("LangGraph Chat with Memory")
    print("=" * 50)
    print("This chat keeps your 3 most recent conversations")
    print("and brings back relevant past conversations when helpful")
    print("Type 'exit' to end the conversation")
    print("=" * 50)

    graph = create_graph()
    graph.invoke({
        "messages": [], "vector_items": [], "retrieved_conversation": None,
    })
