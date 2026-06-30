"""
Cookbook: 思维链推理 — LangGraph 版
对应 PocketFlow: pocketflow-thinking/

StepReason → Verify → (循环或输出)
YAML 结构化思维步骤，验证通过后提取答案
"""

import os
import yaml
from typing import TypedDict, List, Annotated
import operator
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    question: str
    steps: Annotated[List[str], operator.add]
    latest_step: str
    answer: str


def step_reason_node(state: State) -> dict:
    steps = state.get("steps", [])
    prompt = f"""You are solving a problem step by step.

Question: {state['question']}

Previous reasoning steps:
{chr(10).join(f"- {s}" for s in steps) if steps else "None yet"}

Take the next reasoning step. Be logical and specific.
Return in YAML format:
```yaml
step: |
    Your next reasoning step. Start with "STEP: " for intermediate steps, or "ANSWER: " for the final answer.
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    result = yaml.safe_load(yaml_str)["step"].strip()
    print(f"[推理] {result}")
    return {"steps": [result], "latest_step": result}


def verify_node(state: State) -> dict:
    prompt = f"""Verify this reasoning step:

Question: {state['question']}
All steps so far:
{chr(10).join(f"- {s}" for s in state['steps'])}

Latest step: {state['latest_step']}

Is this reasoning correct? Return YAML:
```yaml
valid: true/false
feedback: |
    Brief feedback on the reasoning quality
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    verification = yaml.safe_load(yaml_str)
    print(f"[验证] {verification['feedback']}")
    return {}


def route_after_verify(state: State) -> str:
    if "ANSWER" in state["latest_step"]:
        return "ok"
    return "continue"


def conclude_node(state: State) -> dict:
    answer = state["steps"][-1]
    if "ANSWER:" in answer:
        answer = answer.split("ANSWER:")[1].strip()
    print(f"\n[结论] {answer}")
    return {"answer": answer}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("step_reason", step_reason_node)
    graph.add_node("verify", verify_node)
    graph.add_node("conclude", conclude_node)

    graph.add_edge(START, "step_reason")
    graph.add_edge("step_reason", "verify")
    graph.add_conditional_edges("verify", route_after_verify, {
        "continue": "step_reason",
        "ok": "conclude",
    })
    graph.add_edge("conclude", END)

    return graph.compile()


if __name__ == "__main__":
    print("=== 思维链推理示例 ===\n")
    graph = create_graph()
    result = graph.invoke({
        "question": "If a train travels at 60 mph for 2.5 hours, how far does it go?",
        "steps": [],
        "latest_step": "",
        "answer": "",
    })
    print(f"\n推理步数：{len(result['steps'])}")
