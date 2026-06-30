"""
B站视频信息提取工具
获取视频标题、字幕（含时间戳）、章节分段、视频流地址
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
    """从B站URL中提取BV号

    支持格式:
    - https://www.bilibili.com/video/BV1xx411c7mD/
    - https://b23.tv/BV1xx411c7mD
    - BV1xx411c7mD（纯BV号）
    """
    pattern = r"(?:bilibili\.com/video/|b23\.tv/)(BV[0-9A-Za-z]{10})"
    match = re.search(pattern, url)
    if match:
        return match.group(1)
    if re.match(r"^BV[0-9A-Za-z]{10}$", url.strip()):
        return url.strip()
    return None


def _api_get(url: str) -> dict:
    """调用B站API并返回JSON数据"""
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    if data["code"] != 0:
        raise ValueError(f"B站API返回错误: code={data['code']}, message={data.get('message', '未知错误')}")
    return data["data"]


def _get_subtitle_list(bvid: str, cid: int) -> list[dict]:
    """获取视频的字幕元数据列表"""
    try:
        api_url = f"https://api.bilibili.com/x/player/v2?bvid={bvid}&cid={cid}"
        resp = requests.get(api_url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        if data["code"] != 0:
            return []
        return data.get("data", {}).get("subtitle", {}).get("subtitles", [])
    except Exception:
        return []


def _fetch_subtitle_content(subtitle_url: str) -> list[dict]:
    """获取字幕JSON内容，返回带时间戳的字幕条目列表

    返回格式: [{"from": 0.0, "to": 2.5, "content": "文本", "location": 2}, ...]
    """
    if subtitle_url.startswith("//"):
        subtitle_url = "https:" + subtitle_url
    elif not subtitle_url.startswith("http"):
        subtitle_url = "https:" + subtitle_url

    resp = requests.get(subtitle_url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_subtitles(url_or_bvid: str, cid: int = None) -> list[dict]:
    """获取视频的完整字幕列表（含时间戳）

    返回: [{"from": 0.0, "to": 2.5, "content": "文本"}, ...]
    如果视频没有字幕，返回空列表
    """
    bvid = extract_bvid(url_or_bvid)
    if not bvid:
        return []

    # 如果没有提供cid，先获取
    if cid is None:
        try:
            video_data = _api_get(f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}")
            cid = video_data.get("cid")
        except Exception:
            return []

    if not cid:
        return []

    subtitles_meta = _get_subtitle_list(bvid, cid)
    if not subtitles_meta:
        return []

    # 优先选择中文字幕
    chosen = None
    for sub in subtitles_meta:
        if sub.get("lan") in ("zh-Hans", "zh-CN", "ai-zh", "zh"):
            chosen = sub
            break
    if not chosen:
        chosen = subtitles_meta[0]

    subtitle_url = chosen.get("subtitle_url", "")
    if not subtitle_url:
        return []

    try:
        return _fetch_subtitle_content(subtitle_url)
    except Exception:
        return []


def get_chapters(bvid: str) -> list[dict]:
    """获取视频的章节/分段信息（如果UP主设置了的话）

    返回: [{"title": "章节标题", "start_time": 0, "end_time": 120}, ...]
    """
    try:
        data = _api_get(f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}")
        # B站的章节信息可能在 ugc_season 或者单独的 chapters 字段
        # 尝试多个可能的字段位置
        chapters = data.get("chapters") or data.get("sections") or []

        if not chapters:
            # 尝试从 ugc_season 获取
            ugc = data.get("ugc_season", {})
            chapters = ugc.get("sections", [])

        result = []
        for ch in chapters:
            result.append({
                "title": ch.get("title", ""),
                "start_time": ch.get("start_time", ch.get("from", 0)),
                "end_time": ch.get("end_time", ch.get("to", 0)),
            })
        return result
    except Exception:
        return []


def get_video_stream_url(bvid: str, cid: int) -> str | None:
    """获取视频的直接播放流URL（用于ffmpeg提取帧，无需下载整个视频）

    返回视频流的直接URL，如果获取失败返回None
    """
    try:
        # qn=16 表示360P，足够截图用；fnval=1 表示使用flv/mp4格式
        api_url = f"https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}&qn=16&fnval=1"
        data = _api_get(api_url)

        # 优先使用 durl（单个视频流），其次 dash（分离的音视频流）
        durl = data.get("durl")
        if durl and len(durl) > 0:
            return durl[0].get("url")

        dash = data.get("dash")
        if dash:
            video_streams = dash.get("video", [])
            if video_streams:
                # 选择最低质量的视频流
                video_streams.sort(key=lambda x: x.get("bandwidth", 0))
                return video_streams[0].get("baseUrl") or video_streams[0].get("base_url")

        return None
    except Exception:
        return None


def get_video_info(url: str) -> dict:
    """获取B站视频的完整信息

    参数:
        url: B站视频链接或BV号

    返回:
        dict: {
            "title": str,
            "bvid": str,
            "cid": int,
            "thumbnail_url": str,
            "duration": int,       # 视频时长（秒）
            "subtitles": list,     # 字幕条目列表（含时间戳）
            "chapters": list,      # 章节列表
            "stream_url": str,     # 视频流地址（用于截图）
            "description": str,    # 视频简介
        }
        如果出错，返回 {"error": str}
    """
    bvid = extract_bvid(url)
    if not bvid:
        return {"error": f"无法从URL中提取BV号: {url}"}

    try:
        # 1. 获取视频基本信息
        video_data = _api_get(f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}")

        title = video_data.get("title", "未知标题")
        cid = video_data.get("cid", 0)
        duration = video_data.get("duration", 0)

        # 封面图
        pic = video_data.get("pic", "")
        if pic.startswith("//"):
            pic = "https:" + pic
        elif not pic.startswith("http"):
            pic = "https:" + pic

        # 视频简介
        description = video_data.get("desc", "")

        # 2. 获取字幕
        subtitles = get_subtitles(bvid, cid)

        # 如果无CC字幕，尝试从页面HTML中获取简介作为后备
        if not subtitles:
            try:
                page_resp = requests.get(
                    f"https://www.bilibili.com/video/{bvid}",
                    headers=HEADERS,
                    timeout=15,
                )
                soup = BeautifulSoup(page_resp.text, "html.parser")
                meta_desc = soup.find("meta", {"name": "description"})
                if meta_desc and meta_desc.get("content"):
                    # 将简介包装为单个"字幕"条目
                    subtitles = [{"from": 0, "to": duration or 60, "content": meta_desc["content"]}]
            except Exception:
                pass

        # 3. 获取章节
        chapters = get_chapters(bvid)

        # 4. 获取视频流URL（用于后续截图）
        stream_url = None
        if cid:
            stream_url = get_video_stream_url(bvid, cid)

        return {
            "title": title,
            "bvid": bvid,
            "cid": cid,
            "thumbnail_url": pic,
            "duration": duration,
            "subtitles": subtitles,
            "chapters": chapters,
            "stream_url": stream_url,
            "description": description,
        }

    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    test_url = "https://www.bilibili.com/video/BV1GJ411x7h7/"
    info = get_video_info(test_url)
    print(f"标题: {info.get('title')}")
    print(f"BV号: {info.get('bvid')}")
    print(f"时长: {info.get('duration')}秒")
    print(f"字幕条数: {len(info.get('subtitles', []))}")
    print(f"章节数: {len(info.get('chapters', []))}")
    print(f"有视频流: {info.get('stream_url') is not None}")
    if info.get("subtitles"):
        sub = info["subtitles"]
        if sub:
            print(f"第一条字幕: [{sub[0].get('from')}s] {sub[0].get('content')}")
    if "error" in info:
        print(f"错误: {info['error']}")
