"""
Cookbook: Agent-to-Agent (A2A) — LangGraph 版
对应 PocketFlow: pocketflow-a2a/

A2A Server: 将 LangGraph Agent 封装为 A2A 服务
使用 LangGraph 的 Agent 循环 + a2a-sdk 暴露为 A2A endpoint
"""

import os
import logging
from typing import TypedDict, List
import yaml
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model
from ddgs import DDGS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


def search_web(query: str) -> str:
    results = DDGS().text(query, max_results=5)
    return "\n\n".join([
        f"Title: {r['title']}\nURL: {r['href']}\nSnippet: {r['body']}"
        for r in results
    ])


class State(TypedDict):
    question: str
    context: str
    search_query: str
    answer: str


def decide_action_node(state: State) -> dict:
    question = state["question"]
    context = state.get("context", "No previous search")

    prompt = f"""
### CONTEXT
You are a research assistant that can search the web.
Question: {question}
Previous Research: {context}

### ACTION SPACE
[1] search - Look up more information on the web, Parameters: query (str)
[2] answer - Answer the question with current knowledge

Return in YAML:
```yaml
thinking: |
    <reasoning>
action: search OR answer
search_query: <query if action is search>
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    decision = yaml.safe_load(yaml_str)
    return {"search_query": decision.get("search_query", "")}


def route_after_decide(state: State) -> str:
    if state.get("search_query"):
        return "search"
    return "answer"


def search_node(state: State) -> dict:
    results = search_web(state["search_query"])
    previous = state.get("context", "")
    return {"context": previous + "\n\nSEARCH: " + state["search_query"] + "\nRESULTS: " + results}


def answer_node(state: State) -> dict:
    prompt = f"""
Based on the following information, answer the question.
Question: {state['question']}
Research: {state.get('context', '')}

Provide a comprehensive answer.
"""
    return {"answer": llm.invoke(prompt).content}


def create_agent_graph():
    graph = StateGraph(State)
    graph.add_node("decide_action", decide_action_node)
    graph.add_node("search", search_node)
    graph.add_node("answer", answer_node)

    graph.add_edge(START, "decide_action")
    graph.add_conditional_edges("decide_action", route_after_decide, {"search": "search", "answer": "answer"})
    graph.add_edge("search", "decide_action")
    graph.add_edge("answer", END)

    return graph.compile()


# ========== A2A Server (同 PocketFlow a2a_server.py) ==========


def start_a2a_server(host="localhost", port=10003):
    """启动 A2A Server —— 使用 a2a-sdk 或 common A2A 协议库"""
    try:
        from common.server import A2AServer
        from common.types import AgentCard, AgentCapabilities, AgentSkill
    except ImportError:
        logger.warning("A2A common libraries not found. Install a2a-sdk or copy common/ from PocketFlow cookbook.")
        return

    if not os.getenv("OPENAI_API_KEY") and not os.getenv("DEEPSEEK_API_KEY"):
        raise ValueError("Set DEEPSEEK_API_KEY or OPENAI_API_KEY")

    capabilities = AgentCapabilities(streaming=False, pushNotifications=False, stateTransitionHistory=False)
    skill = AgentSkill(
        id="web_research_qa",
        name="Web Research and Answering",
        description="Answers questions using web search results when necessary.",
        tags=["research", "qa", "web search"],
        examples=["Who won the Nobel Prize in Physics 2024?", "What is quantum computing?"],
    )
    agent_card = AgentCard(
        name="LangGraph Research Agent (A2A Wrapped)",
        description="A research agent based on LangGraph, accessible via A2A.",
        url=f"http://{host}:{port}/",
        version="0.1.0-a2a",
        capabilities=capabilities,
        skills=[skill],
    )

    class LangGraphTaskManager:
        SUPPORTED_CONTENT_TYPES = ["text/plain"]

        async def on_message(self, message):
            question = message.get("content", "")
            graph = create_agent_graph()
            result = graph.invoke({"question": question, "context": "", "search_query": "", "answer": ""})
            return {"answer": result.get("answer", ""), "context": result.get("context", "")}

    server = A2AServer(agent_card=agent_card, task_manager=LangGraphTaskManager(), host=host, port=port)
    logger.info(f"Starting A2A server on http://{host}:{port}")
    server.start()


if __name__ == "__main__":
    import click

    @click.command()
    @click.option("--host", default="localhost")
    @click.option("--port", default=10003)
    def main(host, port):
        start_a2a_server(host, port)

    main()
