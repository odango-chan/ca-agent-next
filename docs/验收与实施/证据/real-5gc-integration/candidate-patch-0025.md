# 候选补丁 0025：orchestration 投影 pdu_session_type

> 文档版本：1.0.0
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：不声明该补丁已合入产品；不声明真实 E2E 因此通过；不构成对 OpenAMSM 上游的修改

## 状态

**候选补丁，尚未合入任何产品分支。** 仅用于本地 `env-openamsm` 验收环境，
验证 `plan_provider=agent_step` 路径的一个结构性缺口。

## 缺口

`plan_provider=agent_step` 下 SMF 拒绝 N11 Create（`AGENT_STEP_NSMF_REJECTED`），
要求 Agent 通过 orchestration 驱动 OES。但 orchestration 的
`SC.CREATE_SM_CONTEXT` 不会设置 `sess->session.session_type`：

- 全量搜索 `src/smf/mas/` 中的 `session.session_type` → 只有 1 处，且是**读取**
  （`mas/common/mas-registry.c:359`）
- orchestration 输入里的 `pdu_session_type` 只被写入 `pa->pdu_session_type` 和
  `upn->pdu_session_type`，**从不回写 `sess->session.session_type`**

后果：`IAM.ALLOCATE_ADDRESS` → `smf_sess_set_ue_ip()` 在
`ogs_assert(sess->session.session_type)`（`context.c:2233`）处 abort，SMF 进程退出。

## 补丁内容（39 行）

在 `src/smf/mas/common/mas-orchestration-sbi.c` 的 `project_orch_sess_fields()`
里补上投影——该函数本就在把 orchestration inputs 投影到 session 上（dnn、amf id），
只是漏了这个字段：

```c
if (!sess->session.session_type) {
    pdu_session_type = smf_mas_kvmap_get(inputs, "pdu_session_type");
    if (pdu_session_type && pdu_session_type[0]) {
        if (!strcmp(pdu_session_type, "IPV4"))
            sess->session.session_type = 1;
        else if (!strcmp(pdu_session_type, "IPV6"))
            sess->session.session_type = 2;
        else if (!strcmp(pdu_session_type, "IPV4V6"))
            sess->session.session_type = 3;
    }
}
```

取值与 `OpenAPI_pdu_session_type_e` / `OGS_PDU_SESSION_TYPE_*` 一致。
未使用 `#include "mas/common/mas-state.h"`（首版尝试因其他补丁已改动该区域而
hunk 冲突），改为内联字符串比较，避免依赖声明。

## 效果（实测，可复现）

| 步骤 | 补丁前 | 补丁后 |
|---|---|---|
| s3 `SC.CREATE_SM_CONTEXT` | 200 | 200 |
| s4 `UPS.DECIDE_ANCHOR` | 200 | 200 |
| **s5 `IAM.ALLOCATE_ADDRESS`** | **SMF abort** | **HTTP 200** |
| s6 `PA.CREATE_SM_POLICY` | — | 502 |
| s7 `CA.CREATE_CHARGING` | — | 200 |
| s8 `UPN.CREATE_UP_SESSION` | — | 502 |
| s9 `IAM.CONFIRM_ADDRESS` | — | 200 |
| s10 `SSM.SIGNAL_UE_AN` | — | 502 |

断言命中 0 次，进程不再退出；OES establish plan 的 10 个步骤均可被调用，其中
s6/s8/s10 仍返回 502。

## 约束遵守

应用补丁后 `upstream/openamsm` 的树哈希保持不变：

```
before: 7dfe5a3db4d4bc920bfaa7b844b80336698f90f6c7086b060b93afa4c8556c8d
after : 7dfe5a3db4d4bc920bfaa7b844b80336698f90f6c7086b060b93afa4c8556c8d
```

补丁经 `env-openamsm` 仓库既有的 `patches/openamsm/` 机制应用到 staged 副本
（该目录已有 24 个补丁，本补丁为新增第 25 个），**不修改上游任何字节**。

构建末尾出现的 `[FAIL] tracked upstream source changed during build` 是该 harness
的误报：`scripts/build.sh:115` 用 `git diff` 判定，而构建根目录不是 git 仓库。
两次哈希一致即为上游未被改动的证明。

## 未解决的问题

应用本补丁后 OES 10 步均可被调用（s6/s8/s10 仍返回 502），且**不能**解决真实
Modify。第 39 轮最小路径实测与后续源码复核推翻了本文早期"南向不发请求"的表述：
UPF 确实收到并处理了 PFCP Session Establishment Request
（`[upf] INFO: [Added] Number of UPF-Sessions is now 1`）。真正的缺口是
**EST 的完成通路不 total**：

- completion hook 存在：`mas/n4-handler.c:260-272` `smf_mas_on_southbound`，由
  `mas/gsm-sm.c:703-736` 的 `SMF_EVT_N4_MESSAGE` 分支可达，Frame 的完成/超时处理在
  `mas/common/mas-frame.c:146-159` 与 `:217-220`
- 但它**不是 total**：`n4-handler.c:191-192`（UPF cause != accepted）、
  `:245-248`（created-PDR 失败）、`:250-253`（"No UP F-TEID"）都会提前 return，
  跳过 completion hook
- 没有 `SMF_EVT_N4_TIMER` 分支（`mas/pfcp/pfcp-path.c:266-313` →
  `mas/pfcp/pfcp-sm.c:455-462` → `mas/gsm-sm.c:855-857`），唯一的
  `smf_mas_frame_expire` 调用点是 PCF SBI 超时（`smf-sm.c:1506-1513`），
  PFCP 方向没有超时兜底
- `handle_update_sync` **不是** completion 机制：它是 I-ACT 同步契约端点
  （`mas-orchestration-sbi.c:631-683`，空壳实现位于 `:674-681`），按设计不得
  park/complete Invoke 帧；正确的 I-ACT 应校验 ACTIVATING payload 并可能返回 4xx，
  而不是回收丢失的 PFCP 响应

Round 39 最小路径跳过了 s6（policy/PCF），建立请求没有 PDR/FAR/QER → UPF 回包
没有 UP F-TEID → `n4-handler.c:250-253` 提前 return → parked frame 永不完成。这与
`[Added] Number of UPF-Sessions is now 1` + 无 completion 吻合。

因此补齐它需要修改 `upstream/openamsm` 的 SMF：让 EST 完成变为 total（在早退出处
和成功尾部统一调用受 frame 保护的 `mas_create_up_session_complete()`）、增加
`SMF_EVT_N4_TIMER` 超时兜底、可选在 `upnode.c:439` 对空 `sess->pfcp.pdr_list`
fail-fast。这远超本补丁范围，且会实质改变上游行为；本补丁**只解决 session_type
这一个缺口**，不宣称能打通真实 E2E。详见 `phase-report.md` §5、§5.1。
