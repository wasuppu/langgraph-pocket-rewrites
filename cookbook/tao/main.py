"""
Cookbook: TAO 认知循环 — LangGraph 版
对应 PocketFlow: pocketflow-tao/

Thought → Action → Observation → (Think → ... → End)
经典的 ReAct-style 循环：思考决定行动，执行后观察，继续思考直到得出最终答案
"""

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
    query: str
    thoughts: List[dict]
    observations: List[str]
    current_thought_number: int
    current_action: str
    current_action_input: str
    current_action_result: str
    final_answer: str


def think_node(state: State) -> dict:
    """同 PocketFlow ThinkNode"""
    query = state.get("query", "")
    observations = state.get("observations", [])
    thought_num = state.get("current_thought_number", 0) + 1

    observations_text = "\n".join([f"Observation {i+1}: {obs}" for i, obs in enumerate(observations)])
    if not observations_text:
        observations_text = "No observations yet."

    prompt = f"""
You are an AI assistant solving a problem. Based on the user's query and previous observations, think about what action to take next.

User query: {query}

Previous observations:
{observations_text}

Please think about the next action and return your thinking process and decision in YAML format:
```yaml
thinking: |
    <detailed thinking process>
action: <action name, such as 'search' or 'answer'>
action_input: <input parameters for the action>
is_final: <set to true if this is the final answer, otherwise false>
```
"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    thought_data = yaml.safe_load(yaml_str)
    thought_data["thought_number"] = thought_num

    if thought_data.get("is_final", False):
        print(f"🎯 Final Answer: {thought_data['action_input']}")
        return {
            "current_thought_number": thought_num,
            "final_answer": thought_data["action_input"],
            "thoughts": [thought_data],
        }

    print(f"🤔 Thought {thought_num}: Decided to execute {thought_data['action']}")
    return {
        "current_thought_number": thought_num,
        "current_action": thought_data["action"],
        "current_action_input": thought_data["action_input"],
        "thoughts": [thought_data],
    }


def route_after_think(state: State) -> str:
    if state.get("final_answer"):
        return "end"
    return "action"


def action_node(state: State) -> dict:
    """同 PocketFlow ActionNode"""
    action = state["current_action"]
    action_input = state["current_action_input"]

    print(f"🚀 Executing action: {action}, input: {action_input}")

    if action == "search":
        result = f"Search results: Information about '{action_input}'..."
    elif action == "calculate":
        try:
            result = f"Calculation result: {eval(action_input)}"
        except Exception:
            result = f"Unable to calculate expression: {action_input}"
    else:
        result = action_input

    print(f"✅ Action completed, result obtained")
    return {"current_action_result": result}


def observe_node(state: State) -> dict:
    """同 PocketFlow ObserveNode"""
    action = state["current_action"]
    action_input = state["current_action_input"]
    action_result = state["current_action_result"]

    prompt = f"""
You are an observer, needing to analyze action results and provide objective observations.

Action: {action}
Action input: {action_input}
Action result: {action_result}

Please provide a concise observation of this result. Don't make decisions, just describe what you see.
"""
    observation = llm.invoke(prompt).content
    print(f"👁️ Observation: {observation[:50]}...")
    return {"observations": [observation]}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("think", think_node)
    graph.add_node("action", action_node)
    graph.add_node("observe", observe_node)

    graph.add_edge(START, "think")
    graph.add_conditional_edges("think", route_after_think, {
        "action": "action",
        "end": END,
    })
    graph.add_edge("action", "observe")
    graph.add_edge("observe", "think")

    return graph.compile()


if __name__ == "__main__":
    query = "I need to understand the latest developments in artificial intelligence"

    graph = create_graph()
    result = graph.invoke({
        "query": query,
        "thoughts": [],
        "observations": [],
        "current_thought_number": 0,
        "current_action": "",
        "current_action_input": "",
        "current_action_result": "",
        "final_answer": "",
    })

    if "final_answer" in result:
        print("\nFinal Answer:")
        print(result["final_answer"])
    else:
        print("\nFlow did not produce a final answer")
