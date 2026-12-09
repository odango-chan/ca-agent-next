# SR-010 Stage M — Artifact / Host / Component Provenance（Issue #224）

> 文档类型：实现与证据设计（Issue #224）
> 日期：2026-12-09
> 作者：DeepSeek Harness / Stage-M remediation
> 关联：父追踪 [#197](https://github.com/odango-chan/ca-agent-next/issues/197) / 实施 PR [#221](https://github.com/odango-chan/ca-agent-next/pull/221)（OPEN / Draft）/ 专项 [#224](https://github.com/odango-chan/ca-agent-next/issues/224)
> 运行证据：`artifacts/acceptance/20261209-sr010-lifecycle-provenance/`

## 1. 目标

为同一真实会话（Create → QoS Modify → Release）建立**最小、完整、可机器核验**的运行 provenance，回答：

1. 三份 Skill 的源提交、逐文件 SHA-256；
2. 三份**完整** Compiler `/2` Artifact（不只是哈希列表）；
3. Compiler 版本 / Commit / 二进制 SHA-256 / Build 命令；
4. **实际运行 Host** 的 40 位 Commit、分支、工作区状态（PR Head 不得代替运行 Head）；
5. Provider / Provider sidecar / ca-openamsm-plugin / Mock AMF / Owner 的精确版本与 Build Identity；
6. 任何必要字段缺失时 `PROVENANCE_INCOMPLETE`，不得报可复现性 PASS；
7. 独立脚本校验上述全部身份与 `SHA256SUMS`；
8. 用该 provenance 重跑同一会话并归档证据。

非目标：不新增签名 / Trust Registry / 包完整性体系；不把 Draft Skill 候选说成正式 Release；不因 provenance 补齐而声称 #222 / #223 / #225 通过。

## 2. 固定快照（本轮实际值）

| 项 | 精确值 |
|---|---|
| 执行 Host Head（本次运行，`provenance.json#host.head`） | `11c81fb05747834d9c5a081472be411867892a33`（分支 `feat/sr-010-create-ingress-e2e`，Base main `05319caf36e14f24c170d7a5c960777824f56e1f`） |
| PR #221 review snapshot | 运行后仅新增证据/文档的提交（精确 Head 见 PR 页面与 #197 回填评论） |
| Skill source | `odango-chan/ca-skills` PR #105（OPEN / Draft）head `41c19872dbc93231bcd31df2e8a509f1eceaf21a`，base `8f5679afe4bc434333ec6e028f7bf7f06b199c1b` |
| Compiler | `ca-skill-compiler` `v3.0.0`：tag object `8108593e8978aa979a7c86f5cdd8cdf244b47760` → commit `15935d345f153e7898a59089480131145109b27a`；Windows 二进制 `skillc2_v3.0.0_windows_amd64.exe` sha256 `65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342` |
| Provider | `ca-client-tools` PR #59 head `6ac964561406353e4699a0bb6213c998e37c7ea9`，二进制 sha256 `2179833e1270dba4cc447fcf58a2ff405f4871f2ff24430d2254ccc704c7972f` |
| Provider sidecar | `tests/e2e/artifacts/provider/runtime-bindings-owner160.yaml` sha256 `bcd838a8e8b7e77de58a17cbd3435cc0be5b2ce72da4ae74be352453a817a3b3` |
| Plugin | `ca-openamsm-plugin` `c821f4e027a1ac0dff599367e0b694a577d8f25b`，二进制 sha256 `99ffa897…70d35`，`plugin.yaml` sha256 `caae76cb…dba4b` |
| Mock AMF | `env-5gc-sim` `fb8aa523167df51deaa2980d8d0feadf1bfc2e62`，二进制 sha256 `31c05915…3c99e` |
| Owner | `owner-mas-1.6.0` tag `989e064cc02d4851d1e334a226bbcfd37524d5a3`；运行 build identity `sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b`（upstream tree `7dfe5a3d…` + 有序 patch 链） |

这些值集中在 `scripts/e2e/lab/provenance-pins.json`，运行期与独立校验都以它为唯一比较基准。

## 3. 实现

### 3.1 Artifact provenance（可离线重导）

新增 `scripts/e2e/lab/artifact-provenance.py`：

- `--generate` 从固定 ca-skills checkout + Compiler build evidence + 双次重建摘要生成
  `tests/e2e/artifacts/ca-sl-1.6.0/ARTIFACT-PROVENANCE.json`；
- `--verify` 只读重算并 fail-closed。

关键设计：Compiler `/2` 的 `build-request.json` **内嵌每个输入文件的 base64**，因此
“源提交 → 编译输入 → 输出 Artifact” 的链接可以在**无网络**条件下逐字节重建：

1. 解码 `build-request.json` 的 `files[]`，按 path 与 sha256 对照
   `ARTIFACT-PROVENANCE.json` 中记录的 `source.files`（canonical Git blob 内容）；
2. 每个 Artifact 树逐文件 SHA-256，计算 tree digest
   （`sha256(concat("<sha256>  <relpath>\n" for sorted entries))`）；
3. `build-result.json.outputFiles` 必须全部存在于 Artifact 树，且不得有未声明的多余文件；
4. 两次独立重建的 tree digest 必须相等**且等于归档树**；
5. Compiler 版本 / Commit / tag object / 二进制 SHA-256 必须等于固定 release。

归档内容（`tests/e2e/artifacts/ca-sl-1.6.0/`）：

- `establish-pdu-session-mas/`、`modify-pdu-session-mas/`、`release-pdu-session-mas/`：三份完整 `/2` Artifact（manifest、procedure、request-schema、`when.checked.pb`、`when.types.pb`、ingress-links）；
- `build-evidence/<skill>/{build-request,build-result,check-result,verify-result}.json`：实际执行的 Compiler 请求/结果；
- `ARTIFACT-PROVENANCE.json`：逐文件与 tree digest、source commit、build commands、determinism；
- `PROVENANCE.md` / `SHA256SUMS.txt`：人读摘要和目录完整性。

`--generate` 对**固定输入**（pinned commit 的 canonical LF 源 + 同一 build evidence + 同一双次重建摘要）是确定性的：本轮用同一 staging 树重复生成得到 byte-identical `ARTIFACT-PROVENANCE.json`。若 `--source-checkout` 换成 CRLF working tree 或不同快照，source digest 会不同——这是输入敏感性，不是生成器不确定性；`generator.sourceContent` 字段已明确该要求。

### 3.2 Host provenance：两个必须区分的视图

执行 Host 是 **WSL Python 进程**，从 `/mnt/c/...` 读取工作树；而 `.git` 是 Windows worktree 指针
（`gitdir: C:/...`），WSL git 无法解析。`run-lifecycle-full.sh` 的 `capture_host_provenance`
在**任何 lab 工作开始前**同时采集：

| 视图 | 采集 | 用途 |
|---|---|---|
| checkout identity（Windows git） | `git rev-parse HEAD`、`rev-parse --abbrev-ref HEAD`、`status --porcelain`、`remote get-url origin`、`log -1` | 真实源码提交与工作区状态 |
| dirty patch | `git diff HEAD --binary` → `provenance/host/worktree.patch`，记录字节数与 SHA-256 | 不干净时必须归档实际执行 patch |
| runtime view（WSL git） | `status --porcelain --untracked-files=no`、EOL-insensitive diff、`core.autocrlf`/`core.eol`、runtime-view diff 的 SHA-256 与字节数 | 证明 drvfs 仅 CRLF 差异、无内容差异（16 MB 级 CRLF diff 只记录 digest/字节数，EOL-insensitive diff 必须为空） |

判定规则：

- HEAD 必须是 40 位十六进制；无法解析 → `PROVENANCE_INCOMPLETE`（绝不写 `unknown` 后继续当作 PASS）；
- tracked dirty 且没有归档 patch → `PROVENANCE_INCOMPLETE`；
- 参与执行的未跟踪文件（`src/`、`scripts/` 等，排除 `.agent-tmp/` 等 scratch）→ `PROVENANCE_INCOMPLETE`；
- WSL runtime view 与 checkout view 的差异必须可用 `wsl_eol_only=true` 解释（EOL-insensitive diff 为空）。

**PR Head 不会被当作运行 Head**：证据中的 `host.head` 来自运行启动时的 `git rev-parse HEAD`。

**采集先于清理**：若证据目录本身已被上一次运行提交，脚本会先从 HEAD restore 该目录，再把 Host 状态采集到未跟踪的临时目录，最后才删除/重建证据目录。这样运行测到的是**已提交的工作树**，而不是"删除旧证据"这一自身清理动作造成的 dirty 状态。

### 3.3 组件身份

`capture_component_identities` 采集 Provider / Plugin / Mock AMF / Owner / sidecar：

- 二进制 SHA-256 与 `go version -m`（vcs.revision / vcs.modified / toolchain）；
- 源仓 commit、源码工作树 HEAD 与 dirty 数、构建命令；
- Owner：`compute-owner-identity.sh` 重算 upstream tree + patch chain，并记录 env-openamsm 构建树 HEAD / dirty / patch 清单 SHA-256；
- 运行期与 `provenance-pins.json` 不一致 → `PROVENANCE_INCOMPLETE`。

### 3.4 运行期接线

`scripts/e2e/run-lifecycle-full.sh` 启动时（lab 之前）执行：

1. `capture_host_provenance`
2. `capture_component_identities`
3. `verify_artifact_provenance`（`artifact-provenance.py --verify`；归档三份 Artifact 树 + build evidence 到 `provenance/`）

运行结束（finalizer 之后）：

4. `finalize-lifecycle-evidence.py` 汇总 `provenance.json` 与 `semantics-status.json`，并把 provenance 完整性纳入独立检查；
5. `verify-provenance.py` 独立重算全部身份与 `SHA256SUMS`；失败时重新 finalize 把失败写回状态，整体 run 判 FAIL；
6. 若失败，`provenance/problems.txt` 与 `provenance/status.txt` 记录 `PROVENANCE_INCOMPLETE`。

## 4. 独立校验（`scripts/e2e/lab/verify-provenance.py`）

不依赖 finalizer 的结论，独立执行（全部基于证据目录字节）：

- 必需文件齐全；`SHA256SUMS` 覆盖证据目录内除自身与 `run.log` 外的全部文件，并逐文件重算；
- Host HEAD 为 40 位十六进制，且 `provenance/host/head.txt`、`environment.txt`、`provenance.json` 三处一致；patch 的 SHA-256/字节数重算；runtime EOL-only 视图已测量；
- 三份 Artifact 归档树重算 digest 并与 `ARTIFACT-PROVENANCE.json`、`provenance.json` 一致；解码 `build-request.json` 得到输入哈希，与固定源提交的逐文件哈希一致；两次重建 digest 一致且等于归档树；Compiler 身份与固定 release 一致；
- Provider / Plugin / Mock AMF / Owner / sidecar / Compiler 身份与 `provenance-pins.json` 一致；提供了活体二进制路径时**重新计算**其 SHA-256；Owner identity 通过 `compute-owner-identity.sh` 重算；
- 所有 Owner receipts 必须 `TERMINAL/COMMITTED` 且 `owner.buildIdentity` 等于固定 Owner identity；
- `semantics-status.json` 必须分维度报告（业务副作用 / 产品 Predicate / Decode 数据消费 / Plugin ingress / Provenance），且 #222/#223/#225 维度不得被标为 PASS（防止用业务 PASS 推导其他维度 PASS）。

任一项失败 → 退出码非 0，证据状态 `PROVENANCE_INCOMPLETE`。

`SHA256SUMS` 覆盖全部运行证据文件；校验器自身产出的报告
（`provenance/verification.txt`、`provenance/provenance-verification.json`、
`provenance/verification-sums.json`）与 `run.log` 不进入索引集，因此校验器可在最终索引
写入前后重复运行而不会使索引失效；最终索引写完后另做一次 `--sums-only` **索引完整性**
校验（要求最小条目数与核心文件均在索引中，防止空证据目录空跑 PASS）。完整 provenance
语义校验由同一脚本的默认模式完成，`--sums-only` 不是完整校验。

## 5. 复现

```bash
# 1) 重新生成 artifact provenance（需要固定 ca-skills checkout、Compiler 二进制、两次重建摘要）
#    注意：--source-checkout 必须是 pinned commit 的 canonical LF（git blob）内容；
#    CRLF working tree 会得到不同的 source digest，不能用于生成。
#    本轮实际输入：ca-skills `41c19872` 的 git-archive 树（canonical LF）、
#    Stage-M 执行过的 `.agent-tmp/skill-validation/artifacts` build evidence、
#    两次独立重建的 summary（`.agent-tmp/provenance-rebuild/rebuild-summary.json`）。
uv run --no-sync --locked --group dev --extra plugins python \
  scripts/e2e/lab/artifact-provenance.py --generate \
  --root tests/e2e/artifacts/ca-sl-1.6.0 \
  --source-checkout <ca-skills @ 41c19872, canonical LF> \
  --build-evidence-source <stage-m build evidence> \
  --rebuild-summary <two-run summary.json> \
  --compiler-binary <skillc2_v3.0.0_windows_amd64.exe>

# 2) 校验
uv run --no-sync --locked --group dev --extra plugins python \
  scripts/e2e/lab/artifact-provenance.py --verify \
  --root tests/e2e/artifacts/ca-sl-1.6.0 \
  --compiler-binary <skillc2_v3.0.0_windows_amd64.exe>

# 3) 真实会话重跑（WSL，同一 SUPI/PSI/generation）
bash scripts/e2e/run-lifecycle-full.sh
# -> artifacts/acceptance/20261209-sr010-lifecycle-provenance/

# 4) 独立 provenance 校验（运行脚本会自动执行；也可单独运行）
uv run --no-sync --locked --group dev --extra plugins python \
  scripts/e2e/lab/verify-provenance.py --evidence <evidence-dir> \
  --pins scripts/e2e/lab/provenance-pins.json
```

## 6. Issue #224 Acceptance 状态

| AC | 状态 | 证据 |
|---|---|---|
| 三份 Skill Source 完整 40 位 Commit + 源文件路径 + SHA-256，标注正式 Release / Draft 候选 | **DONE** | `ARTIFACT-PROVENANCE.json` `skillSource` + `skills[].source.files`；明确 `OPEN/DRAFT (candidate, not a release)` |
| 三份完整 `/2` Artifact 归档,不只哈希列表 | **DONE** | `tests/e2e/artifacts/ca-sl-1.6.0/<skill>/`（22 files）+ 运行证据 `provenance/artifacts/` |
| Compiler 版本 / 精确 Commit / 发布资产 SHA-256 / Build 命令 / 输入源 / 输出文件清单；独立复建逐文件核对 | **DONE** | `compiler` block、`build-evidence/`、两次独立重建 tree digest 相等且等于归档树 |
| 运行启动采集 Host `git rev-parse HEAD` / branch / `status --porcelain`；脏工作区归档 patch + SHA-256；禁止 PR Head 代替 | **DONE**（本轮运行见证据 `provenance/host/`） | `run-lifecycle-full.sh` `capture_host_provenance`；`provenance.json#host` |
| Provider / sidecar / plugin / Mock AMF / Owner 精确版本或 Build Identity | **DONE** | `provenance-pins.json` + `provenance/components/*` + `go version -m` |
| 必要字段未知 → `PROVENANCE_INCOMPLETE`，不得报 PASS | **DONE** | finalizer `incompleteReasons` + verifier 退出码 + `provenance/status.txt` |
| 独立验证脚本校验 Source/Artifact/Compiler/Host/Provider/Plugin/MockAMF/Owner + SHA256SUMS | **DONE** | `scripts/e2e/lab/verify-provenance.py`；运行输出 `provenance/verification.txt` |
| 固定 Provenance 重跑同一会话，证据对应最终受测 Head | **DONE**（见运行证据） | `artifacts/acceptance/20261209-sr010-lifecycle-provenance/`；`host.head` = 该次运行 Head |

## 7. 边界与已知限制

- 三份 Skill 只在 **ca-skills PR #105（OPEN / Draft）**，不是正式 Skill Release；`ca-sl-1.6.0` 是语言 Release，不含本次重写的生命周期包。
- 证据提交（evidence-only commit）发生在运行之后；`provenance.json#host.head` 是**运行 Head**，而 PR 最终 Head 会多一个只含证据/文档的提交。复核时以 `git diff <run_head>..<final_head> -- src/ scripts/` 为空来证明 Host 代码未变化。
- 二进制本身不归档（体积），但记录精确 SHA-256 + 源 commit + 构建命令；校验脚本在可用时重新哈希活体二进制。
- `go version -m` 对 Mock AMF 报 `vcs.modified=true`，原因是 `/mnt/c` drvfs 下 WSL git 的 CRLF 差异；Windows checkout 在固定 commit 上是干净的，已记录说明。
- provenance 完整**不**代表产品 CEL、Decode→Owner 或真实 Modify/Release Plugin ingress 通过；这些分别由 #222 / #223 / #225 追踪，并在 `semantics-status.json` 中独立报告。
