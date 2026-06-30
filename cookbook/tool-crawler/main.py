"""
Cookbook: 网站爬虫工具 — LangGraph 版
对应 PocketFlow: pocketflow-tool-crawler/

Crawl → Analyze(Batch) → GenerateReport
使用 requests + BeautifulSoup 真实爬取，LLM 分析内容
"""

import os
import yaml
import operator
from typing import TypedDict, List, Annotated
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


# ========== WebCrawler（同 PocketFlow tools/crawler.py）==========


class WebCrawler:
    def __init__(self, base_url: str, max_pages: int = 10):
        self.base_url = base_url
        self.max_pages = max_pages
        self.visited = set()

    def is_valid_url(self, url: str) -> bool:
        return urlparse(self.base_url).netloc == urlparse(url).netloc

    def extract_page_content(self, url: str) -> dict | None:
        try:
            resp = requests.get(url, timeout=10)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            content = {
                "url": url,
                "title": soup.title.string if soup.title else "",
                "text": soup.get_text(separator="\n", strip=True),
                "links": [],
            }
            for link in soup.find_all("a"):
                href = link.get("href")
                if href:
                    absolute = urljoin(url, href)
                    if self.is_valid_url(absolute):
                        content["links"].append(absolute)
            return content
        except Exception as e:
            print(f"Error crawling {url}: {e}")
            return None

    def crawl(self) -> list:
        to_visit = [self.base_url]
        results = []
        while to_visit and len(self.visited) < self.max_pages:
            url = to_visit.pop(0)
            if url in self.visited:
                continue
            print(f"Crawling: {url}")
            content = self.extract_page_content(url)
            if content:
                self.visited.add(url)
                results.append(content)
                new_urls = [u for u in content["links"] if u not in self.visited and u not in to_visit]
                to_visit.extend(new_urls)
        return results


# ========== State ==========


class State(TypedDict):
    base_url: str
    max_pages: int
    crawl_results: List[dict]
    analyzed_results: Annotated[List[dict], operator.add]
    report: str


class SinglePage(TypedDict):
    page: dict


# ========== 节点 ==========


def crawl_website_node(state: State) -> dict:
    """同 PocketFlow CrawlWebsiteNode"""
    base_url = state.get("base_url", "")
    max_pages = state.get("max_pages", 10)

    if not base_url:
        return {"crawl_results": []}

    crawler = WebCrawler(base_url, max_pages)
    results = crawler.crawl()
    return {"crawl_results": results}


def route_to_analyze(state: State):
    return [Send("analyze_page", {"page": p}) for p in state["crawl_results"] if p.get("text")]


def analyze_page(state: SinglePage) -> dict:
    """同 PocketFlow AnalyzeContentBatchNode.exec()"""
    page = state["page"]

    prompt = f"""
Analyze this webpage content:

Title: {page['title']}
URL: {page['url']}
Content: {page['text'][:2000]}

Please provide:
1. A brief summary (2-3 sentences)
2. Main topics/keywords (up to 5)
3. Content type (article, product page, etc)

Output in YAML format:
```yaml
summary: >
    brief summary here
topics:
    - topic 1
    - topic 2
content_type: type here
```"""
    try:
        resp = llm.invoke(prompt)
        yaml_str = resp.content.split("```yaml")[1].split("```")[0].strip()
        analysis = yaml.safe_load(yaml_str)
        assert "summary" in analysis
        assert "topics" in analysis
        assert "content_type" in analysis
    except Exception as e:
        analysis = {"summary": f"Error: {e}", "topics": [], "content_type": "unknown"}

    page["analysis"] = analysis
    return {"analyzed_results": [page]}


def generate_report_node(state: State) -> dict:
    """同 PocketFlow GenerateReportNode"""
    results = state.get("analyzed_results", [])
    if not results:
        report = "No results to report"
    else:
        lines = [f"Analysis Report", f"Total pages analyzed: {len(results)}", ""]
        for page in results:
            analysis = page.get("analysis", {})
            lines.append(f"Page: {page['url']}")
            lines.append(f"Title: {page['title']}")
            lines.append(f"Summary: {analysis.get('summary', 'N/A')}")
            lines.append(f"Topics: {', '.join(analysis.get('topics', []))}")
            lines.append(f"Content Type: {analysis.get('content_type', 'unknown')}")
            lines.append("-" * 80)
        report = "\n".join(lines)

    print("\nReport generated:")
    print(report)
    return {"report": report}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("crawl_website", crawl_website_node)
    graph.add_node("analyze_page", analyze_page)
    graph.add_node("generate_report", generate_report_node)

    graph.add_edge(START, "crawl_website")
    graph.add_conditional_edges("crawl_website", route_to_analyze, ["analyze_page"])
    graph.add_edge("analyze_page", "generate_report")
    graph.add_edge("generate_report", END)

    return graph.compile()


if __name__ == "__main__":
    url = input("Enter website URL to crawl (e.g., https://example.com): ")
    if url:
        graph = create_graph()
        graph.invoke({
            "base_url": url, "max_pages": 1,
            "crawl_results": [], "analyzed_results": [], "report": "",
        })
    else:
        print("Error: URL is required")
