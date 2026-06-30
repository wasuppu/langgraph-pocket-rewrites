"""
B站视频 → 图文文章 —— LangGraph 版
========================================
将B站视频字幕整理为带截图的完整阅读材料。

流程:
  ProcessVideo → FormatText → ExtractMedia → GenerateArticle

关键步骤:
  1. 获取字幕，连接文字，添加标点，按语意分段
  2. 在对应时间点截取有代表性的画面
  3. 利用视频章节信息辅助分段
"""

import argparse
import logging
import sys
import os
import json
import yaml
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from dotenv import load_dotenv


from utils.call_llm import call_llm
from utils.bilibili_processor import get_video_info
from utils.media_utils import check_ffmpeg, extract_frames_batch
from utils.html_generator import generate_article

# 加载环境变量
load_dotenv()

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("bilibili_article.log")],
)
logger = logging.getLogger(__name__)

# 输出目录
OUTPUT_DIR = "output"


# ========== State 定义 ==========


class State(TypedDict):
    """主状态：贯穿整个处理流程"""

    url: str
    video_info: dict  # {title, bvid, cid, thumbnail_url, duration, subtitles, chapters, stream_url}
    segments: (
        list  # [{heading, start_time, end_time, text, keyframe_time, image_path}, ...]
    )
    article_html: str
    output_path: str


# ========== 节点函数 ==========


def process_video_node(state: State) -> dict:
    """第一步：获取视频字幕、章节、视频流地址等所有信息"""
    url = state.get("url", "")
    if not url:
        raise ValueError("未提供B站视频URL")

    logger.info(f"正在获取B站视频信息: {url}")
    video_info = get_video_info(url)

    if "error" in video_info:
        raise ValueError(f"视频信息获取失败: {video_info['error']}")

    title = video_info.get("title", "未知标题")
    subtitle_count = len(video_info.get("subtitles", []))
    chapter_count = len(video_info.get("chapters", []))
    has_stream = bool(video_info.get("stream_url"))

    logger.info(f"视频标题: {title}")
    logger.info(f"字幕条数: {subtitle_count}")
    logger.info(f"章节数: {chapter_count}")
    logger.info(f"视频流: {'可用' if has_stream else '不可用'}")
    logger.info(f"时长: {video_info.get('duration', 0)}秒")

    return {"video_info": video_info}


def format_text_node(state: State) -> dict:
    """第二步：将字幕文字连接、添加标点、按语意分段，生成适合阅读的文本"""
    video_info = state["video_info"]
    subtitles = video_info.get("subtitles", [])
    chapters = video_info.get("chapters", [])
    title = video_info.get("title", "")

    if not subtitles:
        raise ValueError("视频没有字幕，无法生成文章。请选择有CC字幕的B站视频。")

    # 构建带时间戳的字幕文本供LLM处理
    subtitle_text_lines = []
    for entry in subtitles:
        t = entry.get("from", 0)
        content = entry.get("content", "").strip()
        if content:
            subtitle_text_lines.append(f"[{t:.1f}s] {content}")

    subtitle_text = "\n".join(subtitle_text_lines)
    logger.info(f"字幕文本总长度: {len(subtitle_text)} 字符")

    # 构建章节提示
    chapter_hint = ""
    if chapters:
        chapter_lines = ["\n## 视频已有的章节分段（参考）\n"]
        for ch in chapters:
            ch_title = ch.get("title", "")
            ch_start = ch.get("start_time", 0)
            chapter_lines.append(f"- [{ch_start:.0f}s] {ch_title}")
        chapter_hint = "\n".join(chapter_lines)

    prompt = f"""你是一位专业的文字编辑。请将以下B站视频的字幕文字整理成适合阅读的图文文章。

## 任务

1. **添加标点**: 将没有标点的字幕连接成完整的句子，添加适当的中文标点符号（，。！？；：等）
2. **语义分段**: 按照内容的逻辑和语义，将文字分成合适的小节。每节对应一个相对独立的话题或知识点
3. **生成小标题**: 为每个小节生成一个简洁的标题（10字以内）
4. **推荐截图时间**: 为每个小节推荐一个最适合截图的视频时间点（通常是该小节内容的中间或关键画面时刻）
5. **保留时间信息**: 记录每个小节的起始和结束时间

## 视频信息

视频标题：{title}
{chapter_hint}

## 字幕原文（带时间戳）

{subtitle_text}

## 输出格式

请严格按以下YAML格式返回（不要包含其他内容）：

```yaml
segments:
  - heading: "小节标题（10字以内）"
    start_time: 0.0
    end_time: 120.0
    keyframe_time: 60.0
    text: |
      格式化后的正文文字。
      标点符号已补齐，段落已按语义分割。
      每个自然段之间用空行分隔。

  - heading: "下一个小节标题"
    start_time: 120.0
    end_time: 250.0
    keyframe_time: 180.0
    text: |
      第二小节的格式化正文。
```

## 注意事项

- 保持原文的意思和风格，不要随意删减或改写
- 口语化的表达可以适度保留，但要去掉口头禅和重复
- 视频中的代码、公式、专业术语要保持原样
- 时长超过30分钟的视频，分出8-15个小节；较短的视频可分3-8个小节
- keyframe_time 取小节中间时刻或最可能有画面变化的位置
"""

    logger.info("正在调用LLM进行文字格式化...")
    response = call_llm(prompt)

    # 提取 YAML 内容
    yaml_str = (
        response.split("```yaml")[1].split("```")[0].strip()
        if "```yaml" in response
        else response
    )
    parsed = yaml.safe_load(yaml_str)
    raw_segments = parsed.get("segments", [])

    # 构建标准分段结构
    segments = []
    for seg in raw_segments:
        segments.append(
            {
                "heading": seg.get("heading", ""),
                "start_time": float(seg.get("start_time", 0)),
                "end_time": float(seg.get("end_time", 0)),
                "keyframe_time": float(
                    seg.get("keyframe_time", seg.get("start_time", 0))
                ),
                "text": seg.get("text", ""),
                "image_path": "",  # 待 extract_media_node 填充
                "image_time": float(seg.get("keyframe_time", seg.get("start_time", 0))),
            }
        )

    logger.info(f"文字格式化完成，共 {len(segments)} 个小节")
    for i, seg in enumerate(segments):
        logger.info(
            f"  小节{i+1}: [{seg['start_time']:.0f}s-{seg['end_time']:.0f}s] {seg['heading']}"
        )

    return {"segments": segments}


def extract_media_node(state: State) -> dict:
    """第三步：在关键时间点截取视频画面，与文字段落关联"""
    segments = state.get("segments", [])
    video_info = state.get("video_info", {})
    stream_url = video_info.get("stream_url", "")

    if not segments:
        logger.warning("没有分段内容，跳过截图")
        return {}

    if not check_ffmpeg():
        logger.warning("⚠️ 未检测到 ffmpeg，跳过视频截图。")
        logger.warning("   安装 ffmpeg 后即可自动截取视频画面。")
        logger.warning("   Ubuntu/Debian: sudo apt install ffmpeg")
        logger.warning("   macOS: brew install ffmpeg")
        return {}

    if not stream_url:
        logger.warning("⚠️ 无法获取视频流地址，跳过截图。某些视频可能需要登录。")
        return {}

    # 收集各小节的截图时间点
    timestamps = []
    for seg in segments:
        kt = seg.get("keyframe_time", seg.get("start_time", 0))
        if kt > 0:
            timestamps.append(kt)

    if not timestamps:
        logger.warning("没有有效的截图时间点")
        return {}

    logger.info(f"正在从视频中截取 {len(timestamps)} 个画面...")

    # 创建截图输出目录
    images_dir = os.path.join(OUTPUT_DIR, "images")
    os.makedirs(images_dir, exist_ok=True)

    # 批量提取帧
    image_paths = extract_frames_batch(stream_url, timestamps, images_dir)

    # 将截图路径关联回分段（按时间戳匹配）
    # 构建时间戳到图片路径的映射
    ts_to_image = {}
    for ts, img_path in zip(timestamps, image_paths):
        ts_to_image[ts] = img_path

    for seg in segments:
        kt = seg.get("keyframe_time", seg.get("start_time", 0))
        # 近似匹配（时间戳可能有微小差异）
        best_ts = None
        for ts in ts_to_image:
            if abs(ts - kt) < 0.5:
                best_ts = ts
                break
        if best_ts:
            seg["image_path"] = ts_to_image[best_ts]
            seg["image_time"] = best_ts

    success_count = sum(1 for s in segments if s.get("image_path"))
    logger.info(f"截图完成: {success_count}/{len(segments)} 个小节有配图")

    return {"segments": segments}


def generate_article_node(state: State) -> dict:
    """第四步：将所有内容整合为最终的图文HTML文章"""
    video_info = state.get("video_info", {})
    segments = state.get("segments", [])

    title = video_info.get("title", "B站视频图文版")
    bvid = video_info.get("bvid", "")
    cover_url = video_info.get("thumbnail_url", "")

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    output_path = os.path.join(OUTPUT_DIR, "article.html")

    logger.info(f"正在生成图文文章...")
    html = generate_article(
        title=title,
        bvid=bvid,
        cover_url=cover_url,
        segments=segments,
        output_path=output_path,
    )

    logger.info(f"文章已生成: {os.path.abspath(output_path)}")
    logger.info(f"文章长度: {len(html)} 字符")
    logger.info(
        f"配图段落: {sum(1 for s in segments if s.get('image_path'))}/{len(segments)}"
    )

    return {"article_html": html, "output_path": output_path}


# ========== 图构建 ==========


def create_article_flow():
    """创建并编译 LangGraph 图"""
    graph = StateGraph(State)

    # 添加节点
    graph.add_node("process_video", process_video_node)
    graph.add_node("format_text", format_text_node)
    graph.add_node("extract_media", extract_media_node)
    graph.add_node("generate_article", generate_article_node)

    # 线性连线
    graph.add_edge(START, "process_video")
    graph.add_edge("process_video", "format_text")
    graph.add_edge("format_text", "extract_media")
    graph.add_edge("extract_media", "generate_article")
    graph.add_edge("generate_article", END)

    return graph.compile()


# ========== 入口 ==========


def main():
    global OUTPUT_DIR

    parser = argparse.ArgumentParser(
        description="B站视频转图文 —— 将视频整理为带截图的完整阅读材料"
    )
    parser.add_argument("--url", type=str, help="B站视频链接或BV号", required=False)
    parser.add_argument(
        "--output",
        type=str,
        default=OUTPUT_DIR,
        help=f"输出目录（默认: {OUTPUT_DIR}）",
    )
    args = parser.parse_args()

    url = args.url
    if not url:
        url = input("请输入B站视频链接或BV号: ")

    OUTPUT_DIR = args.output

    logger.info(f"开始处理: {url}")
    if check_ffmpeg():
        logger.info("ffmpeg 已就绪，将自动截取视频画面")
    else:
        logger.info("未检测到 ffmpeg，将生成纯文字版本")

    graph = create_article_flow()
    result = graph.invoke(
        {
            "url": url,
            "video_info": {},
            "segments": [],
            "article_html": "",
            "output_path": "",
        }
    )

    output_path = result.get("output_path", os.path.join(OUTPUT_DIR, "article.html"))
    print("\n" + "=" * 60)
    print("✨ 图文文章生成完成！")
    print(f"📄 输出文件: {os.path.abspath(output_path)}")
    if os.path.exists(os.path.join(OUTPUT_DIR, "images")):
        image_count = len(os.listdir(os.path.join(OUTPUT_DIR, "images")))
        if image_count > 0:
            print(f"📸 截图数量: {image_count} 张（内嵌在HTML中）")
    print("=" * 60 + "\n")
    print("💡 提示：用浏览器打开 article.html 即可阅读。")
    print("   安装 ffmpeg 后可自动截取视频画面：sudo apt install ffmpeg\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
