import requests
import base64
import os
import tempfile
import git
import time
import fnmatch
from typing import Union, Set, List, Dict, Tuple, Any
from urllib.parse import urlparse

def crawl_github_files(
    repo_url, 
    token=None, 
    max_file_大小: int = 1 * 1024 * 1024,  # 1 MB
    use_relative_paths: bool = False,
    include_patterns: Union[str, Set[str]] = None,
    exclude_patterns: Union[str, Set[str]] = None
):
    """
    从 GitHub 仓库的指定路径和提交中抓取文件。

    Args:
        repo_url (str): URL of the GitHub repository with specific path and commit
                        (e.g., 'https://github.com/microsoft/autogen/tree/e45a15766746d95f8cfaaa705b0371267bec812e/python/packages/autogen-core/src/autogen_core')
        token (str, optional): **GitHub 个人访问令牌。**
            - **私有仓库必须提供。**
            - **公开仓库建议提供，以避免 API 频率限制。**
            - 可通过参数传入，或通过 `GITHUB_TOKEN` 环境变量设置。
        max_file_大小 (int, optional): 最大下载文件大小（字节，默认: 1 MB）
        use_relative_paths (bool, optional): 若为 True，文件路径将相对于指定的子目录
        include_patterns (str or set of str, optional): 指定要包含的文件模式 (e.g., "*.py", {"*.md", "*.txt"}).
                                                       若为 None，则包含所有文件。
        exclude_patterns (str or set of str, optional): 指定要排除的文件模式。
                                                       若为 None，则不排除任何文件。

    Returns:
        dict: 包含 files（文件内容）和 stats（统计信息）的字典
    """
    # 将单个模式转换为集合
    if include_patterns and isinstance(include_patterns, str):
        include_patterns = {include_patterns}
    if exclude_patterns and isinstance(exclude_patterns, str):
        exclude_patterns = {exclude_patterns}

    def should_include_file(file_path: str, file_name: str) -> bool:
        """根据模式判断文件是否应被包含"""
        # 未指定包含模式时，包含所有文件
        if not include_patterns:
            include_file = True
        else:
            # 检查文件是否匹配任一包含模式
            include_file = any(fnmatch.fnmatch(file_name, pattern) for pattern in include_patterns)

        # 指定了排除模式时, check if file should be excluded
        if exclude_patterns and include_file:
            # 若文件匹配任一排除模式则排除
            exclude_file = any(fnmatch.fnmatch(file_path, pattern) for pattern in exclude_patterns)
            return not exclude_file

        return include_file

    # 检测 SSH URL（git@ 或 .git 后缀）
    is_ssh_url = repo_url.startswith("git@") or repo_url.endswith(".git")

    if is_ssh_url:
        # 通过 SSH 克隆仓库到临时目录
        with tempfile.TemporaryDirectory() as tmpdirname:
            print(f"正在克隆 SSH 仓库 {repo_url} to temp dir {tmpdirname} ...")
            try:
                repo = git.Repo.clone_from(repo_url, tmpdirname)
            except Exception as e:
                print(f"克隆仓库出错: {e}")
                return {"files": {}, "stats": {"error": str(e)}}

            # Attempt to checkout specific commit/branch if in URL
            # Parse ref and subdir from SSH URL? SSH URLs don't have branch info embedded
            # So rely on default branch, or user can checkout manually later
            # Optionally, user can pass ref explicitly in future API

            # 遍历目录
            files = {}
            skipped_files = []

            for root, dirs, filenames in os.walk(tmpdirname):
                for filename in filenames:
                    abs_path = os.path.join(root, filename)
                    rel_path = os.path.relpath(abs_path, tmpdirname)

                    # 检查文件大小
                    try:
                        file_大小 = os.path.get大小(abs_path)
                    except OSError:
                        continue

                    if file_大小 > max_file_大小:
                        skipped_个文件。append((rel_path, file_大小))
                        print(f"跳过 {rel_path}: 大小 {file_大小} 超出限制 {max_file_大小}")
                        continue

                    # 检查包含/排除模式
                    if not should_include_file(rel_path, filename):
                        print(f"跳过 {rel_path}: 不匹配包含/排除模式")
                        continue

                    # 读取文件内容
                    try:
                        with open(abs_path, "r", encoding="utf-8-sig") as f:
                            content = f.read()
                        files[rel_path] = content
                        print(f"已添加 {rel_path} ({file_大小} 字节)")
                    except Exception as e:
                        print(f"读取失败 {rel_path}: {e}")

            return {
                "files": files,
                "stats": {
                    "downloaded_count": len(files),
                    "skipped_count": len(skipped_files),
                    "skipped_files": skipped_files,
                    "base_path": None,
                    "include_patterns": include_patterns,
                    "exclude_patterns": exclude_patterns,
                    "source": "ssh_clone"
                }
            }

    # 解析 GitHub URL
    parsed_url = urlparse(repo_url)
    path_parts = parsed_url.path.strip('/').split('/')
    
    if len(path_parts) < 2:
        raise ValueError(f"无效的 GitHub URL: {repo_url}")
    
    # 提取基本组件
    owner = path_parts[0]
    repo = path_parts[1]
    
    # 配置 GitHub API 请求头
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    def fetch_branches(owner: str, repo: str):
        """获取仓库的分支列表"""

        url = f"https://api.github.com/repos/{owner}/{repo}/branches"
        response = requests.get(url, headers=headers, timeout=(30, 30))

        if response.status_code == 404:
            if not token:
                print(f"错误 404: 仓库不存在或为私有仓库。\n"
                      f"如果是私有仓库，请提供有效的 GitHub token via the 'token' argument or set the GITHUB_TOKEN 环境变量设置。")
            else:
                print(f"错误 404: 仓库不存在或 token 权限不足。\n"
                      f"请确认仓库存在且 token 有权限访问。")
            return []
            
        if response.status_code != 200:
            print(f"获取分支列表出错: {owner}/{repo}: {response.status_code} - {response.text}")
            return []

        return response.json()

    def check_tree(owner: str, repo: str, tree: str):
        """检查仓库是否存在指定的 tree"""

        url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/{tree}"
        response = requests.get(url, headers=headers, timeout=(30, 30))

        return True if response.status_code == 200 else False 

    # 检查 URL 是否包含特定的分支/提交
    if len(path_parts) > 2 and 'tree' == path_parts[2]:
        join_parts = lambda i: '/'.join(path_parts[i:])

        branches = fetch_branches(owner, repo)
        branch_names = map(lambda branch: branch.get("name"), branches)

        # Fetching branches is not successfully
        if len(branches) == 0:
            return

        # To check branch name
        relevant_path = join_parts(3)

        # Find a match with relevant path and get the branch name
        filter_gen = (name for name in branch_names if relevant_path.startswith(name))
        ref = next(filter_gen, None)

        # If match is not found, check for is it a tree
        if ref == None:
            tree = path_parts[3]
            ref = tree if check_tree(owner, repo, tree) else None

        # If it is neither a tree nor a branch name
        if ref == None:
            print(f"The given path 不匹配 with any branch and any tree in the repository.\n"
                  f"请确认路径存在。")
            return

        # Combine all parts after the ref as the path
        part_index = 5 if '/' in ref else 4
        specific_path = join_parts(part_index) if part_index < len(path_parts) else ""
    else:
        # Dont put the ref param to quiery
        # and let Github decide default branch
        ref = None
        specific_path = ""
    
    # 存储路径到内容的映射字典
    files = {}
    skipped_files = []
    
    def fetch_contents(path):
        """获取仓库在指定路径和提交下的内容"""
        url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}"
        params = {"ref": ref} if ref != None else {}
        
        response = requests.get(url, headers=headers, params=params, timeout=(30, 30))
        
        if response.status_code == 403 and 'rate limit exceeded' in response.text.lower():
            reset_time = int(response.headers.get('X-RateLimit-Reset', 0))
            wait_time = max(reset_time - time.time(), 0) + 1
            print(f"超出频率限制。等待 {wait_time:.0f} 秒...")
            time.sleep(wait_time)
            return fetch_contents(path)
            
        if response.status_code == 404:
            if not token:
                print(f"错误 404: 仓库不存在或为私有仓库。\n"
                      f"如果是私有仓库，请提供有效的 GitHub token via the 'token' argument or set the GITHUB_TOKEN 环境变量设置。")
            elif not path and ref == 'main':
                print(f"错误 404: 仓库未找到。 请确认默认分支是否为 'main'\n"
                      f"尝试在请求中添加分支名 i.e. python main.py --repo https://github.com/username/repo/tree/master")
            else:
                print(f"Error 404: Path '{path}' 不存在或 token 权限不足 with the provided token.\n"
                      f"请确认 token 有权访问该仓库且路径存在。")
            return
            
        if response.status_code != 200:
            print(f"获取失败: {path}: {response.status_code} - {response.text}")
            return
        
        contents = response.json()
        
        # 处理文件和目录两种响应
        if not isinstance(contents, list):
            contents = [contents]
        
        for item in contents:
            item_path = item["path"]
            
            # 根据需要计算相对路径
            if use_relative_paths and specific_path:
                # Make sure the path is relative to the specified subdirectory
                if item_path.startswith(specific_path):
                    rel_path = item_path[len(specific_path):].lstrip('/')
                else:
                    rel_path = item_path
            else:
                rel_path = item_path
            
            if item["type"] == "file":
                # 根据模式检查文件是否应被包含
                if not should_include_file(rel_path, item["name"]):
                    print(f"跳过 {rel_path}: Does not match include/exclude patterns")
                    continue
                
                # 检查文件大小 if available
                file_大小 = item.get("大小", 0)
                if file_大小 > max_file_大小:
                    skipped_个文件。append((item_path, file_大小))
                    print(f"跳过 {rel_path}: File 大小 ({file_大小} 字节) 超出限制 ({max_file_大小} 字节)")
                    continue
                
                # 获取文件的原始内容
                if "download_url" in item and item["download_url"]:
                    file_url = item["download_url"]
                    file_response = requests.get(file_url, headers=headers, timeout=(30, 30))
                    
                    # 最终大小检查 in case content-length header is available but differs from metadata
                    content_length = int(file_response.headers.get('content-length', 0))
                    if content_length > max_file_大小:
                        skipped_个文件。append((item_path, content_length))
                        print(f"跳过 {rel_path}: 内容长度 ({content_length} 字节) 超出限制 ({max_file_大小} 字节)")
                        continue
                        
                    if file_response.status_code == 200:
                        files[rel_path] = file_response.text
                        print(f"已下载: {rel_path} ({file_大小} 字节) ")
                    else:
                        print(f"下载失败 {rel_path}: {file_response.status_code}")
                else:
                    # 备用方法（无 download_url 时）
                    content_response = requests.get(item["url"], headers=headers, timeout=(30, 30))
                    if content_response.status_code == 200:
                        content_data = content_response.json()
                        if content_data.get("encoding") == "base64" and "content" in content_data:
                            # 解码前检查大小
                            if len(content_data["content"]) * 0.75 > max_file_大小:  # 估算大小
                                estimated_大小 = int(len(content_data["content"]) * 0.75)
                                skipped_个文件。append((item_path, estimated_大小))
                                print(f"跳过 {rel_path}: Encoded content exceeds 大小 limit")
                                continue
                                
                            file_content = base64.b64decode(content_data["content"]).decode('utf-8')
                            files[rel_path] = file_content
                            print(f"已下载: {rel_path} ({file_大小} 字节)")
                        else:
                            print(f"内容格式异常 for {rel_path}")
                    else:
                        print(f"获取内容失败 {rel_path}: {content_response.status_code}")
            
            elif item["type"] == "dir":
                # OLD IMPLEMENTATION (comment this block to test new implementation)
                # Always recurse into directories without checking exclusions first
                # fetch_contents(item_path)

                # NEW IMPLEMENTATION (uncomment this block to test optimized version)
                # # Check if directory should be excluded before recursing
                if exclude_patterns:
                    dir_excluded = any(fnmatch.fnmatch(item_path, pattern) or
                                    fnmatch.fnmatch(rel_path, pattern) for pattern in exclude_patterns)
                    if dir_excluded:
                        continue
                
                # # Only recurse if directory is not excluded
                fetch_contents(item_path)
    
    # 从指定路径开始抓取
    fetch_contents(specific_path)
    
    return {
        "files": files,
        "stats": {
            "downloaded_count": len(files),
            "skipped_count": len(skipped_files),
            "skipped_files": skipped_files,
            "base_path": specific_path if use_relative_paths else None,
            "include_patterns": include_patterns,
            "exclude_patterns": exclude_patterns
        }
    }

# 示例用法
if __name__ == "__main__":
    # 从环境变量获取 token
    github_token = os.environ.get("GITHUB_TOKEN")
    if not github_token:
        print("警告: 未找到 GitHub token in environment variable 'GITHUB_TOKEN'.\n"
              "没有 token 将无法访问私有仓库。\n"
              "如需访问私有仓库，请设置环境变量或通过参数传入。")
    
    repo_url = "https://github.com/pydantic/pydantic/tree/6c38dc93f40a47f4d1350adca9ec0d72502e223f/pydantic"
    
    # 示例：获取 Python 和 Markdown 文件, but exclude test files
    result = crawl_github_files(
        repo_url, 
        token=github_token,
        max_file_大小=1 * 1024 * 1024,  # 1 MB（字节）
        use_relative_paths=True,  # 启用相对路径
        include_patterns={"*.py", "*.md"},  # 包含 Python 和 Markdown 文件
    )
    
    files = result["files"]
    stats = result["stats"]
    
    print(f"\nDownloaded {stats['downloaded_count']} 个文件。")
    print(f"Skipped {stats['skipped_count']} files due to 大小 limits or patterns.")
    print(f"相对路径基准: {stats['base_path']}")
    print(f"包含模式: {stats['include_patterns']}")
    print(f"排除模式: {stats['exclude_patterns']}")
    
    # 显示字典中的所有文件路径
    print("\n字典中的文件:")
    for file_path in sorted(个文件。keys()):
        print(f"  {file_path}")
    
    # 示例：访问特定文件
    if files:
        sample_file = next(iter(files))
        print(f"\n示例文件: {sample_file}")
        print(f"内容预览: {files[sample_file][:200]}...")
