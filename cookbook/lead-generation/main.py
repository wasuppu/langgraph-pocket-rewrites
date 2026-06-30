"""
Cookbook: 潜在客户开发 — LangGraph 版
对应 PocketFlow: pocketflow-lead-generation/

ScrapeLeads → EnrichLeads → ScoreLeads → PersonalizeEmails
线性管线：加载 → 增强 → 评分 → 生成个性化邮件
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

PRODUCT = "PocketFlow — a 100-line LLM framework for building agentic applications"

SAMPLE_LEADS = [
    {"name": "Sarah Chen", "title": "VP Engineering", "company": "DataStream",
     "enrichment": "Recently raised Series B; blog posts about scaling ML pipelines"},
    {"name": "Marcus Webb", "title": "CTO", "company": "FinLabs",
     "enrichment": "Migrating legacy Java services to Python; active in LLM meetups"},
    {"name": "Priya Patel", "title": "Head of AI", "company": "MediCore",
     "enrichment": "Published paper on clinical NLP; hiring an AI platform team"},
    {"name": "James Liu", "title": "Senior Dev", "company": "SmallCo",
     "enrichment": "Solo developer maintaining internal tools; no decision-making authority"},
    {"name": "Olivia Ross", "title": "Engineering Manager", "company": "GreenTech",
     "enrichment": "Leading a 12-person team; evaluating RAG solutions for customer support"},
]


class State(TypedDict):
    leads: List[dict]
    emails: List[dict]


def scrape_leads_node(state: State) -> dict:
    leads = state.get("leads", SAMPLE_LEADS)
    print(f"  📋 Loaded {len(leads)} leads")
    return {"leads": leads}


def enrich_leads_node(state: State) -> dict:
    print(f"  🔍 Enriched {len(state['leads'])} leads with company intel")
    return {}


def score_leads_node(state: State) -> dict:
    leads = state["leads"]
    leads_text = "\n".join(
        f"- {l['name']}, {l['title']} at {l['company']}: {l.get('enrichment', '')}"
        for l in leads
    )
    prompt = f"""Score each lead 1-10 for selling "{PRODUCT}".
Score based on: likely need for LLM tooling, seniority, technical role.

Leads:
{leads_text}

Output ONLY yaml:
```yaml
scores:
  - name: "Sarah Chen"
    score: 8
    reason: "one sentence why"
```"""
    resp = llm.invoke(prompt)
    yaml_str = resp.content.split("```yaml")[1].split("```")[0].strip()
    score_map = {s["name"]: s for s in yaml.safe_load(yaml_str)["scores"]}

    for lead in leads:
        match = score_map.get(lead["name"], {})
        lead["score"] = match.get("score", 0)
        lead["score_reason"] = match.get("reason", "")

    leads.sort(key=lambda x: x["score"], reverse=True)
    for lead in leads:
        emoji = "🟢" if lead["score"] >= 6 else "🔴"
        print(f"  {emoji} {lead['name']} ({lead['title']}): {lead['score']}/10 — {lead['score_reason']}")

    return {"leads": leads}


def personalize_emails_node(state: State) -> dict:
    hot = [l for l in state["leads"] if l["score"] >= 6]
    print(f"  ✍️  Generating personalized emails for {len(hot)} qualified leads...")

    emails = []
    for lead in hot:
        prompt = f"""Write a 3-sentence cold email to {lead['name']}, {lead['title']} at {lead['company']}.
Product: {PRODUCT}
About them: {lead.get('enrichment', '')}

Rules:
- Reference something specific about their company
- Connect to a problem they likely have
- End with a specific ask (15 min call)
- No filler phrases
- Subject line first"""
        emails.append({"lead": lead, "email": llm.invoke(prompt).content})

    print(f"  ✅ Generated {len(emails)} personalized emails")
    return {"emails": emails}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("scrape_leads", scrape_leads_node)
    graph.add_node("enrich_leads", enrich_leads_node)
    graph.add_node("score_leads", score_leads_node)
    graph.add_node("personalize_emails", personalize_emails_node)

    graph.add_edge(START, "scrape_leads")
    graph.add_edge("scrape_leads", "enrich_leads")
    graph.add_edge("enrich_leads", "score_leads")
    graph.add_edge("score_leads", "personalize_emails")
    graph.add_edge("personalize_emails", END)

    return graph.compile()


if __name__ == "__main__":
    print("🚀 Starting Lead-Generation Pipeline")
    print("=" * 50)
    print("\n📋 Step 1 — Scraping leads")
    print("🔍 Step 2 — Enriching leads")
    print("🤔 Step 3 — Scoring leads with LLM")
    print("✍️  Step 4 — Personalizing emails\n")

    graph = create_graph()
    result = graph.invoke({"leads": [], "emails": []})

    print("\n" + "=" * 50)
    print("📧 Generated Emails")
    print("=" * 50)
    for item in result.get("emails", []):
        lead = item["lead"]
        print(f"\n--- {lead['name']} ({lead['title']} @ {lead['company']}) | Score: {lead['score']}/10 ---")
        print(item["email"])
        print()
