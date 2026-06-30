import os
import fnmatch
import pathspec


def crawl_local_files(
    directory,
    include_patterns=None,
    exclude_patterns=None,
    max_file_size=None,
    use_relative_paths=True,
):
    """
    以与 crawl_github_files 相同的接口，扫描本地目录中的文件。

    参数:
        directory (str): 本地目录路径
        include_patterns (set): 要包含的文件模式（例如 {"*.py", "*.js"}）
        exclude_patterns (set): 要排除的文件模式（例如 {"tests/*"}）
        max_file_size (int): 最大文件大小（字节）
        use_relative_paths (bool): 是否使用相对于目录的路径

    返回:
        dict: {"files": {文件路径: 文件内容}}
    """
    if not os.path.isdir(directory):
        raise ValueError(f"Directory does not exist: {directory}")

    files_dict = {}

    # --- 加载 .gitignore ---
    gitignore_path = os.path.join(directory, ".gitignore")
    gitignore_spec = None
    if os.path.exists(gitignore_path):
        try:
            with open(gitignore_path, "r", encoding="utf-8-sig") as f:
                gitignore_patterns = f.readlines()
            gitignore_spec = pathspec.PathSpec.from_lines("gitwildmatch", gitignore_patterns)
            print(f"已加载 .gitignore 规则: {gitignore_path}")
        except Exception as e:
            print(f"警告: 无法读取或解析 .gitignore 文件 {gitignore_path}: {e}")

    all_files = []
    for root, dirs, files in os.walk(directory):
        # 使用 .gitignore 和 exclude_patterns 提前过滤目录
        excluded_dirs = set()
        for d in dirs:
            dirpath_rel = os.path.relpath(os.path.join(root, d), directory)

            if gitignore_spec and gitignore_spec.match_file(dirpath_rel):
                excluded_dirs.add(d)
                continue

            if exclude_patterns:
                for pattern in exclude_patterns:
                    if fnmatch.fnmatch(dirpath_rel, pattern) or fnmatch.fnmatch(d, pattern):
                        excluded_dirs.add(d)
                        break

        for d in dirs.copy():
            if d in excluded_dirs:
                dirs.remove(d)

        for filename in files:
            filepath = os.path.join(root, filename)
            all_files.append(filepath)

    total_files = len(all_files)
    processed_files = 0

    for filepath in all_files:
        relpath = os.path.relpath(filepath, directory) if use_relative_paths else filepath

        # --- 排除检查 ---
        excluded = False
        if gitignore_spec and gitignore_spec.match_file(relpath):
            excluded = True

        if not excluded and exclude_patterns:
            for pattern in exclude_patterns:
                if fnmatch.fnmatch(relpath, pattern):
                    excluded = True
                    break

        included = False
        if include_patterns:
            for pattern in include_patterns:
                if fnmatch.fnmatch(relpath, pattern):
                    included = True
                    break
        else:
            included = True

        processed_files += 1  # 无论是否被过滤，都递增处理计数

        status = "已处理"
        if not included or excluded:
            status = "跳过（被排除规则过滤）"
            # 打印因排除规则跳过的文件进度
            if total_files > 0:
                percentage = (processed_files / total_files) * 100
                rounded_percentage = int(percentage)
                print(f"\033[92mProgress: {processed_files}/{total_files} ({rounded_percentage}%) {relpath} [{status}]\033[0m")
            continue  # 跳过不符合包含/排除条件的文件

        # 检查文件大小限制
        if max_file_size and os.path.getsize(filepath) > max_file_size:
            status = "跳过（超出大小限制）"
            # 打印因大小限制跳过的文件进度
            if total_files > 0:
                percentage = (processed_files / total_files) * 100
                rounded_percentage = int(percentage)
                print(f"\033[92mProgress: {processed_files}/{total_files} ({rounded_percentage}%) {relpath} [{status}]\033[0m")
            continue  # 跳过大文件

        # --- 正在处理文件 ---        
        try:
            with open(filepath, "r", encoding="utf-8-sig") as f:
                content = f.read()
            files_dict[relpath] = content
        except Exception as e:
            print(f"Warning: Could not read file {filepath}: {e}")
            status = "跳过（读取错误）"

        # --- 打印已处理或出错文件的进度 ---
        if total_files > 0:
            percentage = (processed_files / total_files) * 100
            rounded_percentage = int(percentage)
            print(f"\033[92mProgress: {processed_files}/{total_files} ({rounded_percentage}%) {relpath} [{status}]\033[0m")

    return {"files": files_dict}


if __name__ == "__main__":
    print("--- 正在扫描上级目录 ('..') ---")
    files_data = crawl_local_files(
        "..",
        exclude_patterns={
            "*.pyc",
            "__pycache__/*",
            ".venv/*",
            ".git/*",
            "docs/*",
            "output/*",
        },
    )
    print(f"找到 {len(files_data['files'])} 个文件:")
    for path in files_data["files"]:
        print(f"  {path}")