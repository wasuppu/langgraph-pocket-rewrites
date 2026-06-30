"""
Cookbook: 智能体 RAG — LangGraph 版
对应 PocketFlow: pocketflow-agentic-rag/

Agent 自主决定读取哪些文档：DecideAction ⇄ ReadDoc → Answer
使用内置 PocketFlow 文档库作为检索源
"""

import sys
import os
import yaml
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)

# 同 PocketFlow utils.DOCS
DOCS = {
    "overview": "PocketFlow is a 100-line LLM framework. Core abstraction: Graph with Nodes and Flows. Zero dependencies.",
    "nodes": "Nodes have prep/exec/post. prep reads shared store, exec does work (LLM calls), post writes back. Only exec retries on failure. BatchNode handles lists.",
    "flows": "Flows connect nodes: >> chains, action strings branch, self-loops loop. Flow is also a Node, so flows nest inside flows.",
    "rag": "RAG = Retrieval Augmented Generation. Offline: chunk, embed, store. Online: embed query, retrieve top-K, generate answer with context.",
    "agents": "An agent is an LLM + tools + loop. DecideNode picks an action, tool nodes execute, loop back. ReAct pattern: Reason, Act, Observe, Repeat.",
}


class State(TypedDict):
    question: str
    context: str
    doc_to_read: str
    answer: str


def decide_action_node(state: State) -> dict:
    """同 PocketFlow DecideAction"""
    question = state["question"]
    context = state.get("context", "")
    available = list(DOCS.keys())

    prompt = f"""You are an agentic RAG assistant. You have access to a set of documents about PocketFlow.
Your job is to decide whether you have enough context to answer the question, or if you need to read another document.

Question: {question}
Available documents: {available}
Context already gathered: {context if context else 'nothing yet'}

If you have enough information to answer the question, set action to 'answer'.
Otherwise, pick one document to read next. Output ONLY valid yaml:

```yaml
action: read
doc: document_name
```

OR

```yaml
action: answer
```"""
    resp = llm.invoke(prompt)
    yaml_str = resp.content.split("```yaml")[1].split("```")[0].strip()
    decision = yaml.safe_load(yaml_str)

    if decision["action"] == "read":
        print(f"  🔍 Agent decides to read '{decision.get('doc', '')}'")
        return {"doc_to_read": decision.get("doc", "")}
    else:
        print(f"  💡 Agent decides it has enough context to answer")
        return {}


def route_after_decide(state: State) -> str:
    if state.get("doc_to_read"):
        return "read"
    return "answer"


def read_doc_node(state: State) -> dict:
    """同 PocketFlow ReadDoc"""
    doc_name = state["doc_to_read"]
    print(f"  📄 Reading document: {doc_name}")
    content = DOCS.get(doc_name, "Document not found.")
    print(f"  ✅ Added '{doc_name}' to context")

    return {"context": state.get("context", "") + f"\n[{doc_name}]: {content}"}


def answer_node(state: State) -> dict:
    """同 PocketFlow Answer"""
    print(f"  ✍️ Generating answer...")
    prompt = f"Based on this context:\n{state['context']}\n\nAnswer the following question concisely and accurately: {state['question']}"
    answer = llm.invoke(prompt).content
    return {"answer": answer}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("decide_action", decide_action_node)
    graph.add_node("read_doc", read_doc_node)
    graph.add_node("answer", answer_node)

    graph.add_edge(START, "decide_action")
    graph.add_conditional_edges("decide_action", route_after_decide, {
        "read": "read_doc",
        "answer": "answer",
    })
    graph.add_edge("read_doc", "decide_action")
    graph.add_edge("answer", END)

    return graph.compile()


if __name__ == "__main__":
    default_question = "How do nodes work in PocketFlow?"
    question = default_question
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            question = arg[2:]
            break

    print(f"🤔 Question: {question}\n")

    graph = create_graph()
    result = graph.invoke({
        "question": question, "context": "", "doc_to_read": "", "answer": "",
    })

    print(f"\n🎯 Final Answer:")
    print(result.get("answer", "No answer generated."))
