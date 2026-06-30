"""
Cookbook: 生成-评判自校正 — LangGraph 版
对应 PocketFlow: pocketflow-judge/

Generator 生成产品描述 → Judge 评分 → 分数 < 7 退回重试（带反馈）
最多重试 3 次，使用 conditional_edges 实现自校正循环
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


class State(TypedDict):
    task: str
    feedback: str
    draft: str
    attempts: int
    final_description: str
    final_score: int


def generator_node(state: State) -> dict:
    prompt = f"""Write a product description for: {state['task']}

The description should be clear, persuasive, and compelling. Keep it to 2-3 sentences."""
    if state.get("feedback"):
        prompt += f"\n\nPrevious attempt was rejected. Here is the feedback:\n{state['feedback']}\n\nPlease improve based on this feedback."

    prompt += """

Return your response in YAML format:
```yaml
description: |
    Your product description here
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    parsed = yaml.safe_load(yaml_str)

    attempts = state.get("attempts", 0) + 1
    draft = parsed["description"].strip()

    print(f"\n✍️  --- Draft (Attempt {attempts}) ---")
    print(draft)
    print()

    return {"draft": draft, "attempts": attempts}


def judge_node(state: State) -> dict:
    prompt = f"""Rate this product description on a scale of 1-10 for clarity and persuasiveness.

Description:
{state['draft']}

Return your evaluation in YAML format:
```yaml
score: 7
reasoning: |
    Brief explanation of the score
verdict: "PASS"  # Use "PASS" if score >= 7, otherwise "FAIL"
feedback: |
    Specific suggestions for improvement (only if FAIL)
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    parsed = yaml.safe_load(yaml_str)

    score = parsed.get("score", 0)
    verdict = parsed.get("verdict", "FAIL")
    reasoning = parsed.get("reasoning", "").strip()
    feedback = parsed.get("feedback", "").strip()

    print(f"🔍 Judge Score: {score}/10")
    print(f"💡 Reasoning: {reasoning}")

    if verdict.upper() == "PASS" or score >= 7:
        print("✅ PASS - Description accepted!")
        return {"final_description": state["draft"], "final_score": score, "feedback": ""}

    if state["attempts"] >= 3:
        print("🤔 Max attempts reached. Accepting current draft.")
        return {"final_description": state["draft"], "final_score": score, "feedback": ""}

    print(f"❌ FAIL - Sending back for revision (attempt {state['attempts']}/3)")
    print(f"📝 Feedback: {feedback}")
    return {"feedback": feedback}


def route_after_judge(state: State) -> str:
    if state.get("final_description"):
        return "pass"
    return "fail"


def create_graph():
    graph = StateGraph(State)
    graph.add_node("generator", generator_node)
    graph.add_node("judge", judge_node)

    graph.add_edge(START, "generator")
    graph.add_edge("generator", "judge")
    graph.add_conditional_edges("judge", route_after_judge, {"fail": "generator", "pass": END})

    return graph.compile()


if __name__ == "__main__":
    default_task = "A noise-cancelling wireless headphone with 30-hour battery life"
    task = default_task
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            task = arg[2:]
            break

    print(f"🤔 Generating product description for: {task}")

    graph = create_graph()
    result = graph.invoke({
        "task": task, "feedback": "", "draft": "",
        "attempts": 0, "final_description": "", "final_score": 0,
    })

    print("\n=== Final Result ===")
    print(f"📝 Description: {result.get('final_description', 'N/A')}")
    print(f"⭐ Score: {result.get('final_score', 'N/A')}/10")
    print("====================")
