# 文件作用：提供系统设置页读取、启停、保存和删除个人记忆的接口。
from __future__ import annotations

import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, StrictBool, StringConstraints, ValidationInfo, field_validator

from src.repositories.sessions.sqlite import SessionStoreBackend
from src.services.personal_memory import normalize_memory_text


class MemorySettingsInput(BaseModel):
    """只允许用明确的开关值开启或暂停记忆。"""

    enabled: StrictBool


class PreferenceInput(BaseModel):
    """固定偏好使用有限选项，便于用户看清每个设置实际保存了什么。"""

    kind: Literal["preference"]
    key: Literal["response_language", "prefer_open_access"]
    value: Literal["zh", "en"] | StrictBool

    @field_validator("value")
    @classmethod
    def _check_value(cls, value: str | bool, info: ValidationInfo) -> str | bool:
        # key 定义在 value 前面，通过 key 校验对应的取值，错误仍指向具体表单字段。
        key = info.data.get("key")
        if key == "response_language" and value not in ("zh", "en"):
            raise ValueError("请选择中文或英文")
        if key == "prefer_open_access" and not isinstance(value, bool):
            raise ValueError("请选择是否优先开放获取论文")
        return value


class ResearchTopicInput(BaseModel):
    """每条研究主题只存一小段用户填写的背景，避免大块内容占用对话窗口。"""

    kind: Literal["research_topic"]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    aliases: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]] = (
        Field(default_factory=list, max_length=5)
    )
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""


MemoryItemInput = Annotated[PreferenceInput | ResearchTopicInput, Field(discriminator="kind")]


def create_personal_memory_router(store: SessionStoreBackend, user_id: str) -> APIRouter:
    """注册本机用户的个人记忆接口，用户范围由应用决定。"""

    router = APIRouter(prefix="/api/personal-memory", tags=["personal-memory"])

    def save_item(payload: MemoryItemInput, item_id: str | None = None) -> dict:
        if isinstance(payload, PreferenceInput):
            key = payload.key
            value = {"value": payload.value}
            field = "value"
            duplicate = "该偏好已经存在，请重新加载后再修改。"
        else:
            key = normalize_memory_text(payload.name)
            value = payload.model_dump(exclude={"kind"})
            field = "name"
            duplicate = "已有同名研究主题，请修改名称或编辑原条目。"
        try:
            # 用数据库的唯一限制处理同时保存，避免两个页面先后创建同名条目。
            item = store.save_personal_memory_item(user_id, payload.kind, key, value, item_id=item_id)
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail={"field": field, "message": duplicate}) from None
        if item is None:
            raise HTTPException(status_code=404, detail="该记忆已不存在，请重新加载列表。")
        return item

    @router.get("")
    def list_items() -> dict:
        return store.read_personal_memory(user_id)

    @router.patch("/settings")
    def update_settings(payload: MemorySettingsInput) -> dict:
        store.set_personal_memory_enabled(user_id, payload.enabled)
        return {"enabled": payload.enabled}

    @router.post("/items", status_code=201)
    def create_item(payload: MemoryItemInput) -> dict:
        return save_item(payload)

    @router.patch("/items/{item_id}")
    def update_item(item_id: str, payload: MemoryItemInput) -> dict:
        return save_item(payload, item_id)

    @router.delete("/items/{item_id}", status_code=204)
    def delete_item(item_id: str) -> Response:
        if not store.delete_personal_memory_item(user_id, item_id):
            raise HTTPException(status_code=404, detail="该记忆已不存在，请重新加载列表。")
        return Response(status_code=204)

    return router
