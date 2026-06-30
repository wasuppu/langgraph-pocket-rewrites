"""
Cookbook: 多数投票 — LangGraph 版
对应 PocketFlow: pocketflow-majority-vote/

Send API 多次调用 LLM 回答同一问题，取出现次数最多的答案
Self-Consistency 思想的实现
"""

import argparse
import os
import collections
import yaml
import operator
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    question: str
    num_tries: int
    answers: Annotated[List[str], operator.add]


class SingleTry(TypedDict):
    question: str


def prepare_votes(state: State) -> dict:
    return {}


def route_to_votes(state: State):
    return [
        Send("single_vote", {"question": state["question"]})
        for _ in range(state["num_tries"])
    ]


def single_vote(state: SingleTry) -> dict:
    prompt = f"""
You are a helpful assistant. Please answer the user's question below.
Question: {state['question']}

Return strictly using the following YAML structure:
```yaml
thinking: |
    (Your thinking process here)
answer: 0.123 # Final answer as a decimal with 3 decimal places
```"""
    raw_response = llm.invoke(prompt)
    yaml_part = raw_response.content.split("```yaml")[1].split("```")[0].strip()
    parsed = yaml.safe_load(yaml_part)

    if not isinstance(parsed, dict) or "answer" not in parsed:
        return {"answers": []}

    return {"answers": [str(parsed["answer"])]}


def aggregate_votes(state: State) -> dict:
    answers = [a for a in state["answers"] if a]
    counter = collections.Counter(answers)
    best_answer, freq = counter.most_common(1)[0]

    print("========================")
    print("All structured answers:", answers)
    print("Majority vote =>", best_answer)
    print("Frequency =>", freq)
    print("========================")
    return {}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("prepare_votes", prepare_votes)
    graph.add_node("single_vote", single_vote)
    graph.add_node("aggregate_votes", aggregate_votes)

    graph.add_edge(START, "prepare_votes")
    graph.add_conditional_edges("prepare_votes", route_to_votes, ["single_vote"])
    graph.add_edge("single_vote", "aggregate_votes")
    graph.add_edge("aggregate_votes", END)

    return graph.compile()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Majority vote reasoning")
    parser.add_argument("--problem", type=str, help="Your reasoning problem")
    parser.add_argument("--tries", type=int, default=5)
    args = parser.parse_args()

    default_problem = """You work at a shoe factory. In front of you, there are three pairs of shoes (six individual shoes) with the following sizes: two size 4s, two size 5s, and two size 6s. The factory defines an "acceptable pair" as two shoes that differ in size by a maximum of one size (e.g., a size 5 and a size 6 would be an acceptable pair). If you close your eyes and randomly pick three pairs of shoes without replacement, what is the probability that you end up drawing three acceptable pairs?"""

    shared = {
        "question": args.problem if args.problem else default_problem,
        "num_tries": args.tries,
        "answers": [],
    }

    graph = create_graph()
    result = graph.invoke(shared)

    answers = [a for a in result["answers"] if a]
    counter = collections.Counter(answers)
    if counter:
        best = counter.most_common(1)[0][0]
        print("\n=== Final Answer ===")
        print(best)
        print("====================")
