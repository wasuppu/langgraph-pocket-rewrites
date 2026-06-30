"""
案例 03：RAG 检索增强生成 — LangGraph 版
对应 PocketFlow：03_rag.py

模式：链式 + 批量处理
演示：
- 离线阶段：Chunk → Embed(批量) → Index
- 在线阶段：Retrieve → Generate
- Send API 批量计算 embedding
"""

import math
import operator
from typing import TypedDict, List, Tuple, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send


# ========== 模拟工具函数 ==========

def split_text(text: str, chunk_size: int = 50) -> list[str]:
    return [text[i : i + chunk_size] for i in range(0, len(text), chunk_size)]


def mock_compute_embedding(text: str) -> list[float]:
    vec = [0.0] * 8
    for i, ch in enumerate(text):
        vec[i % 8] += ord(ch) * 0.001
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na * nb > 0 else 0.0


def mock_call_llm(prompt: str) -> str:
    if "回答" in prompt or "Answer" in prompt:
        return "基于检索到的上下文，LangGraph 是一个基于 LangChain 的有状态多角色 LLM 应用框架，核心是 StateGraph 和函数式节点。"
    return "这是一个模拟的 LLM 回复。"


# ========== State ==========

class RAGState(TypedDict):
    documents: List[str]
    chunks: Annotated[List[str], operator.add]
    embeddings: Annotated[List[List[float]], operator.add]
    index: List[Tuple[str, List[float]]]
    question: str
    context: str
    answer: str


class SingleChunkState(TypedDict):
    chunk: str


# ========== 离线阶段：构建索引 ==========

def chunk_node(state: RAGState) -> dict:
    chunks = []
    for doc in state["documents"]:
        chunks.extend(split_text(doc, chunk_size=50))
    print(f"[Chunk] 切分为 {len(chunks)} 个片段")
    return {"chunks": chunks}


# --- 批量 embedding 使用 Send API ---

def embed_single(state: SingleChunkState) -> dict:
    embedding = mock_compute_embedding(state["chunk"])
    return {"embeddings": [embedding]}


def route_to_embed(state: RAGState):
    return [Send("embed_single", {"chunk": c}) for c in state["chunks"]]


def index_node(state: RAGState) -> dict:
    index = list(zip(state["chunks"], state["embeddings"]))
    print(f"[Embed] 批量计算完成，共 {len(state['embeddings'])} 个向量")
    print(f"[Index] 索引构建完成，共 {len(index)} 条记录")
    return {"index": index}


# ========== 在线阶段：检索回答 ==========

def retrieve_node(state: RAGState) -> dict:
    q_embedding = mock_compute_embedding(state["question"])
    scored = [
        (chunk, cosine_similarity(q_embedding, emb))
        for chunk, emb in state["index"]
    ]
    scored.sort(key=lambda x: x[1], reverse=True)
    top_k = [chunk for chunk, score in scored[:3]]
    print(f"[Retrieve] 检索到 top-3 片段：")
    for i, chunk in enumerate(top_k):
        print(f"  {i + 1}. {chunk[:40]}...")
    return {"context": "\n".join(top_k)}


def generate_node(state: RAGState) -> dict:
    prompt = f"基于以下信息回答问题：\n{state['context']}\n\n问题：{state['question']}"
    answer = mock_call_llm(prompt)
    return {"answer": answer}


# ========== 构建图 ==========

def create_offline_graph():
    """离线阶段：Chunk → Embed(批量) → Index"""
    graph = StateGraph(RAGState)
    graph.add_node("chunk", chunk_node)
    graph.add_node("embed_single", embed_single)
    graph.add_node("index", index_node)

    graph.add_edge(START, "chunk")
    graph.add_conditional_edges("chunk", route_to_embed, ["embed_single"])
    graph.add_edge("embed_single", "index")
    graph.add_edge("index", END)

    return graph.compile()


def create_online_graph():
    """在线阶段：Retrieve → Generate"""
    graph = StateGraph(RAGState)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("generate", generate_node)

    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", END)

    return graph.compile()


if __name__ == "__main__":
    documents = [
        "LangGraph 是一个基于 LangChain 的有状态 LLM 应用框架。它支持图编排和状态持久化。",
        "LangGraph 的核心是 StateGraph：用 TypedDict 定义状态，用函数定义节点，用图控制流程。",
        "每个节点接收整个状态，返回一个增量 dict，LangGraph 自动合并到全局状态中。",
        "LangGraph 还提供 Send API 用于并行处理，支持图级别的持久化和人工干预机制。",
    ]

    # --- 离线阶段 ---
    print("=== 离线阶段：构建索引 ===\n")
    offline_graph = create_offline_graph()
    result = offline_graph.invoke({"documents": documents})

    # --- 在线阶段 ---
    print("\n=== 在线阶段：检索回答 ===\n")
    result["question"] = "LangGraph 的核心概念是什么？"
    online_graph = create_online_graph()
    result = online_graph.invoke(result)

    print(f"\n[Generate] 最终回答：{result['answer']}")
