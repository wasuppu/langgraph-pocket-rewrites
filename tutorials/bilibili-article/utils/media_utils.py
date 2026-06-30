"""
视频帧提取工具
从视频流中截取指定时间点的画面作为截图

需要 ffmpeg 命令行工具（可选，没有则跳过截图）
"""

import os
import subprocess
import shutil
import base64


def check_ffmpeg() -> bool:
    """检查系统是否安装了ffmpeg"""
    return shutil.which("ffmpeg") is not None


def extract_frame_from_url(
    stream_url: str,
    timestamp: float,
    output_path: str,
    headers: dict = None,
) -> bool:
    """从远程视频流中提取指定时间点的一帧画面

    参数:
        stream_url: 视频流URL（B站直链）
        timestamp: 时间点（秒）
        output_path: 输出图片路径（.jpg）
        headers: 额外的HTTP请求头（如Referer）

    返回:
        是否成功提取
    """
    if not check_ffmpeg():
        return False

    cmd = ["ffmpeg", "-ss", str(timestamp)]

    # 添加自定义请求头
    if headers:
        header_str = "\r\n".join(f"{k}: {v}" for k, v in headers.items())
        cmd += ["-headers", header_str]

    cmd += [
        "-i", stream_url,
        "-frames:v", "1",
        "-q:v", "2",        # 高质量
        "-timeout", "15",    # 15秒超时（单位：微秒？实际是秒的话...）
        output_path,
        "-y",               # 覆盖已存在的文件
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,      # 30秒总超时
        )
        return os.path.exists(output_path) and os.path.getsize(output_path) > 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def extract_frames_batch(
    stream_url: str,
    timestamps: list[float],
    output_dir: str,
    prefix: str = "frame",
) -> list[str]:
    """批量从视频流中提取多个时间点的画面

    参数:
        stream_url: 视频流URL
        timestamps: 时间点列表（秒）
        output_dir: 输出目录
        prefix: 输出文件名前缀

    返回:
        成功提取的图片路径列表（只有成功提取的才包含在内）
    """
    os.makedirs(output_dir, exist_ok=True)

    headers = {
        "Referer": "https://www.bilibili.com/",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    }

    success_paths = []
    for i, ts in enumerate(timestamps):
        filename = f"{prefix}_{i+1:03d}.jpg"
        output_path = os.path.join(output_dir, filename)

        if extract_frame_from_url(stream_url, ts, output_path, headers):
            success_paths.append(output_path)
            print(f"  ✅ 截图 {i+1}/{len(timestamps)}: {ts:.1f}s → {filename}")
        else:
            print(f"  ⚠️ 截图 {i+1}/{len(timestamps)}: {ts:.1f}s 失败，跳过")

    return success_paths


def image_to_base64(image_path: str) -> str:
    """将图片文件编码为base64字符串（用于嵌入HTML）"""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


if __name__ == "__main__":
    print(f"ffmpeg 可用: {check_ffmpeg()}")
