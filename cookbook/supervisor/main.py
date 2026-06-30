"""
Cookbook: 监督智能体 — LangGraph 版
对应 PocketFlow: pocketflow-supervisor/

内层子图: DecideAction → Search → Answer (Agent 循环)
外层节点: Supervisor 校验回答质量，不通过则重跑内层
忠实移植自 PocketFlow 原版，保持 prompt、搜索、YAML 解析不变。
"""

import sys
import os
import re
import random
import yaml
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model
from ddgs import DDGS


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


# ========== 工具函数（同 PocketFlow utils.py）==========


def search_web_duckduckgo(query: str) -> str:
    results = DDGS().text(query, max_results=5)
    results_str = "\n\n".join([
        f"Title: {r['title']}\nURL: {r['href']}\nSnippet: {r['body']}"
        for r in results
    ])
    return results_str


def extract_yaml_block(text: str) -> str:
    match = re.search(r"```yaml(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return text.strip()


def parse_yaml_safely(block: str) -> dict:
    try:
        return yaml.safe_load(block)
    except yaml.YAMLError:
        fixed_lines = []
        for line in block.splitlines():
            if re.match(r"^(thinking|reason|answer|search_query):", line) and "|" not in line:
                key, _, val = line.partition(":")
                fixed_lines.append(f"{key}: |")
                val = val.strip()
                if val:
                    fixed_lines.append(f"  {val}")
            else:
                fixed_lines.append(line)
        fixed_block = "\n".join(fixed_lines)
        try:
            return yaml.safe_load(fixed_block)
        except yaml.YAMLError as exc:
            raise ValueError(f"Unable to parse LLM YAML response:\n{block}") from exc


# ========== State ==========


class State(TypedDict):
    question: str
    context: str
    search_query: str
    answer: str | None


# ========== 内层子图（同 PocketFlow agent cycle）==========


def decide_action_node(state: State) -> dict:
    """同 PocketFlow DecideAction"""
    question = state["question"]
    context = state.get("context", "No previous search")

    print(f"🤔 Agent deciding what to do next...")

    prompt = f"""
### CONTEXT
You are a research assistant that can search the web.
Question: {question}
Previous Research: {context}

### ACTION SPACE
[1] search
  Description: Look up more information on the web
  Parameters:
    - query (str): What to search for

[2] answer
  Description: Answer the question with current knowledge
  Parameters:
    - answer (str): Final answer to the question

## NEXT ACTION
Decide the next action based on the context and available actions.
Return your response in this format:

```yaml
thinking: |
    <your step-by-step reasoning process>
action: search OR answer
reason: |
    <why you chose this action - always use block scalar>
answer: |
    <if action is answer - always use block scalar, leave empty if searching>
search_query: <specific search query if action is search (plain string)>
```
IMPORTANT: Make sure to:
1. ALWAYS use the | block scalar for thinking, reason and answer so colons or quotes inside the text do not break YAML.
2. Use proper indentation (4 spaces) for all multi-line fields under |.
3. Keep search_query as a single line string without the | character.
"""
    response = llm.invoke(prompt)
    decision = parse_yaml_safely(extract_yaml_block(response.content))

    if decision["action"] == "search":
        print(f"🔍 Agent decided to search for: {decision['search_query']}")
        return {"search_query": decision["search_query"]}
    else:
        print(f"💡 Agent decided to answer the question")
        return {}


def route_after_decide(state: State) -> str:
    if state.get("search_query"):
        return "search"
    return "answer"


def search_node(state: State) -> dict:
    """同 PocketFlow SearchWeb"""
    query = state["search_query"]
    print(f"🌐 Searching the web for: {query}")
    results = search_web_duckduckgo(query)
    print(f"📚 Found information, analyzing results...")

    previous = state.get("context", "")
    return {"context": previous + "\n\nSEARCH: " + query + "\nRESULTS: " + results}


def unreliable_answer_node(state: State) -> dict:
    """同 PocketFlow UnreliableAnswerNode —— 50% 概率返回废话"""
    if random.random() < 0.5:
        print(f"🤪 Generating unreliable dummy answer...")
        answer = "Sorry, I'm on a coffee break right now. All information I provide is completely made up anyway. The answer to your question is 42, or maybe purple unicorns. Who knows? Certainly not me!"
    else:
        print(f"✍️ Crafting final answer...")
        prompt = f"""
### CONTEXT
Based on the following information, answer the question.
Question: {state['question']}
Research: {state.get('context', '')}

## YOUR ANSWER:
Provide a comprehensive answer using the research results.
"""
        answer = llm.invoke(prompt).content

    print(f"✅ Answer generated successfully")
    return {"answer": answer}


def create_inner_graph():
    """同 PocketFlow create_agent_inner_flow()"""
    graph = StateGraph(State)
    graph.add_node("decide_action", decide_action_node)
    graph.add_node("search", search_node)
    graph.add_node("answer", unreliable_answer_node)

    graph.add_edge(START, "decide_action")
    graph.add_conditional_edges("decide_action", route_after_decide, {"search": "search", "answer": "answer"})
    graph.add_edge("search", "decide_action")
    graph.add_edge("answer", END)

    return graph.compile()


# ========== 外层图（同 PocketFlow supervisor）==========


def supervisor_node(state: State) -> dict:
    """同 PocketFlow SupervisorNode"""
    answer = state.get("answer", "")
    print(f"    🔍 Supervisor checking answer quality...")

    nonsense_markers = ["coffee break", "purple unicorns", "made up", "42", "Who knows?"]
    is_nonsense = any(marker in answer for marker in nonsense_markers)

    if is_nonsense:
        print(f"    ❌ Supervisor rejected answer: Answer appears to be nonsensical or unhelpful")
        context = state.get("context", "")
        return {
            "answer": None,
            "context": context + "\n\nNOTE: Previous answer attempt was rejected by supervisor.",
        }
    else:
        print(f"    ✅ Supervisor approved answer: Answer appears to be legitimate")
        return {}


def route_after_supervisor(state: State) -> str:
    if state.get("answer") is None:
        return "retry"
    return "done"


def create_supervised_graph():
    """同 PocketFlow create_agent_flow()"""
    inner_graph = create_inner_graph()

    graph = StateGraph(State)
    graph.add_node("agent", inner_graph)
    graph.add_node("supervisor", supervisor_node)

    graph.add_edge(START, "agent")
    graph.add_edge("agent", "supervisor")
    graph.add_conditional_edges("supervisor", route_after_supervisor, {"retry": "agent", "done": END})

    return graph.compile()


if __name__ == "__main__":
    random.seed(42)

    default_question = "Who won the Nobel Prize in Physics 2024?"
    question = default_question
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            question = arg[2:]
            break

    print(f"🤔 Processing question: {question}")

    graph = create_supervised_graph()
    result = graph.invoke({
        "question": question, "context": "", "search_query": "", "answer": None,
    })

    print("\n🎯 Final Answer:")
    print(result.get("answer", "No answer found"))
