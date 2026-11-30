# CA-SL 1.6.0 nullable `[T, "null"]` CEL wire lowering — 最小设计提案

> 文档类型：设计提案（待独立复评）
> 状态：**PENDING_INDEPENDENT_REVIEW**；不改变 SR-013 / SR-029 状态，不构成 APPROVE。
> 全局评审范围：继承根目录 Agent.md 的 review_scope
> 本文局部非目标：修改语言语义、实现 Compiler 代码、发布 Release。

## 1. 缺口

EC02 §3.5 要求 `[T, "null"]` 用 wrapper message 的 oneof 区分 Missing / Explicit Null / Value，但当前 main 未冻结：

1. `is_null` 分支的 wire 类型；
2. `input.x == null` / `!= null` 的规范 lowering；
3. DescriptorSet 是否包含 wrapper message。

Compiler 侧因此只能对 nullable 字段的非 `has()` 读取 fail-closed（`CEL_INVALID`），AC-013-02 保持 PARTIAL。为不自行发明契约，提出以下最小候选，供 ChatGPT/GPT-6 裁决。

## 2. 候选 wire 契约（Compiler → Python / Host）

对每个 nullable 字段生成 wrapper message（名字由 Compiler 确定性生成）：

```text
message Nullable_<Field> {
  oneof kind {
    <T>  value   = 1;
    bool is_null = 2;
  }
}
```

语义：

| 状态 | wire |
|---|---|
| Missing | 外层字段未设置 |
| Explicit Null | wrapper 存在，`is_null = true` |
| Value | wrapper 存在，`value = <T>` |

`is_null` 选 `bool` 而非 `google.protobuf.NullValue`：它不引入跨语言枚举映射，`cel-expr-python` 可直接读取；若 Next 要求 `NullValue`，Spec 需明确 Python/Host 的映射。

## 3. 作者表达式 lowering（唯一规则）

| 作者写法 | 编译后 |
|---|---|
| `has(input.x)` | 外层 presence（不变） |
| `input.x == null` | `input.x.is_null` |
| `input.x != null` | `!input.x.is_null` |
| 其他 `input.x` 读取 | `input.x.value` |

Guard 事实：`has(x)` 建立 present；`x != null` 在 present 下建立 nonNull；`x == null` 建立 isNull。读取 `.value` 需要 present + nonNull。

## 4. DescriptorSet

`when.types.pb` 必须包含 wrapper message 及其 value 类型；Python 仅用 `Env.deserialize(Any)`，不重新解析源。

## 5. 影响

- Compiler：输入 G.4 lowering、AST lower、guard facts；
- Python/Host：消费 wrapper message；
- Golden：G0-013 从 `PASS_WITH_LIMITATION` 升为真实 PASS 需在实现后重新执行。

## 6. 复评请求

1. 是否接受 `bool is_null` 作为冻结 wire 类型。
2. 是否接受 §3 的四条 lowering 为唯一规范。
3. 若接受，请更新 EC02 §3.5 / SR-013 AC-013-02 措辞；Compiler 随后实现并把 AC-013-02 从 PARTIAL 提升。