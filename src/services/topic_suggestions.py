# 文件作用：在应用启动时提炼一次推荐主题，保存本机结果，供首页只读查询。
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from src.agents.research.topic_suggestions import TopicSuggestionsDeps, run_topic_suggestions
from src.llm import ModelConfig, make_provider
from src.models.sessions import utc_now
from src.repositories.sessions.base import SessionRepository
from src.repositories.settings.json import SettingsRepository
from src.utils import get_logger


logger = get_logger(__name__)


def _read_history(repo: SessionRepository) -> list[dict[str, Any]]:
    """中文说明：最多读取八段近期对话，只取首尾问题和最近回答，不发送全文、工具结果或思考内容。"""

    history = []
    # 中文说明：空会话没有对话内容，不占这八个名额，避免多次点“新建”后反而找不到已有研究。
    recent_sessions = [session for session in repo.list() if session.get("last_message_at")][:8]
    for session in recent_sessions:
        record = repo.get(str(session["key"]))
        questions = [str(message.get("content") or "").strip() for message in record.messages if message.get("role") == "user"]
        questions = [question for question in questions if question]
        if not questions:
            continue
        answers = [str(message.get("content") or "").strip() for message in record.messages if message.get("role") == "assistant"]
        entry = {
            "questions": list(dict.fromkeys([questions[0][:400], questions[-1][:400]])),
            "latest_answer": answers[-1][:200] if answers else "",
        }
        # 中文说明：总输入最多八千字符。达到上限就停止添加，不把整本对话都交给模型。
        if len(json.dumps([*history, entry], ensure_ascii=False)) > 8000:
            break
        history.append(entry)
    return history


def _read_saved_topics(path: Path) -> dict[str, Any] | None:
    """中文说明：启动期间可以先用上次生成的主题；文件缺失或损坏时直接显示默认示例。"""

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        topics = payload.get("topics")
        if not isinstance(topics, list) or not topics or len(topics) > 4:
            return None
        for topic in topics:
            if not isinstance(topic, dict) or not all(isinstance(topic.get(key), str) for key in ("title", "hint", "prompt")):
                return None
            if not topic["title"].strip() or not topic["prompt"].strip():
                return None
        return {"topics": topics, "updated_at": payload.get("updated_at")}
    except (OSError, ValueError, AttributeError):
        return None


def _save_topics(path: Path, payload: dict[str, Any]) -> None:
    """中文说明：先写临时文件再替换，避免关闭应用时留下半份推荐内容。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


async def prepare_topic_suggestions(*, repo: SessionRepository, settings_repo: SettingsRepository, state: dict[str, Any]) -> None:
    """中文说明：仅由应用启动调用。页面读取、刷新、聊天完成都不会进入这个函数。"""

    llm = None
    try:
        config = ModelConfig.from_dict(settings_repo.load(), settings_repo.system())
        agent = config.resolve_agent()
        _, provider_config = config.resolve_provider_config(agent)
        # 中文说明：没有模型名或密钥时不发请求，即使磁盘有旧推荐也按用户要求使用默认示例。
        if not agent.model_name.strip() or not provider_config.api_key:
            return

        cache_path = Path(getattr(getattr(repo, "backend", None), "storage_root", "data")) / "topic_suggestions.json"
        saved = await asyncio.to_thread(_read_saved_topics, cache_path)
        if saved:
            state.update(saved, source="history")
        history = await asyncio.to_thread(_read_history, repo)
        if not history:
            state.update(topics=[], source="default", updated_at=None)
            return

        llm = make_provider(config, timeout_s=12)
        # 中文说明：这个模型实例只供启动提炼使用，不改正常聊天的配置；失败后不自动重试。
        llm.provider.max_retries = 1
        result = await run_topic_suggestions(history=history, deps=TopicSuggestionsDeps(llm=llm))
        if result["status"] != "ok":
            logger.info("启动主题提炼未更新，保留现有推荐", extra={"reason": result.get("reason")})
            return
        payload = {"topics": result["topics"], "updated_at": utc_now()}
        state.update(payload, source="history")
        await asyncio.to_thread(_save_topics, cache_path, payload)
        logger.info("启动主题提炼完成", extra={"topic_count": len(result["topics"])})
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        # 中文说明：推荐属于首页辅助内容；配置不完整或保存失败都不能影响应用启动和调研。
        logger.info("启动主题推荐使用已有内容或默认示例", extra={"error_type": type(exc).__name__})
    finally:
        state["status"] = "ready"
        if llm is not None:
            await llm.aclose()
