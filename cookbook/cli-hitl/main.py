"""
Cookbook: 命令行人工介入 (CLI HITL) — LangGraph 版
对应 PocketFlow: pocketflow-cli-hitl/

GetTopic → GenerateJoke → GetFeedback → (Disapprove → GenerateJoke | Approve → END)
人机协作模式：LLM 生成 → 用户评审 → 不满意重来
"""

import os
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    topic: str
    current_joke: str
    disliked_jokes: List[str]
    user_feedback: str


def get_topic_node(state: State) -> dict:
    """同 PocketFlow GetTopicNode"""
    topic = input("What topic would you like a joke about? ")
    return {"topic": topic}


def generate_joke_node(state: State) -> dict:
    """同 PocketFlow GenerateJokeNode"""
    topic = state.get("topic", "anything")
    disliked = state.get("disliked_jokes", [])

    if disliked:
        disliked_str = "; ".join(disliked)
        prompt = f"The user did not like the following jokes: [{disliked_str}]. Please generate a new, different joke about {topic}."
    else:
        prompt = f"Please generate an one-liner joke about: {topic}. Make it short and funny."

    joke = llm.invoke(prompt).content
    print(f"\nJoke: {joke}")
    return {"current_joke": joke}


def get_feedback_node(state: State) -> dict:
    """同 PocketFlow GetFeedbackNode"""
    while True:
        feedback = input("Did you like this joke? (yes/no): ").strip().lower()
        if feedback in ["yes", "y", "no", "n"]:
            break
        print("Invalid input. Please type 'yes' or 'no'.")

    if feedback in ["yes", "y"]:
        print("Great! Glad you liked it.")
        return {"user_feedback": "approve"}
    else:
        current_joke = state.get("current_joke", "")
        disliked = list(state.get("disliked_jokes", []))
        if current_joke:
            disliked.append(current_joke)
        print("Okay, let me try another one.")
        return {"user_feedback": "disapprove", "disliked_jokes": disliked}


def route_after_feedback(state: State) -> str:
    if state.get("user_feedback") == "approve":
        return "end"
    return "disapprove"


def create_graph():
    graph = StateGraph(State)
    graph.add_node("get_topic", get_topic_node)
    graph.add_node("generate_joke", generate_joke_node)
    graph.add_node("get_feedback", get_feedback_node)

    graph.add_edge(START, "get_topic")
    graph.add_edge("get_topic", "generate_joke")
    graph.add_edge("generate_joke", "get_feedback")
    graph.add_conditional_edges("get_feedback", route_after_feedback, {
        "disapprove": "generate_joke",
        "end": END,
    })

    return graph.compile()


if __name__ == "__main__":
    print("Welcome to the Command-Line Joke Generator!")

    graph = create_graph()
    graph.invoke({
        "topic": "", "current_joke": "",
        "disliked_jokes": [], "user_feedback": "",
    })

    print("\nThanks for using the Joke Generator!")
