import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")


class LLMConfigError(RuntimeError):
    pass


def get_llm_config() -> dict:
    api_key = os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL")
    model = os.getenv("LLM_MODEL") or os.getenv("OPENAI_MODEL")

    if not api_key:
        raise LLMConfigError("缺少 LLM_API_KEY 或 OPENAI_API_KEY")

    if not model:
        raise LLMConfigError("缺少 LLM_MODEL 或 OPENAI_MODEL")

    return {
        "api_key": api_key,
        "base_url": base_url,
        "model": model,
    }


def is_llm_configured() -> bool:
    try:
        get_llm_config()
    except LLMConfigError:
        return False
    return True


def call_llm(system_prompt: str, user_prompt: str) -> str:
    config = get_llm_config()
    client_kwargs = {"api_key": config["api_key"]}

    if config["base_url"]:
        client_kwargs["base_url"] = config["base_url"]

    client = OpenAI(**client_kwargs)
    try:
        response = client.chat.completions.create(
            model=config["model"],
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
        )
    except Exception as error:
        raise RuntimeError(f"AI 服务连接失败或暂不可用：{error}") from error

    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("模型没有返回内容")

    return content
