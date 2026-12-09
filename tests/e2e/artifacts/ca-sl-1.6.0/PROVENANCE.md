# Provenance of the committed CA-SL 1.6.0 artifacts

**Authoritative machine-readable record: [`ARTIFACT-PROVENANCE.json`](ARTIFACT-PROVENANCE.json)**
(plus [`build-evidence/`](build-evidence/) for the exact Compiler requests/results).
This file is the human-readable summary; the JSON is what the Stage-M runtime and
`scripts/e2e/lab/artifact-provenance.py --verify` check.

These files are **generated artifacts**. No byte was edited after generation. Every
digest below is computed from the bytes committed in this directory.

## Revision (2026-12-09, Issue #224)

An earlier revision of this file pinned the Skill source to
`ca-skills@ca1fe1c8ecf1551aaff1a0c37404871b3d755b67`. That was **stale**:

- the current `ca-skills` PR #105 head is `41c19872dbc93231bcd31df2e8a509f1eceaf21a`;
- the committed `release-pdu-session-mas` had been built from a **CRLF** build request
  (`_art-integration`), which shifts only `when.sourceRange` line numbers in
  `manifest.json`; it was not the artifact executed by Stage M;
- `establish-pdu-session-mas` had no committed artifact tree at all;
- the `modify`/`release` `SKILL.md` copies were from the old source snapshot.

The current tree is a **deterministic rebuild from `41c19872`** that is byte-identical
to the Stage-M executed artifact (independent two-run rebuild, see below), and the
embedded Compiler build inputs are byte-identical to the canonical Git blobs of
`41c19872` (LF, not merely CRLF-equivalent).

| item | value |
|---|---|
| Skill source | `odango-chan/ca-skills` PR #105 (draft, OPEN) head `41c19872dbc93231bcd31df2e8a509f1eceaf21a` |
| Skill source base | `8f5679afe4bc434333ec6e028f7bf7f06b199c1b` (ca-skills main) |
| Language release | CA-SL 1.6.0 (`connectionagent.io/v1.6.0`) |
| Compiler | `ca-skill-compiler` release `v3.0.0` (tag object `8108593e8978aa979a7c86f5cdd8cdf244b47760`, commit `15935d345f153e7898a59089480131145109b27a`) |
| Compiler binary | `skillc2_v3.0.0_windows_amd64.exe` sha256 `65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342` |
| Compiler commands | `skillc2 check --request build-request.json`; `skillc2 build --request build-request.json --out artifact`; `skillc2 verify --request build-request.json --artifact artifact` (all exit 0, zero diagnostics) |
| Artifact API | `connectionagent.io/compiler-artifact/2` |
| Owner publication | `urn:openamsm:mas:tool-contracts` 1.6.0, publicationDigest `sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b` |
| Provider Interface Package | `ca-client-tools v3.0.0`, zip sha256 `6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319` |

## Rebuild determinism (independent outputs)

Two independent builds from `41c19872` with the pinned compiler binary produced
byte-identical trees. Tree digest = sha256 over sorted `sha256  relpath\n` lines
(see `ARTIFACT-PROVENANCE.json` `treeDigestAlgorithm`).

| artifact | files | tree digest | run-1 == run-2 | == Stage-M executed | Host load/preflight |
|---|---|---|---|---|---|
| `establish-pdu-session-mas` | 7 | `8111befd28f697fd7d7ce96fd1592c174653f6a2089dc6e238d752485d0a7dae` | yes | yes | PASS |
| `modify-pdu-session-mas` | 8 | `92358eb348f1c4db3ccb1c3cc6c16938a9d86d57b7dfcdf7505b7b825a607c10` | yes | yes | PASS |
| `release-pdu-session-mas` | 7 | `667081b1ff1bfd1bfd44c71c8d48535db1dfff1a407f0031cbdc0093c4598d45` | yes | yes | PASS |

`build-evidence/<skill>/build-request.json` is the exact Compiler `/2` request; it
embeds every source file as base64, so source→input→artifact can be re-derived
offline. The decoded inputs hash-match the `source.files` list in
`ARTIFACT-PROVENANCE.json` (which is the canonical Git-blob content of
`41c19872`).

## File origins

- `build-evidence/<skill>/{build-request,build-result,check-result,verify-result}.json`: the Stage-M executed Compiler `/2` requests/results (byte-identical to the deterministic rebuild inputs). Source: ca-skills PR #105 head `41c19872`, built with the pinned Compiler v3.0.0 binary.
- `<skill>/manifest.json`, `<skill>/skills/<skill>/compiled/**`: `skillc2 build` output for the three formal packages; copied byte-identical from the deterministic rebuild run.
- `installed/host-context-1.6.0-CANDIDATE/package.json`: ca-skills PR #105 (draft) head `41c19872`, `contracts/ca-sl-1.6.0/fixtures/host-context-1.6.0-CANDIDATE/package.json`; byte-identical (sha256 `f73fc58d…a073`).
- `installed/owner-mas-1.6.0/{manifest.json,evidence-guarantees.yaml,tool-catalog.yaml}`: Owner MAS 1.6.0 publication pinned by ca-client-tools PR #59 contract `contracts/owner/openamsm-mas/1.6.0` (publicationDigest `sha256:630e82…061b`, manifestDigest `sha256:8fa47d2b…488a5`); byte-identical copies.
- `installed/provider-interface-3.0.0/package.json`: official ca-client-tools v3.0.0 Interface Package (`ca-client-tools_interface_3.0.0.zip`, sha256 `6f7f98d5…c319`); byte-identical.
- `skills/modify-pdu-session-mas/SKILL.md`, `skills/release-pdu-session-mas/SKILL.md`: ca-skills PR #105 (draft) head `41c19872`, byte-identical canonical Git-blob copies.

## Verification

```bash
python scripts/e2e/lab/artifact-provenance.py --verify \
  --root tests/e2e/artifacts/ca-sl-1.6.0 \
  --compiler-binary <skillc2_v3.0.0_windows_amd64.exe> \
  --out <evidence>/provenance/artifact-provenance-verify.json
```

The Stage-M runtime runs the same verification at launch
(`scripts/e2e/run-lifecycle-full.sh` → `verify_artifact_provenance`), archives the
complete executed trees and build evidence under
`artifacts/acceptance/<run>/provenance/`, and then re-verifies them with
`scripts/e2e/lab/verify-provenance.py`.

## Boundaries

- SHA256SUMS only serves evidence integrity / rebuild comparison; it is not an
  authorization or artifact-identity mechanism (no signing, no Trust Registry).
- The three Skills live only in the **open draft** PR ca-skills#105; this is not a
  formal Skill Release. `ca-sl-1.6.0` is the language release and does not contain
  the re-authored lifecycle packages.
- Deterministic rebuild proves reproducibility; it does not by itself prove product
  `when`/Predicate execution, Decode→Owner equality or real plugin ingress
  (Issues #222/#223/#225).
