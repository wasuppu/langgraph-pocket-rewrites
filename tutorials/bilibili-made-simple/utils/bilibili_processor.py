"""
B站视频信息提取工具
从Bilibili URL获取视频标题、字幕（CC字幕）和封面图
"""

import re
import json
import requests
from bs4 import BeautifulSoup

# B站API需要这些请求头
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bilibili.com/",
}


def extract_bvid(url: str) -> str | None:
    """从B站URL中提取BV号"""
    # 匹配 bilibili.com/video/BVxxx 格式
    pattern = r"(?:bilibili\.com/video/|b23\.tv/)(BV[0-9A-Za-z]{10})"
    match = re.search(pattern, url)
    if match:
        return match.group(1)
    # 如果直接传入BV号
    if re.match(r"^BV[0-9A-Za-z]{10}$", url.strip()):
        return url.strip()
    return None


def _get_video_info_from_api(bvid: str) -> dict:
    """通过B站API获取视频基本信息（标题、cid、封面）"""
    api_url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
    resp = requests.get(api_url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    if data["code"] != 0:
        raise ValueError(f"B站API返回错误: code={data['code']}, message={data.get('message', '未知错误')}")
    return data["data"]


def _get_subtitle_list(bvid: str, cid: int) -> list[dict]:
    """获取视频的字幕列表"""
    api_url = f"https://api.bilibili.com/x/player/v2?bvid={bvid}&cid={cid}"
    resp = requests.get(api_url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    if data["code"] != 0:
        return []
    return data.get("data", {}).get("subtitle", {}).get("subtitles", [])


def _fetch_subtitle_content(subtitle_url: str) -> str:
    """获取字幕JSON文件内容并拼接为纯文本"""
    # B站返回的字幕URL可能是相对路径
    if subtitle_url.startswith("//"):
        subtitle_url = "https:" + subtitle_url
    elif not subtitle_url.startswith("http"):
        subtitle_url = "https:" + subtitle_url

    resp = requests.get(subtitle_url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    subtitle_data = resp.json()

    # 字幕格式: [{"from": 0.0, "to": 5.0, "content": "文本", "location": 2}, ...]
    lines = []
    for item in subtitle_data:
        content = item.get("content", "").strip()
        if content:
            lines.append(content)
    return " ".join(lines)


def get_video_info(url: str) -> dict:
    """
    获取B站视频的完整信息

    参数:
        url: B站视频链接或BV号

    返回:
        dict: {"title": str, "transcript": str, "thumbnail_url": str, "bvid": str}
        如果出错，返回 {"error": str}
    """
    bvid = extract_bvid(url)
    if not bvid:
        return {"error": f"无法从URL中提取BV号: {url}"}

    try:
        # 1. 获取视频基本信息
        video_data = _get_video_info_from_api(bvid)

        title = video_data.get("title", "未知标题")
        cid = video_data.get("cid")
        # B站封面图（去掉协议头，统一使用https）
        pic = video_data.get("pic", "")
        if pic.startswith("//"):
            pic = "https:" + pic
        elif not pic.startswith("http"):
            pic = "https:" + pic

        # 2. 获取字幕
        transcript = ""
        if cid:
            subtitles = _get_subtitle_list(bvid, cid)
            if subtitles:
                # 优先选择中文字幕（zh-Hans），否则用第一个
                chosen = None
                for sub in subtitles:
                    if sub.get("lan") in ("zh-Hans", "zh-CN", "ai-zh", "zh"):
                        chosen = sub
                        break
                if not chosen:
                    chosen = subtitles[0]

                subtitle_url = chosen.get("subtitle_url", "")
                if subtitle_url:
                    transcript = _fetch_subtitle_content(subtitle_url)

        # 3. 如果无字幕，尝试从页面HTML中获取简介作为后备
        if not transcript:
            try:
                page_resp = requests.get(
                    f"https://www.bilibili.com/video/{bvid}",
                    headers=HEADERS,
                    timeout=15,
                )
                soup = BeautifulSoup(page_resp.text, "html.parser")
                meta_desc = soup.find("meta", {"name": "description"})
                if meta_desc and meta_desc.get("content"):
                    transcript = meta_desc["content"]
            except Exception:
                pass

        return {
            "title": title,
            "transcript": transcript,
            "thumbnail_url": pic,
            "bvid": bvid,
        }

    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    # 测试：使用一个公开的B站视频
    test_url = "https://www.bilibili.com/video/BV1GJ411x7h7/"
    result = get_video_info(test_url)
    print(f"标题: {result.get('title')}")
    print(f"字幕长度: {len(result.get('transcript', ''))}")
    print(f"字幕前200字: {result.get('transcript', '')[:200]}...")
    print(f"封面: {result.get('thumbnail_url')}")
    print(f"BV号: {result.get('bvid')}")
    if "error" in result:
        print(f"错误: {result['error']}")
