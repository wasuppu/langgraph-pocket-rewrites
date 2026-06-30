"""
网页爬取工具
使用 requests + BeautifulSoup 提取页面文本内容和所有链接
"""

import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse


def crawl_webpage(url: str, timeout: int = 15) -> tuple[str, list[str]]:
    """
    爬取网页，提取干净的文本内容和所有链接

    参数:
        url: 目标网页URL
        timeout: 请求超时时间（秒）

    返回:
        (文本内容, 链接列表)
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    resp = requests.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()

    # 自动检测编码
    if resp.encoding and resp.encoding.lower() in ("iso-8859-1", "latin-1"):
        content_type = resp.headers.get("Content-Type", "")
        match = re.search(r"charset=([\w-]+)", content_type)
        if match:
            resp.encoding = match.group(1)
        else:
            meta_match = re.search(
                rb'<meta[^>]*charset=["\']?([\w-]+)', resp.content[:2048], re.IGNORECASE
            )
            if meta_match:
                resp.encoding = meta_match.group(1).decode("ascii")
            else:
                resp.encoding = "utf-8"

    soup = BeautifulSoup(resp.text, "html.parser")

    # 移除不需要的元素
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "iframe"]):
        tag.decompose()

    # 提取文本
    text = soup.get_text(separator="\n", strip=True)

    # 清理多余空行
    text = re.sub(r"\n{3,}", "\n\n", text)

    # 提取所有链接
    links = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href and not href.startswith(("#", "javascript:", "mailto:", "tel:")):
            full_url = urljoin(url, href)
            parsed = urlparse(full_url)
            if parsed.scheme in ("http", "https"):
                clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
                if parsed.query:
                    clean_url += f"?{parsed.query}"
                links.append(clean_url)

    # 去重
    links = list(dict.fromkeys(links))

    return text, links


if __name__ == "__main__":
    test_url = "https://www.example.com"
    content, links = crawl_webpage(test_url)
    if content:
        print(f"内容长度: {len(content)} 字符")
        print(f"内容预览:\n{content[:500]}...")
    if links:
        print(f"\n发现 {len(links)} 个链接:")
        for link in links[:10]:
            print(f"  {link}")
