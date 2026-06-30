"""
DeepSeek LLM 调用工具
使用 langchain 的 init_chat_model 初始化 DeepSeek 模型
"""

import os
from langchain.chat_models import init_chat_model


def get_llm():
    """获取 DeepSeek LLM 实例"""
    return init_chat_model(
        "deepseek-v4-flash",
        api_key=os.environ["DEEPSEEK_API_KEY"],
        base_url="https://api.deepseek.com",
    )


def call_llm(prompt: str) -> str:
    """调用 DeepSeek LLM 并返回响应文本

    参数:
        prompt: 提示词文本

    返回:
        LLM 的响应文本
    """
    llm = get_llm()
    response = llm.invoke(prompt)
    return response.content


if __name__ == "__main__":
    test_prompt = "你好，请用一句话介绍你自己。"
    response = call_llm(test_prompt)
    print(f"测试结果: {response}")
