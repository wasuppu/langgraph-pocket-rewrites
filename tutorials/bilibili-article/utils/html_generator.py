"""
图文文章HTML生成器
将视频的分段文本和截图整合为可阅读的图文文章

参考: 知乎文章风格 - 清晰的排版、图文混排、适合阅读
"""

import os
import base64


def _image_to_data_uri(image_path: str) -> str:
    """将本地图片转为 data URI（用于内嵌HTML）"""
    if not image_path or not os.path.exists(image_path):
        return ""
    ext = os.path.splitext(image_path)[1].lower().lstrip(".")
    mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp"}.get(ext, "jpeg")
    with open(image_path, "rb") as f:
        data = base64.b64encode(f.read()).decode("utf-8")
    return f"data:image/{mime};base64,{data}"


def _format_time(seconds: float) -> str:
    """将秒数格式化为 mm:ss 格式"""
    m = int(seconds) // 60
    s = int(seconds) % 60
    return f"{m:02d}:{s:02d}"


def generate_article(
    title: str,
    bvid: str,
    cover_url: str,
    segments: list[dict],
    output_path: str = "article.html",
) -> str:
    """生成完整的图文文章HTML

    参数:
        title: 文章标题（视频标题）
        bvid: B站BV号
        cover_url: 封面图URL
        segments: 分段列表，每项包含:
            {
                "heading": str,          # 分段小标题
                "start_time": float,     # 起始时间（秒）
                "end_time": float,       # 结束时间（秒）
                "text": str,             # 格式化后的正文
                "image_path": str,       # 截图本地路径（可为空）
                "image_time": float,     # 截图对应的视频时间
            }
        output_path: 输出HTML文件路径

    返回:
        完整的HTML字符串
    """
    # 构建分段HTML
    sections_html = ""
    for i, seg in enumerate(segments):
        heading = seg.get("heading", "")
        text = seg.get("text", "")
        start_time = seg.get("start_time", 0)
        image_path = seg.get("image_path", "")
        image_time = seg.get("image_time", start_time)

        # 时间戳标签
        time_label = _format_time(start_time)
        time_link = f"https://www.bilibili.com/video/{bvid}?t={int(start_time)}"

        # 截图（如果有的话）
        image_html = ""
        if image_path:
            data_uri = _image_to_data_uri(image_path)
            if data_uri:
                image_time_str = _format_time(image_time)
                image_html = f"""
    <figure class="segment-image">
      <img src="{data_uri}" alt="视频截图 - {heading or time_label}" loading="lazy" />
      <figcaption>📸 视频画面 · {image_time_str}</figcaption>
    </figure>"""

        # 分段HTML
        heading_html = f'    <h2 class="section-heading">{heading}</h2>' if heading else ""
        sections_html += f"""
  <section class="article-section">
    <div class="section-meta">
      <a href="{time_link}" class="time-link" title="跳转到视频对应位置">▶ {time_label}</a>
    </div>
{heading_html}
    <div class="section-text">
{text}
    </div>
{image_html}
  </section>"""

    # 构建完整HTML
    cover_html = ""
    if cover_url and cover_url.startswith("http"):
        cover_html = f"""
    <img src="{cover_url}" alt="视频封面" class="cover-image" />"""

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title} - B站视频图文版</title>
  <style>
    :root {{
      --text-color: #1a1a1a;
      --bg-color: #fafafa;
      --accent: #00a1d6;
      --muted: #888;
      --border: #e5e5e5;
      --card-bg: #fff;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Helvetica Neue", sans-serif;
      background-color: var(--bg-color);
      color: var(--text-color);
      line-height: 1.8;
    }}
    .article-container {{
      max-width: 800px;
      margin: 0 auto;
      padding: 2rem 1.5rem;
    }}

    /* 头部 */
    .article-header {{
      margin-bottom: 2.5rem;
      padding-bottom: 2rem;
      border-bottom: 2px solid var(--border);
    }}
    .article-header h1 {{
      font-size: 2rem;
      font-weight: 700;
      line-height: 1.4;
      margin-bottom: 0.75rem;
    }}
    .article-header .meta {{
      color: var(--muted);
      font-size: 0.9rem;
    }}
    .article-header .meta a {{
      color: var(--accent);
      text-decoration: none;
    }}
    .cover-image {{
      width: 100%;
      border-radius: 12px;
      margin-top: 1rem;
      border: 1px solid var(--border);
    }}

    /* 分段 */
    .article-section {{
      background: var(--card-bg);
      border-radius: 10px;
      padding: 1.5rem 2rem;
      margin-bottom: 1.5rem;
      border: 1px solid var(--border);
      box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }}
    .section-meta {{
      margin-bottom: 0.5rem;
    }}
    .time-link {{
      display: inline-block;
      color: var(--accent);
      text-decoration: none;
      font-size: 0.85rem;
      font-weight: 500;
      padding: 2px 8px;
      border-radius: 4px;
      background: #e8f7fc;
      transition: background 0.2s;
    }}
    .time-link:hover {{
      background: #c8edf8;
    }}
    .section-heading {{
      font-size: 1.3rem;
      font-weight: 700;
      margin: 0.75rem 0 0.5rem;
      color: #222;
    }}
    .section-text {{
      font-size: 1.05rem;
      line-height: 2;
      white-space: pre-wrap;
    }}
    .section-text p {{
      margin-bottom: 0.75rem;
    }}

    /* 截图 */
    .segment-image {{
      margin-top: 1rem;
      text-align: center;
    }}
    .segment-image img {{
      max-width: 100%;
      border-radius: 8px;
      border: 1px solid var(--border);
    }}
    .segment-image figcaption {{
      margin-top: 0.35rem;
      font-size: 0.85rem;
      color: var(--muted);
    }}

    /* 响应式 */
    @media (max-width: 600px) {{
      .article-container {{ padding: 1rem; }}
      .article-header h1 {{ font-size: 1.5rem; }}
      .article-section {{ padding: 1rem 1.25rem; }}
      .section-text {{ font-size: 1rem; }}
    }}
  </style>
</head>
<body>
<div class="article-container">
  <header class="article-header">
    <h1>{title}</h1>
    <div class="meta">
      来源：<a href="https://www.bilibili.com/video/{bvid}" target="_blank">B站视频 BV{bvid}</a>
    </div>{cover_html}
  </header>

  <main class="article-content">
{sections_html}
  </main>

  <footer style="text-align:center;padding:2rem 0;color:var(--muted);font-size:0.85rem;">
    <p>本文由 <strong>Bilibili Article</strong> 自动生成 · 原文请见 <a href="https://www.bilibili.com/video/{bvid}" style="color:var(--accent);">B站视频</a></p>
  </footer>
</div>
</body>
</html>"""

    # 写入文件
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)

    return html


if __name__ == "__main__":
    # 测试
    test_segments = [
        {
            "heading": "第一节：什么是NES模拟器",
            "start_time": 0,
            "end_time": 120,
            "text": "NES模拟器是一种软件，它可以让你在电脑上运行任天堂的游戏。\n\n简单来说，它就像是一个翻译官，把游戏卡带里的指令翻译成电脑能理解的指令。",
            "image_path": "",
            "image_time": 60,
        },
        {
            "heading": "第二节：总线的作用",
            "start_time": 120,
            "end_time": 300,
            "text": "总线是CPU与各个组件通信的通道。在NES中，总线连接了CPU、PPU（图像处理器）和APU（音频处理器）。\n\n理解总线是编写模拟器的第一步。",
            "image_path": "",
            "image_time": 180,
        },
    ]
    html = generate_article(
        title="从零开始编写NES模拟器：第3课",
        bvid="BV1GJ411x7h7",
        cover_url="",
        segments=test_segments,
        output_path="/tmp/test_article.html",
    )
    print(f"测试文章已生成: /tmp/test_article.html")
    print(f"HTML长度: {len(html)} 字符")
