"""
Cookbook: 搜索智能体 — LangGraph 版
对应 PocketFlow: pocketflow-agent/

Agent 循环: DecideAction → Search → DecideAction → Answer
忠实移植自 PocketFlow 原版：保持 prompt、工具函数、YAML 解析逻辑不变。
仅将 Flow 编排层替换为 LangGraph StateGraph + conditional_edges。
"""

import sys
import os
import re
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
    answer: str


# ========== 节点（同 PocketFlow nodes.py）==========


def decide_action_node(state: State) -> dict:
    """同 PocketFlow DecideAction: prep + exec + post"""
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
        return {"search_query": decision.get("search_query", "")}
    else:
        print(f"💡 Agent decided to answer the question")
        return {"context": decision.get("answer", "")}


def route_after_decide(state: State) -> str:
    """同 PocketFlow: decide - "search" >> search / decide - "answer" >> answer"""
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


def answer_node(state: State) -> dict:
    """同 PocketFlow AnswerQuestion"""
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


# ========== 图编排（同 PocketFlow flow.py）==========


def create_graph():
    """
    同 PocketFlow create_agent_flow():
      decide - "search" >> search
      decide - "answer" >> answer
      search - "decide" >> decide
    """
    graph = StateGraph(State)
    graph.add_node("decide_action", decide_action_node)
    graph.add_node("search", search_node)
    graph.add_node("answer", answer_node)

    graph.add_edge(START, "decide_action")
    graph.add_conditional_edges("decide_action", route_after_decide, {
        "search": "search",
        "answer": "answer",
    })
    graph.add_edge("search", "decide_action")
    graph.add_edge("answer", END)

    return graph.compile()


if __name__ == "__main__":
    default_question = "Who won the Nobel Prize in Physics 2024?"
    question = default_question
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            question = arg[2:]
            break

    print(f"🤔 Processing question: {question}")

    graph = create_graph()
    result = graph.invoke({
        "question": question, "context": "", "search_query": "", "answer": "",
    })

    print("\n🎯 Final Answer:")
    print(result.get("answer", "No answer found"))
