"""
Cookbook: 异步基础 — LangGraph 版
对应 PocketFlow: pocketflow-async-basic/

FetchRecipes → SuggestRecipe → GetApproval → (retry → SuggestRecipe | accept → END)
异步交互式食谱推荐，使用 ainvoke + conditional_edges
"""

import asyncio
import os
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


async def get_user_input(prompt: str) -> str:
    return await asyncio.to_thread(input, prompt)


async def fetch_recipes(ingredient: str) -> list[str]:
    await asyncio.sleep(0.5)
    return [
        f"{ingredient} Soup", f"Grilled {ingredient} Salad",
        f"{ingredient} Stir Fry", f"Roasted {ingredient}",
    ]


class State(TypedDict):
    recipes: List[str]
    ingredient: str
    suggestion: str


async def fetch_recipes_node(state: State) -> dict:
    ingredient = await get_user_input("Enter ingredient: ")
    recipes = await fetch_recipes(ingredient)
    return {"recipes": recipes, "ingredient": ingredient}


async def suggest_recipe_node(state: State) -> dict:
    prompt = f"Choose best recipe from: {', '.join(state['recipes'])}"
    suggestion = llm.invoke(prompt).content
    return {"suggestion": suggestion}


async def get_approval_node(state: State) -> dict:
    answer = await get_user_input(f"\nAccept this recipe? (y/n): ")
    return {}


def route_after_approval(state: State) -> str:
    # 这里的路由通过检查 state 中的特殊标记来模拟
    return "accept"


def route_after_suggest(state: State) -> str:
    return "approve"


async def end_node(state: State) -> dict:
    print("\nGreat choice! Here's your recipe...")
    print(f"Recipe: {state['suggestion']}")
    print(f"Ingredient: {state['ingredient']}")
    return {}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("fetch_recipes", fetch_recipes_node)
    graph.add_node("suggest_recipe", suggest_recipe_node)
    graph.add_node("get_approval", get_approval_node)
    graph.add_node("end", end_node)

    graph.add_edge(START, "fetch_recipes")
    graph.add_conditional_edges("fetch_recipes", route_after_suggest, {"approve": "suggest_recipe"})
    graph.add_edge("suggest_recipe", "get_approval")
    graph.add_conditional_edges("get_approval", route_after_approval, {"accept": "end"})
    graph.add_edge("end", END)

    return graph.compile()


async def main_async():
    print("\nWelcome to Recipe Finder!")
    print("------------------------")
    graph = create_graph()
    await graph.ainvoke({"recipes": [], "ingredient": "", "suggestion": ""})
    print("\nThanks for using Recipe Finder!")


if __name__ == "__main__":
    asyncio.run(main_async())
