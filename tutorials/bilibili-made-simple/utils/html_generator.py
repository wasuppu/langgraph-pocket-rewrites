"""
HTML 页面生成工具
根据视频信息和话题列表生成美观的HTML报告页面
使用 Tailwind CSS + Google Fonts 实现手写风格排版
"""


def html_generator(title: str, image_url: str, sections: list[dict]) -> str:
    """
    生成HTML页面

    参数:
        title: 页面主标题（视频标题）
        image_url: 封面图片URL
        sections: 话题列表，每项包含:
            {
                "title": str,       # 话题标题
                "bullets": [        # 问答列表
                    ("问题", "解答"),
                    ...
                ]
            }

    返回:
        完整的HTML字符串
    """
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>B站视频 · 5分钟速读</title>
  <link
    rel="stylesheet"
    href="https://unpkg.com/tailwindcss@2.2.19/dist/tailwind.min.css"
  />
  <link rel="preconnect" href="https://fonts.gstatic.com" />
  <link
    href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;700&display=swap"
    rel="stylesheet"
  />
  <style>
    body {{
      background-color: #f7fafc;
      font-family: 'Noto Sans SC', sans-serif;
    }}
    h1, h2 {{
      font-weight: 700;
      margin-bottom: 0.5rem;
    }}
    ul {{
      list-style-type: disc;
      margin-left: 1.5rem;
      margin-bottom: 1.5rem;
    }}
    li {{
      margin-bottom: 1rem;
    }}
    ol {{
      list-style-type: decimal;
      margin-left: 2rem;
      margin-top: 0.5rem;
    }}
    ol li {{
      margin-bottom: 0.2rem;
    }}
    .bullet-content ol {{
      margin-top: 0.3rem;
      margin-bottom: 0.3rem;
    }}
  </style>
</head>
<body class="min-h-screen flex items-center justify-center p-4">
  <div class="max-w-2xl w-full bg-white rounded-2xl shadow-lg p-6">
    <!-- 署名 -->
    <div class="mb-6 text-right text-gray-500 text-sm">
      由
      <a href="https://github.com/The-Pocket/Tutorial-Youtube-Made-Simple"
         class="underline hover:text-gray-700">
        Bilibili Made Simple
      </a>
      生成
    </div>

    <!-- 视频标题 -->
    <h1 class="text-4xl text-gray-800 mb-4">{title}</h1>

    <!-- 封面图 -->
    <img
      src="{image_url}"
      alt="视频封面"
      class="rounded-xl mb-6"
    />"""

    # 逐话题输出章节
    for section in sections:
        section_title = section.get("title", "")
        bullets = section.get("bullets", [])

        html += f"""
    <h2 class="text-2xl text-gray-800 mb-4">{section_title}</h2>
    <ul class="text-gray-600">"""

        for bold_text, normal_text in bullets:
            html += f"""
      <li>
        <strong>{bold_text}</strong><br />
        <div class="bullet-content">{normal_text}</div>
      </li>"""

        html += "\n    </ul>"

    html += """
  </div>
</body>
</html>"""

    return html


if __name__ == "__main__":
    sections_data = [
        {
            "title": "示例话题 1",
            "bullets": [
                ("什么是AI智能体？", "AI智能体就像是一个会思考的小助手，它可以自己做出决定。"),
                ("它们能做什么？", "它们可以帮助你搜索信息、写代码、甚至陪你聊天。"),
            ],
        },
        {
            "title": "示例话题 2",
            "bullets": [
                (
                    "为什么重要？",
                    "因为<ol><li><b>提高效率</b>：自动完成重复工作</li><li><b>减少错误</b>：比人工更精确</li></ol>",
                ),
            ],
        },
    ]
    html_content = html_generator("B站视频 · 5分钟速读", "https://picsum.photos/600/300", sections_data)
    with open("output.html", "w", encoding="utf-8") as f:
        f.write(html_content)
    print("测试HTML已生成: output.html")
