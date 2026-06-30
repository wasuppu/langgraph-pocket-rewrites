"""
B站视频 · 5分钟速读 —— LangGraph 版
============================================
对应 PocketFlow: PocketFlow-Tutorial-Youtube-Made-Simple
目标网站从 YouTube 改为 Bilibili（B站）

流程:
  ProcessVideo → ExtractTopics → [Send: ProcessTopic × N] → MergeResults → GenerateHTML

使用 LangGraph 的 StateGraph + Send API 实现话题级并行处理。
"""

import argparse
import logging
import sys
import os
import operator
import yaml
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send

from utils.call_llm import call_llm
from utils.bilibili_processor import get_video_info
from utils.html_generator import html_generator

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("bilibili_processor.log")],
)
logger = logging.getLogger(__name__)


# ========== State 定义 ==========


class State(TypedDict):
    """主状态：贯穿整个处理流程"""
    url: str
    video_info: dict
    topics: list  # LLM提取的话题列表（含问题和答案占位）
    processed_topics: Annotated[List[dict], operator.add]  # Send扇出后的结果收集
    html_output: str


class TopicTask(TypedDict):
    """Send 扇出时传给单个话题处理节点的状态"""
    topic: dict         # 单个话题 {title, questions: [{original, rephrased, answer}]}
    transcript: str     # 完整字幕文本


# ========== 节点函数 ==========


def process_video_node(state: State) -> dict:
    """处理B站视频URL，提取视频信息（标题、字幕、封面）"""
    url = state.get("url", "")
    if not url:
        raise ValueError("未提供B站视频URL")

    logger.info(f"正在处理B站视频: {url}")
    video_info = get_video_info(url)

    if "error" in video_info:
        raise ValueError(f"视频处理失败: {video_info['error']}")

    logger.info(f"视频标题: {video_info.get('title')}")
    logger.info(f"字幕长度: {len(video_info.get('transcript', ''))} 字符")

    if not video_info.get("transcript"):
        logger.warning("未获取到字幕，将仅使用视频简介作为上下文")

    return {"video_info": video_info}


def extract_topics_node(state: State) -> dict:
    """从视频字幕中提取最多5个话题，每个话题生成最多3个引人思考的问题"""
    video_info = state["video_info"]
    transcript = video_info.get("transcript", "")
    title = video_info.get("title", "")

    prompt = f"""
你是一位专业的内容分析师。请根据以下B站视频的字幕内容，找出最多5个最有趣的话题，
并为每个话题生成最多3个最引人思考的问题。
这些问题不必是视频中直接提问的，可以是对内容的延伸思考或澄清性问题。

视频标题：{title}

字幕内容：
{transcript}

请以YAML格式返回你的分析结果：

```yaml
topics:
  - title: |
        话题一的标题
    questions:
      - |
        关于话题一的问题1？
      - |
        关于话题一的问题2？
  - title: |
        话题二的标题
    questions:
        ...
```
"""

    response = call_llm(prompt)

    # 提取 YAML 内容
    yaml_str = response.split("```yaml")[1].split("```")[0].strip() if "```yaml" in response else response
    parsed = yaml.safe_load(yaml_str)
    raw_topics = parsed.get("topics", [])[:5]

    # 构建标准话题结构
    result_topics = []
    for topic in raw_topics:
        topic_title = topic.get("title", "")
        raw_questions = topic.get("questions", [])

        result_topics.append({
            "title": topic_title,
            "questions": [
                {"original": q, "rephrased": "", "answer": ""}
                for q in raw_questions
            ],
        })

    total_questions = sum(len(t.get("questions", [])) for t in result_topics)
    logger.info(f"提取了 {len(result_topics)} 个话题，共 {total_questions} 个问题")

    return {"topics": result_topics}


def route_after_extract(state: State) -> str:
    """检查是否有话题需要处理，决定走扇出路径还是跳过"""
    if state.get("topics"):
        return "fanout"
    else:
        logger.warning("没有话题需要处理，跳过内容加工")
        return "skip"


def fanout_topics_node(state: State) -> dict:
    """扇出中转节点：不做任何处理，仅作为 Send 路由的起点"""
    return {}


def route_fanout_to_topics(state: State) -> list[Send]:
    """为每个话题创建一个 Send，扇出到 process_topic_node 并行处理"""
    topics = state.get("topics", [])
    transcript = state["video_info"].get("transcript", "")

    sends = [
        Send("process_topic", {"topic": topic, "transcript": transcript})
        for topic in topics
    ]
    logger.info(f"扇出 {len(sends)} 个话题进行并行处理")
    return sends


def process_topic_node(state: TopicTask) -> dict:
    """处理单个话题：改写标题、改写问题、生成ELI5解答"""
    topic = state["topic"]
    transcript = state["transcript"]

    topic_title = topic["title"]
    questions = [q["original"] for q in topic["questions"]]

    prompt = f"""你是一位面向儿童的科普作家。给定一个B站视频的话题和相关问题，
请改写这个话题标题和问题使其更清晰易懂，并为每个问题提供 ELI5（像讲给5岁小朋友一样）的解答。

话题：{topic_title}

问题列表：
{chr(10).join([f"- {q}" for q in questions])}

字幕原文片段：
{transcript}

对于话题标题和问题：
1. 保持有趣、吸引人，但要简洁

对于解答：
1. 使用 HTML 标签格式化，用 <b> 和 <i> 标签突出重点
2. 优先使用 <ol> 和 <li> 标签组织列表。理想情况下，<li> 后面跟 <b> 来表示关键点
3. 引用重要概念时用 <b> 加粗，并用通俗易懂的语言解释（例如："<b>量子计算</b>就像一台超快的魔法计算器"）
4. 保持解答有趣但简洁，每个回答不超过100字

请以YAML格式返回：

```yaml
rephrased_title: |
    用10个字左右的吸引人话题标题
questions:
  - original: |
        {questions[0] if len(questions) > 0 else ''}
    rephrased: |
        用15个字左右的引人思考的问题
    answer: |
        用5岁小朋友能理解的通俗语言，100字以内的解答
  - original: |
        {questions[1] if len(questions) > 1 else ''}
    ...
```
"""

    response = call_llm(prompt)

    # 提取 YAML 内容
    yaml_str = response.split("```yaml")[1].split("```")[0].strip() if "```yaml" in response else response
    parsed = yaml.safe_load(yaml_str)

    rephrased_title = parsed.get("rephrased_title", topic_title)
    processed_questions = parsed.get("questions", [])

    result = {
        "title": topic_title,  # 保留原标题用于匹配合并
        "rephrased_title": rephrased_title,
        "questions": processed_questions,
    }

    return {"processed_topics": [result]}


def merge_results_node(state: State) -> dict:
    """将并行处理的结果合并回原始话题列表"""
    topics = state.get("topics", [])
    processed_topics = state.get("processed_topics", [])

    # 构建原标题 → 处理结果的映射
    title_to_processed = {
        p["title"]: p for p in processed_topics
    }

    # 更新每个话题
    for topic in topics:
        topic_title = topic["title"]
        if topic_title in title_to_processed:
            processed = title_to_processed[topic_title]
            topic["rephrased_title"] = processed.get("rephrased_title", topic_title)

            # 构建原问题 → 处理后问题的映射
            orig_to_processed = {
                q.get("original", ""): q for q in processed.get("questions", [])
            }

            for q in topic["questions"]:
                original = q.get("original", "")
                if original in orig_to_processed:
                    pq = orig_to_processed[original]
                    q["rephrased"] = pq.get("rephrased", original)
                    q["answer"] = pq.get("answer", "")

    logger.info(f"合并了 {len(processed_topics)} 个处理结果到 {len(topics)} 个话题")
    return {"topics": topics}


def generate_html_node(state: State) -> dict:
    """根据处理好的话题生成最终HTML页面"""
    video_info = state.get("video_info", {})
    topics = state.get("topics", [])

    title = video_info.get("title", "B站视频摘要")
    thumbnail_url = video_info.get("thumbnail_url", "")

    # 构建 HTML sections
    sections = []
    for topic in topics:
        if not topic.get("questions"):
            continue

        section_title = topic.get("rephrased_title", topic.get("title", ""))

        bullets = []
        for question in topic.get("questions", []):
            q = question.get("rephrased", question.get("original", ""))
            a = question.get("answer", "")

            if q.strip() and a.strip():
                bullets.append((q, a))

        if bullets:
            sections.append({"title": section_title, "bullets": bullets})

    # 生成并保存 HTML
    html_content = html_generator(title, thumbnail_url, sections)

    with open("output.html", "w", encoding="utf-8") as f:
        f.write(html_content)

    logger.info(f"HTML 报告已生成: {os.path.abspath('output.html')}")
    return {"html_output": html_content}


# ========== 图构建 ==========


def create_bilibili_flow():
    """创建并编译 LangGraph 图"""
    graph = StateGraph(State)

    # 添加节点
    graph.add_node("process_video", process_video_node)
    graph.add_node("extract_topics", extract_topics_node)
    graph.add_node("fanout_topics", fanout_topics_node)  # 扇出中转（Send路由起点）
    graph.add_node("process_topic", process_topic_node)
    graph.add_node("merge_results", merge_results_node)
    graph.add_node("generate_html", generate_html_node)

    # 连线
    graph.add_edge(START, "process_video")
    graph.add_edge("process_video", "extract_topics")
    # 第一步：检查是否有话题 → 决定走扇出还是跳过
    graph.add_conditional_edges("extract_topics", route_after_extract, {
        "fanout": "fanout_topics",
        "skip": "merge_results",
    })
    # 第二步：从扇出中转节点通过 Send 分发到各话题
    graph.add_conditional_edges("fanout_topics", route_fanout_to_topics, ["process_topic"])
    graph.add_edge("process_topic", "merge_results")
    graph.add_edge("merge_results", "generate_html")
    graph.add_edge("generate_html", END)

    return graph.compile()


# ========== 入口 ==========


def main():
    parser = argparse.ArgumentParser(description="B站视频 · 5分钟速读 —— 提取视频要点并生成ELI5解读页面")
    parser.add_argument("--url", type=str, help="B站视频链接或BV号", required=False)
    args = parser.parse_args()

    url = args.url
    if not url:
        url = input("请输入B站视频链接或BV号: ")

    logger.info(f"开始处理: {url}")

    graph = create_bilibili_flow()
    result = graph.invoke({
        "url": url,
        "video_info": {},
        "topics": [],
        "processed_topics": [],
        "html_output": "",
    })

    print("\n" + "=" * 50)
    print("处理完成！")
    print(f"输出文件: {os.path.abspath('output.html')}")
    print("=" * 50 + "\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
