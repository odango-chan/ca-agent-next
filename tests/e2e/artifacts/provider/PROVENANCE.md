# Provider v1 runtime-bindings sidecar (vendored for the M2 Host-driven E2E)

`runtime-bindings-owner160.yaml` is a byte-identical copy of the v1 Provider
runtime-bindings sidecar published by `odango-chan/ca-client-tools` PR #59:

| item | value |
|---|---|
| source repo | `odango-chan/ca-client-tools` |
| source ref | PR #59 (`feat/issue-58-owner-delta-inventory-20261207`) |
| source path | `artifacts/issue58/sidecar160/runtime-bindings.yaml` |
| generator | `internal/runtimebindings.Generate` (`cmd/ca-client-tools-release generate`), not hand-written |
| generator options | `ownerDir=contracts/owner/openamsm-mas/1.6.0`, `providerVersion=3.0.0` |
| sha256 | `bcd838a8e8b7e77de58a17cbd3435cc0be5b2ce72da4ae74be352453a817a3b3` |
| bytes | 99,954 |
| bindings | 22 (21 MUTATION + 1 READ `MAS.RECEIPT_QUERY`) |
| Owner contract | `urn:openamsm:mas:tool-contracts` 1.6.0, publicationDigest `sha256:630e8206…`, manifestDigest `sha256:8fa47d2b…` |

## Why this file is vendored instead of using the repository fixture

The Host repository fixture `tests/fixtures/provider/runtime-bindings-owner160.yaml`
at this branch head is **not** byte-identical to the PR #59 publication: its
committed blob sha256 is `e0e965339b39f38ca1a216a875a546140304aca613391e49e4a6322e34e397e8`
(102,707 bytes), while its own provenance JSON records the PR #59 publication
digest `bcd838a8…` / 99,954 bytes. The fixture therefore predates or diverges
from the current PR #59 generator output.

The live M2 run must consume the *published* sidecar the Provider actually
ships, so this directory vendors the exact PR #59 bytes and the harness verifies
the sha256 above before loading. The drift between the repository fixture and
the publication is recorded as a finding; no fixture was modified.
