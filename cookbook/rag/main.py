"""
Cookbook: RAG 检索增强生成 — LangGraph 版
对应 PocketFlow: pocketflow-rag/

离线: Chunk → Embed → Index
在线: EmbedQuery → Retrieve → GenerateAnswer
两个图共享同一个 state
"""

import sys
import os
import math
from typing import TypedDict, List, Annotated
import operator
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


# ========== 简易 Embedding（无需 faiss/numpy）==========

def simple_embed(text: str, dim: int = 64) -> list[float]:
    """字符级 hash embedding，零依赖"""
    vec = [0.0] * dim
    for i, ch in enumerate(text):
        vec[hash(ch) % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine_sim(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


# ========== State ==========


class RAGState(TypedDict):
    texts: List[str]
    chunks: Annotated[List[str], operator.add]
    embeddings: Annotated[List[List[float]], operator.add]
    query: str
    query_embedding: list[float] | None
    retrieved_document: dict | None
    generated_answer: str | None


class SingleText(TypedDict):
    text: str


# ========== 离线图：索引构建 ==========


def chunk_docs_node(state: RAGState) -> dict:
    """等价于 PocketFlow ChunkDocumentsNode"""
    chunks = []
    for text in state["texts"]:
        # 按 200 字符切分
        for i in range(0, len(text), 200):
            chunks.append(text[i : i + 200])
    print(f"✅ Created {len(chunks)} chunks from {len(state['texts'])} documents")
    return {"chunks": chunks}


def route_to_embed(state: RAGState):
    return [Send("embed_single", {"text": c}) for c in state["chunks"]]


def embed_single(state: SingleText) -> dict:
    return {"embeddings": [simple_embed(state["text"])]}


def create_index_node(state: RAGState) -> dict:
    """等价于 PocketFlow CreateIndexNode —— 将 chunks + embeddings 整理为可检索的列表"""
    print("🔍 Creating search index...")
    print(f"✅ Index created with {len(state['embeddings'])} vectors")
    return {}


def create_offline_graph():
    graph = StateGraph(RAGState)
    graph.add_node("chunk_docs", chunk_docs_node)
    graph.add_node("embed_single", embed_single)
    graph.add_node("create_index", create_index_node)

    graph.add_edge(START, "chunk_docs")
    graph.add_conditional_edges("chunk_docs", route_to_embed, ["embed_single"])
    graph.add_edge("embed_single", "create_index")
    graph.add_edge("create_index", END)

    return graph.compile()


# ========== 在线图：检索 + 回答 ==========


def embed_query_node(state: RAGState) -> dict:
    """等价于 PocketFlow EmbedQueryNode"""
    print(f"🔍 Embedding query: {state['query']}")
    return {"query_embedding": simple_embed(state["query"])}


def retrieve_doc_node(state: RAGState) -> dict:
    """等价于 PocketFlow RetrieveDocumentNode"""
    print("🔎 Searching for relevant documents...")

    q_emb = state["query_embedding"]
    best_idx = 0
    best_score = -1

    for i, (chunk, emb) in enumerate(zip(state["chunks"], state["embeddings"])):
        score = cosine_sim(q_emb, emb)
        if score > best_score:
            best_score = score
            best_idx = i

    retrieved = {"text": state["chunks"][best_idx], "index": best_idx, "distance": 1 - best_score}

    print(f"📄 Retrieved document (index: {retrieved['index']}, distance: {retrieved['distance']:.4f})")
    print(f'📄 Most relevant text: "{retrieved["text"]}"')
    return {"retrieved_document": retrieved}


def generate_answer_node(state: RAGState) -> dict:
    """等价于 PocketFlow GenerateAnswerNode"""
    prompt = f"""
Briefly answer the following question based on the context provided:
Question: {state['query']}
Context: {state['retrieved_document']['text']}
Answer:
"""
    answer = llm.invoke(prompt).content
    print("\n🤖 Generated Answer:")
    print(answer)
    return {"generated_answer": answer}


def create_online_graph():
    graph = StateGraph(RAGState)
    graph.add_node("embed_query", embed_query_node)
    graph.add_node("retrieve_doc", retrieve_doc_node)
    graph.add_node("generate_answer", generate_answer_node)

    graph.add_edge(START, "embed_query")
    graph.add_edge("embed_query", "retrieve_doc")
    graph.add_edge("retrieve_doc", "generate_answer")
    graph.add_edge("generate_answer", END)

    return graph.compile()


if __name__ == "__main__":
    texts = [
        """Pocket Flow is a 100-line minimalist LLM framework
        Lightweight: Just 100 lines. Zero bloat, zero dependencies, zero vendor lock-in.
        Expressive: Everything you love—(Multi-)Agents, Workflow, RAG, and more.
        Agentic Coding: Let AI Agents build Agents—10x productivity boost!
        To install, pip install pocketflow or just copy the source code (only 100 lines).""",

        """NeurAlign M7 is a revolutionary non-invasive neural alignment device.
        Targeted magnetic resonance technology increases neuroplasticity.
        Clinical trials showed 72% improvement in PTSD treatment outcomes.
        Developed by Cortex Medical in 2024.""",

        """The Velvet Revolution of Caldonia (1967-1968) ended Generalissimo Verak's 40-year rule.
        Led by poet Eliza Markovian through underground literary societies.
        First democratic elections held in March 1968 with 94% voter turnout.""",

        """Q-Mesh is QuantumLeap Technologies' instantaneous data synchronization protocol.
        Utilizes directed acyclic graph consensus for 500,000 transactions per second.
        Consumes 95% less energy than traditional blockchain systems.""",

        """Harlow Institute's Mycelium Strain HI-271 removes 99.7% of PFAS from contaminated soil.
        Breaks down "forever chemicals" into non-toxic compounds within 60 days.
        Deployment costs 80% less than traditional chemical extraction methods.""",
    ]

    default_query = "How to install PocketFlow?"
    query = default_query
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            query = arg[2:]
            break

    print("=" * 50)
    print("LangGraph RAG Document Retrieval")
    print("=" * 50)

    shared = {
        "texts": texts,
        "chunks": [],
        "embeddings": [],
        "query": query,
        "query_embedding": None,
        "retrieved_document": None,
        "generated_answer": None,
    }

    offline_graph = create_offline_graph()
    offline_graph.invoke(shared)

    online_graph = create_online_graph()
    online_graph.invoke(shared)
