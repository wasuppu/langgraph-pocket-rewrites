"""
Cookbook: 多智能体协作 (Taboo 猜词游戏) — LangGraph 版
对应 PocketFlow: pocketflow-multi-agent/

两个异步智能体通过 asyncio.Queue 通信：
- Hinter: 接收猜测反馈，生成新提示
- Guesser: 接收提示，做出猜测
两个图通过 asyncio.gather 并发运行
"""

import asyncio
import os
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class GameState(TypedDict):
    target_word: str
    forbidden_words: list
    past_guesses: list
    hinter_queue: asyncio.Queue
    guesser_queue: asyncio.Queue


async def hinter_agent(state: GameState) -> dict:
    guess = await state["hinter_queue"].get()
    if guess == "GAME_OVER":
        return {}

    target = state["target_word"]
    forbidden = state["forbidden_words"]
    past_guesses = state.get("past_guesses", [])

    prompt = f"Generate hint for '{target}'\nForbidden words: {forbidden}"
    if past_guesses:
        prompt += f"\nPrevious wrong guesses: {past_guesses}\nMake hint more specific."
    prompt += "\nUse at most 5 words."

    hint = llm.invoke(prompt).content
    print(f"\nHinter: Here's your hint - {hint}")
    await state["guesser_queue"].put(hint)
    return {}


def route_after_hinter(state: GameState) -> str:
    return "continue"


async def guesser_agent(state: GameState) -> dict:
    hint = await state["guesser_queue"].get()
    past_guesses = state.get("past_guesses", [])

    prompt = f"Given hint: {hint}, past wrong guesses: {past_guesses}, make a new guess. Directly reply a single word:"
    guess = llm.invoke(prompt).content.strip()
    print(f"Guesser: I guess it's - {guess}")

    if guess.lower() == state["target_word"].lower():
        print("Game Over - Correct guess!")
        await state["hinter_queue"].put("GAME_OVER")
        return {}

    if "past_guesses" not in state:
        state["past_guesses"] = []
    state["past_guesses"].append(guess)
    await state["hinter_queue"].put(guess)
    return {}


def route_after_guesser(state: GameState) -> str:
    return "continue"


def create_hinter_graph():
    graph = StateGraph(GameState)
    graph.add_node("hinter", hinter_agent)
    graph.add_edge(START, "hinter")
    graph.add_conditional_edges("hinter", route_after_hinter, {"continue": "hinter"})
    return graph.compile()


def create_guesser_graph():
    graph = StateGraph(GameState)
    graph.add_node("guesser", guesser_agent)
    graph.add_edge(START, "guesser")
    graph.add_conditional_edges("guesser", route_after_guesser, {"continue": "guesser"})
    return graph.compile()


async def main():
    shared = {
        "target_word": "nostalgic",
        "forbidden_words": ["memory", "past", "remember", "feeling", "longing"],
        "hinter_queue": asyncio.Queue(),
        "guesser_queue": asyncio.Queue(),
    }

    print("=========== Taboo Game Starting! ===========")
    print(f"Target word: {shared['target_word']}")
    print(f"Forbidden words: {shared['forbidden_words']}")
    print("============================================")

    await shared["hinter_queue"].put("")

    hinter_graph = create_hinter_graph()
    guesser_graph = create_guesser_graph()

    await asyncio.gather(
        hinter_graph.ainvoke(shared),
        guesser_graph.ainvoke(shared),
    )

    print("=========== Game Complete! ===========")


if __name__ == "__main__":
    asyncio.run(main())
