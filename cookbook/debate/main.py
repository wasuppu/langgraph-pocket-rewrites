"""
Cookbook: 结构化辩论 — LangGraph 版
对应 PocketFlow: pocketflow-debate/

三方视角：AdvocateFor → AdvocateAgainst → Judge
使用 YAML prompt 约束获取结构化论点
"""

import sys
import os
import yaml
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    claim: str
    case_for: str
    case_for_points: List[str]
    case_against: str
    case_against_points: List[str]
    winner: str
    score_for: float
    score_against: float
    verdict: str


def advocate_for_node(state: State) -> dict:
    prompt = f"""You are an expert advocate arguing FOR this claim. Be specific, use evidence and logical reasoning.

Claim: "{state['claim']}"

Present your strongest case in 3-4 sentences.

Return your response in YAML format:
```yaml
argument: |
    Your argument here
key_points:
    - First key point
    - Second key point
    - Third key point
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    parsed = yaml.safe_load(yaml_str)

    argument = parsed["argument"].strip()
    key_points = parsed["key_points"]

    print(f"\n🟢 --- Advocate FOR ---")
    print(argument)
    print(f"💡 Key points:")
    for point in key_points:
        print(f"   - {point}")
    print()

    return {"case_for": argument, "case_for_points": key_points}


def advocate_against_node(state: State) -> dict:
    prompt = f"""You are an expert advocate arguing AGAINST this claim. Rebut the opposing argument and present strong counterarguments.

Claim: "{state['claim']}"

Your opponent argued:
{state['case_for']}

Rebut their points and present your strongest counterarguments in 3-4 sentences.

Return your response in YAML format:
```yaml
argument: |
    Your counterargument here
key_points:
    - First key rebuttal point
    - Second key rebuttal point
    - Third key rebuttal point
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    parsed = yaml.safe_load(yaml_str)

    argument = parsed["argument"].strip()
    key_points = parsed["key_points"]

    print(f"🔴 --- Advocate AGAINST ---")
    print(argument)
    print(f"💡 Key points:")
    for point in key_points:
        print(f"   - {point}")
    print()

    return {"case_against": argument, "case_against_points": key_points}


def judge_debate_node(state: State) -> dict:
    prompt = f"""You are an impartial judge evaluating a debate.

Claim: "{state['claim']}"

Argument FOR:
{state['case_for']}

Argument AGAINST:
{state['case_against']}

Which argument is stronger? Evaluate the quality of reasoning, evidence, and persuasiveness.

Return your verdict in YAML format:
```yaml
winner: "FOR"  # or "AGAINST"
score_for: 7  # 1-10
score_against: 6  # 1-10
verdict: |
    Your one-sentence explanation of the decision
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    parsed = yaml.safe_load(yaml_str)

    winner = parsed.get("winner", "Unknown")
    score_for = parsed.get("score_for", "N/A")
    score_against = parsed.get("score_against", "N/A")
    verdict = parsed.get("verdict", "").strip()

    print(f"⚖️  --- VERDICT ---")
    print(f"🏆 Winner: {winner}")
    print(f"📊 Scores - FOR: {score_for}/10 | AGAINST: {score_against}/10")
    print(f"💬 {verdict}")

    return {"winner": winner, "score_for": score_for, "score_against": score_against, "verdict": verdict}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("advocate_for", advocate_for_node)
    graph.add_node("advocate_against", advocate_against_node)
    graph.add_node("judge_debate", judge_debate_node)

    graph.add_edge(START, "advocate_for")
    graph.add_edge("advocate_for", "advocate_against")
    graph.add_edge("advocate_against", "judge_debate")
    graph.add_edge("judge_debate", END)

    return graph.compile()


if __name__ == "__main__":
    default_claim = "Remote work is more productive than office work"
    claim = default_claim
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            claim = arg[2:]
            break

    print(f'🤔 Debating claim: "{claim}"')

    graph = create_graph()
    result = graph.invoke({"claim": claim})

    print(f"\n=== Debate Summary ===")
    print(f"📋 Claim: \"{result['claim']}\"")
    print(f"🏆 Winner: {result.get('winner', 'N/A')}")
    print(f"📊 Scores - FOR: {result.get('score_for', 'N/A')}/10 | AGAINST: {result.get('score_against', 'N/A')}/10")
    print(f"⚖️  Verdict: {result.get('verdict', 'N/A')}")
    print("======================")
