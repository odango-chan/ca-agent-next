"""Agent Loop：一次请求，一次模型调用，无重试。

HostError 从 ``contracts`` 导入，不在本模块重新定义，避免与 ``host`` 形成
循环依赖或产生第二个异常类型。

本循环额外拒绝模型对 Host-owned response/delivery 生命周期的自声明：模型
``kind``/``payload`` 不得携带 Run/Response obligation/channel/delivery 身份，
也不得声明 Host 已完成响应。该结论只能由 Host 的
:class:`ca_agent_next.host.HostResponseLifecycle` 依据实际投递产生。

Host-owned 身份检查与 JSON 值校验在**同一次遍历**中完成：hostile/有状态的
``Mapping`` 不能在一次通过 JSON 校验、另一次隐藏 Host 身份的两次遍历之间
切换行为。
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping

from .contracts import HostError, ModelProposal, ModelRequest
from .model_client import ModelClient

__all__ = ["AgentLoop"]


def _proposal_invalid() -> HostError:
    return HostError("MODEL_PROPOSAL_INVALID", "model proposal is invalid")


#: 模型不得声明的 Host-owned 身份/完成状态键（大小写与分隔符变体归一化）。
_HOST_COMPLETION_KEYS = frozenset(
    {
        "runid",
        "deliveryid",
        "responseobligationid",
        "responsechannelid",
        "responseobligation",
        "responsechannel",
        "delivered",
        "deliverystatus",
        "deliverydisposition",
        "deliverydispatch",
        "deliveryresult",
        "hostresponsecompleted",
        "hostcompleted",
        "responsecompleted",
        "responsecomplete",
        "responsesettled",
        "obligationsettled",
    }
)


_KEY_SEPARATORS = re.compile(r"[^a-z0-9]")


def _normalized_key(value: str) -> str:
    """折叠大小写、下划线、连字符、点、空格及其他非字母数字分隔符。"""

    return _KEY_SEPARATORS.sub("", value.lower())


def _payload_is_valid(value: object) -> bool:
    """单次遍历同时校验 JSON 值语义与 Host-owned 身份键。

    返回 ``True`` 仅当整个 payload 是合法递归 JSONValue 且任意层级都不含
    Host-owned 身份/完成键；hostile key 子类、非有限浮点、循环容器、非字符串
    key 与任意非 JSON 对象一律返回 ``False``。
    """

    return _payload_valid(value, set())


def _payload_valid(value: object, active: set[int]) -> bool:
    if value is None or isinstance(value, bool):
        return True
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, str):
        return True
    if isinstance(value, list):
        marker = id(value)
        if marker in active:
            return False
        active.add(marker)
        try:
            return all(_payload_valid(item, active) for item in value)
        finally:
            active.discard(marker)
    if isinstance(value, Mapping):
        marker = id(value)
        if marker in active:
            return False
        active.add(marker)
        try:
            for key, item in value.items():
                # 只接受精确 str：子类可能重写 lower()/__eq__/__hash__。
                if type(key) is not str:
                    return False
                if _normalized_key(key) in _HOST_COMPLETION_KEYS:
                    return False
                if not _payload_valid(item, active):
                    return False
            return True
        finally:
            active.discard(marker)
    return False


class AgentLoop:
    """最小 Model Loop：把一次 ModelRequest 投影为一次 ModelProposal。"""

    def __init__(self, model_client: ModelClient) -> None:
        self._model_client = model_client

    def run_once(self, request: ModelRequest) -> ModelProposal:
        """同步调用注入的 ModelClient 恰好一次，并校验其返回值。"""
        try:
            proposal = self._model_client.propose(request)
        except Exception:
            raise HostError("MODEL_CLIENT_FAILED", "model client failed") from None

        if not isinstance(proposal, ModelProposal):
            raise _proposal_invalid()
        if type(proposal.kind) is not str or proposal.kind.strip() == "":
            raise _proposal_invalid()
        if _normalized_key(proposal.kind) in _HOST_COMPLETION_KEYS:
            raise _proposal_invalid()
        if not isinstance(proposal.payload, Mapping):
            raise _proposal_invalid()
        try:
            valid = _payload_is_valid(proposal.payload)
        except Exception:
            # hostile/有状态 Mapping 在遍历时抛异常：同一遍历已保证不会出现
            # “一次通过校验、另一次隐藏身份”的分裂行为，这里统一 fail-closed。
            raise _proposal_invalid() from None
        if not valid:
            raise _proposal_invalid()
        return proposal
