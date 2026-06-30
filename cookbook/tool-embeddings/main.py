"""
Cookbook: 嵌入工具 — LangGraph 版
对应 PocketFlow: pocketflow-tool-embeddings/

使用 OpenAI Embeddings API 将文本转为向量
"""

import os
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


class State(TypedDict):
    text: str
    embedding: List[float]


def get_embedding(text: str, dim: int = 1536) -> list[float]:
    """使用 langchain_openai 或简单的 hash-based embedding"""
    try:
        from langchain_openai import OpenAIEmbeddings
        emb = OpenAIEmbeddings(
            api_key=os.environ.get("OPENAI_API_KEY", "your-api-key"),
            model="text-embedding-ada-002",
        )
        return emb.embed_query(text)
    except ImportError:
        # Fallback: 简单字符级 embedding
        import math
        vec = [0.0] * dim
        for i, ch in enumerate(text):
            vec[hash(ch) % dim] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


def embedding_node(state: State) -> dict:
    """同 PocketFlow EmbeddingNode"""
    text = state.get("text", "")
    embedding = get_embedding(text)
    return {"embedding": embedding}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("embedding", embedding_node)
    graph.add_edge(START, "embedding")
    graph.add_edge("embedding", END)
    return graph.compile()


if __name__ == "__main__":
    text = "What's the meaning of life?"

    graph = create_graph()
    result = graph.invoke({"text": text, "embedding": []})

    print("Text:", text)
    print("Embedding dimension:", len(result["embedding"]))
    print("First 5 values:", result["embedding"][:5])
