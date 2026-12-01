"""Agent Loop：一次请求，一次模型调用，无重试。

HostError 从 ``contracts`` 导入，不在本模块重新定义，避免与 ``host`` 形成
循环依赖或产生第二个异常类型。

本循环额外拒绝模型对 Host-owned response/delivery 生命周期的自声明：模型
``kind``/``payload`` 不得携带 Run/Response obligation/channel/delivery 身份，
也不得声明 Host 已完成响应。该结论只能由 Host 的
:class:`ca_agent_next.host.HostResponseLifecycle` 依据实际投递产生。
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from .contracts import HostError, ModelProposal, ModelRequest, is_json_value
from .model_client import ModelClient

__all__ = ["AgentLoop"]


def _proposal_invalid() -> HostError:
    return HostError("MODEL_PROPOSAL_INVALID", "model proposal is invalid")


#: 模型不得声明的 Host-owned 身份/完成状态键（大小写与 ``_``/``-`` 变体归一化）。
_HOST_COMPLETION_KEYS = frozenset(
    {
        "runid",
        "deliveryid",
        "responseobligationid",
        "responsechannelid",
        "responseobligation",
        "responsechannel",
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


def _declares_host_completion(value: object) -> bool:
    """递归检查模型 payload；任何 Host-owned 身份/完成键都 fail-closed。"""

    if isinstance(value, Mapping):
        for key, item in value.items():
            if isinstance(key, str):
                if type(key) is not str:
                    # 子类可能重写 lower()/__eq__；不执行其协议，直接拒绝。
                    return True
                if _normalized_key(key) in _HOST_COMPLETION_KEYS:
                    return True
            if _declares_host_completion(item):
                return True
        return False
    if isinstance(value, list):
        return any(_declares_host_completion(item) for item in value)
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
        if not isinstance(proposal.payload, Mapping):
            raise _proposal_invalid()
        try:
            if not is_json_value(proposal.payload):
                raise _proposal_invalid()
        except HostError:
            raise
        except Exception:
            raise _proposal_invalid() from None
        if _normalized_key(proposal.kind) in _HOST_COMPLETION_KEYS:
            raise _proposal_invalid()
        try:
            declares_completion = _declares_host_completion(proposal.payload)
        except Exception:
            # hostile/有状态 Mapping 在第二次遍历时可能抛异常或改变行为；
            # 任何无法完成扫描的 proposal 都必须按非法提议 fail-closed。
            raise _proposal_invalid() from None
        if declares_completion:
            raise _proposal_invalid()
        return proposal
