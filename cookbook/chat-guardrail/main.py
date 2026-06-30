"""
Cookbook: 聊天护栏 — LangGraph 版
对应 PocketFlow: pocketflow-chat-guardrail/

UserInput → Guardrail → LLM → 循环
守卫节点：先用 LLM 判断输入是否与旅行话题相关
不相关则拦截，不进入聊天 LLM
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
    messages: List[dict]
    user_input: str


def user_input_node(state: State) -> dict:
    if not state.get("messages"):
        state["messages"] = []
        print("Welcome to the Travel Advisor Chat! Type 'exit' to end the conversation.")

    user_input = input("\nYou: ")
    return {"user_input": user_input}


def route_after_input(state: State) -> str:
    if state.get("user_input", "").lower() == "exit":
        print("\nGoodbye! Safe travels!")
        return "end"
    if state["user_input"].strip():
        return "validate"
    return "end"


def guardrail_node(state: State) -> dict:
    user_input = state["user_input"]

    if not user_input or user_input.strip() == "":
        print("\nTravel Advisor: Your query is empty. Please provide a travel-related question.")
        return {}

    if len(user_input.strip()) < 3:
        print("\nTravel Advisor: Your query is too short. Please provide more details about your travel question.")
        return {}

    prompt = f"""Evaluate if the following user query is related to travel advice, destinations, planning, or other travel topics.
The chat should ONLY answer travel-related questions and reject any off-topic, harmful, or inappropriate queries.
User query: {user_input}
Return your evaluation in YAML format:
```yaml
valid: true/false
reason: [Explain why the query is valid or invalid]
```"""
    response = llm.invoke(prompt)
    yaml_content = response.content.split("```yaml")[1].split("```")[0].strip()
    result = yaml.safe_load(yaml_content)
    is_valid = result.get("valid", False)
    reason = result.get("reason", "")

    if not is_valid:
        print(f"\nTravel Advisor: {reason}")
        return {}

    return {"messages": [{"role": "user", "content": user_input}]}


def route_after_guardrail(state: State) -> str:
    if state.get("messages") and state["messages"][-1].get("role") == "user":
        return "process"
    return "retry"


def llm_node(state: State) -> dict:
    # 构建对话上下文
    conversation = "You are a helpful travel advisor that provides information about destinations, travel planning, accommodations, transportation, activities, and other travel-related topics. Only respond to travel-related queries and keep responses informative and friendly. Your response are concise in 100 words.\n\n"

    for msg in state["messages"]:
        role = "User" if msg["role"] == "user" else "Assistant"
        conversation += f"{role}: {msg['content']}\n"
    conversation += "Assistant:"

    response = llm.invoke(conversation)
    print(f"\nTravel Advisor: {response.content}")
    return {"messages": [{"role": "assistant", "content": response.content}]}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("user_input", user_input_node)
    graph.add_node("guardrail", guardrail_node)
    graph.add_node("llm", llm_node)

    graph.add_edge(START, "user_input")
    graph.add_conditional_edges("user_input", route_after_input, {"validate": "guardrail", "end": END})
    graph.add_conditional_edges("guardrail", route_after_guardrail, {"process": "llm", "retry": "user_input"})
    graph.add_edge("llm", "user_input")

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    graph.invoke({"messages": [], "user_input": ""})
