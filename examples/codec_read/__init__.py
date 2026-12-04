"""SR-026 T2 Codec READ 消费演示包（example 范围）。

本目录**不是**生产组合根，也不属于任何 READY SR 的生产 API：

- SR-007（统一 Action Boundary 生产入口）仍为 DRAFT / NOT_STARTED，因此本仓
  **没有**名为 ``codec_host`` 的 ``src/`` 生产入口；
- ``provider_package.py`` 是官方已发布 Provider 包的严格部署装载器；
- ``run.py`` 在 ``examples/`` 内演示 Host/T2 如何通过**已存在的生产派发缝**
  ``ca_agent_next.runtime.ActionBoundary`` 消费官方 Provider v3.0.0 的
  Codec READ（L3 ``CodecResultGate`` + Host Invocation Artifact 绑定）；
- 证据由 ``scripts/sr026_host_t2_acceptance.py`` 的 ``normal_t2_dispatch_path``
  段产生，明确标注为“经正常 T2 派发缝的演示路径”。

本包只用于 SR-026 AC-026-16 / AC-026-18 的证据与演示，不实现 Deterministic
Procedure、不进入后继业务节点、不做 Owner mutation，也不改变 SR-007 的
DRAFT 状态。
"""

from __future__ import annotations

__all__: list[str] = []
