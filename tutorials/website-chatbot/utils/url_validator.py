from urllib.parse import urlparse

def is_basic_valid_url(url):
    """检查URL是否基本有效（有正确的协议和域名），不做域名限制。"""
    parsed = urlparse(url)
    return parsed.scheme in ('http', 'https') and bool(parsed.netloc)

def is_valid_url(url, allowed_prefixes_or_domains):
    """根据允许的前缀或域名列表，检查URL是否有效。"""
    parsed = urlparse(url)
    
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        return False
    
    url_lower = url.lower()
    domain = parsed.netloc.lower()
    
    # 如果域名包含端口号则去除
    if ':' in domain:
        domain = domain.split(':')[0]
    
    for allowed in allowed_prefixes_or_domains:
        allowed_lower = allowed.lower()
        
        # 检查是否为URL前缀匹配（含协议或路径）
        if allowed_lower.startswith(('http://', 'https://')) or '/' in allowed_lower:
            # URL前缀匹配
            if url_lower.startswith(allowed_lower):
                return True
        else:
            # 基于域名的匹配（传统模式）
            if domain == allowed_lower or domain.endswith('.' + allowed_lower):
                return True
    
    return False

def filter_valid_urls(urls, allowed_prefixes_or_domains):
    """根据允许的前缀或域名列表过滤URL。
    
    如果 allowed_prefixes_or_domains 为空，则只过滤掉格式无效的URL（不做域名过滤）。
    """
    if not allowed_prefixes_or_domains:
        # 未指定域名时，只过滤掉格式无效的URL（格式错误、非http/https）
        return [url for url in urls if is_basic_valid_url(url)]
    
    return [url for url in urls if is_valid_url(url, allowed_prefixes_or_domains)]

if __name__ == "__main__":
    test_urls = [
        "https://github.com/The-Pocket/PocketFlow",
        "https://github.com/The-Pocket/PocketFlow/blob/main/tests/test_async_batch_flow.py", 
        "https://github.com/The-Pocket",
        "https://github.com/other-repo",
        "https://docs.example.com/api/v1",
        "https://docs.example.com/guide",
        "https://help.example.com/faq",
        "https://example.com/blog",
        "invalid-url"
    ]
    
    print("=== 测试 URL 前缀匹配 ===")
    allowed_prefixes = ["https://github.com/The-Pocket", "https://docs.example.com/"]
    
    for url in test_urls:
        valid = is_valid_url(url, allowed_prefixes)
        print(f"{url}: {'✓' if valid else '✗'}")
    
    print(f"\nFiltered URLs: {filter_valid_urls(test_urls, allowed_prefixes)}")
    
    print("\n=== Testing domain matching ===")
    allowed_domains = ["github.com", "docs.example.com"]
    
    for url in test_urls:
        valid = is_valid_url(url, allowed_domains)
        print(f"{url}: {'✓' if valid else '✗'}")
    
    print(f"\nFiltered URLs: {filter_valid_urls(test_urls, allowed_domains)}") 