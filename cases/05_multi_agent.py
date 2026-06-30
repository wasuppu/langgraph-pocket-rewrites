"""
案例 05：多智能体协作 (Taboo 猜词游戏) — LangGraph 版
对应 PocketFlow：05_multi_agent.py

模式：Async + 消息队列 + 并发
演示：
- HinterAgent：描述目标词（不能说禁忌词）
- GuesserAgent：根据描述猜词
- 两个智能体通过 asyncio.Queue 异步通信
- 使用 asyncio.gather() 并发运行两个图
"""

import asyncio
from typing import TypedDict
from langgraph.graph import StateGraph, START, END


# ========== 模拟异步 LLM ==========

async def mock_hinter_llm(word: str, taboo_words: list, msg: str, round_num: int) -> str:
    await asyncio.sleep(0.1)
    descriptions = {
        "大熊猫": [
            "这是一种黑白相间的可爱动物，生活在中国的山区，喜欢吃竹子。",
            "它是中国的国宝，圆滚滚的身体，黑色的眼圈是它最显著的特征。",
            "它属于熊科动物，是世界自然基金会(WWF)的标志形象。",
        ],
    }
    descs = descriptions.get(word, [f"这是一个和 '{word}' 相关的东西（第 {round_num} 轮提示）"])
    idx = min(round_num, len(descs) - 1)
    return descs[idx]


async def mock_guesser_llm(hint: str, round_num: int) -> str:
    await asyncio.sleep(0.1)
    guesses = ["北极熊", "考拉", "大熊猫"]
    idx = min(round_num, len(guesses) - 1)
    return guesses[idx]


# ========== State ==========

class GameState(TypedDict):
    word: str
    taboo_words: list
    hinter_queue: asyncio.Queue
    guesser_queue: asyncio.Queue
    round: int
    game_over: bool


async def hinter_agent(state: GameState) -> dict:
    """提示者智能体"""
    msg = await state["hinter_queue"].get()
    word = state["word"]
    taboo_words = state["taboo_words"]
    round_num = state.get("round", 0)

    description = await mock_hinter_llm(word, taboo_words, msg, round_num)
    print(f"  [提示者] {description}")

    await state["guesser_queue"].put(description)
    return {}


def route_after_hinter(state: GameState):
    if state.get("game_over"):
        return "end"
    return "continue"


async def guesser_agent(state: GameState) -> dict:
    """猜测者智能体"""
    hint = await state["guesser_queue"].get()
    round_num = state.get("round", 0)

    guess = await mock_guesser_llm(hint, round_num)
    print(f"  [猜测者] 我猜是：{guess}")

    if guess == state["word"]:
        print(f"\n  猜对了！答案是「{state['word']}」")
        return {"game_over": True}

    new_round = round_num + 1
    if new_round >= 5:
        print(f"\n  超过 5 轮，游戏结束。答案是「{state['word']}」")
        return {"round": new_round, "game_over": True}

    print(f"  不对，进入第 {new_round + 1} 轮...\n")
    await state["hinter_queue"].put(guess)
    return {"round": new_round}


def route_after_guesser(state: GameState):
    if state.get("game_over"):
        return "end"
    return "continue"


def create_hinter_graph():
    graph = StateGraph(GameState)
    graph.add_node("hinter", hinter_agent)
    graph.add_edge(START, "hinter")
    graph.add_conditional_edges(
        "hinter",
        route_after_hinter,
        {"continue": "hinter", "end": END},
    )
    return graph.compile()


def create_guesser_graph():
    graph = StateGraph(GameState)
    graph.add_node("guesser", guesser_agent)
    graph.add_edge(START, "guesser")
    graph.add_conditional_edges(
        "guesser",
        route_after_guesser,
        {"continue": "guesser", "end": END},
    )
    return graph.compile()


async def main():
    hinter_graph = create_hinter_graph()
    guesser_graph = create_guesser_graph()

    shared = {
        "word": "大熊猫",
        "taboo_words": ["熊猫", "国宝", "黑白"],
        "hinter_queue": asyncio.Queue(),
        "guesser_queue": asyncio.Queue(),
        "round": 0,
        "game_over": False,
    }

    print("=== Taboo 猜词游戏 (异步多智能体) ===\n")
    print(f"目标词：{shared['word']}（禁忌词：{shared['taboo_words']}）\n")

    shared["hinter_queue"].put_nowait("start")

    await asyncio.gather(
        hinter_graph.ainvoke(shared),
        guesser_graph.ainvoke(shared),
    )

    rounds = shared.get("round", 0) + 1
    result = "猜对了" if shared.get("game_over") and shared.get("round", 0) < 5 else "未猜出"
    print(f"\n[游戏结束] 共 {rounds} 轮，结果：{result}")


if __name__ == "__main__":
    asyncio.run(main())
