# Provenance of the committed CA-SL 1.6.0 artifacts

These files are **generated artifacts**. They are not hand-written and no
byte was edited after generation. Every digest below is computed from the
bytes committed in this directory.

| item | value |
|---|---|
| Skill source | odango-chan/ca-skills PR #105 (draft, OPEN) head `ca1fe1c8ecf1551aaff1a0c37404871b3d755b67` |
| Language release | CA-SL 1.6.0 |
| Compiler | ca-skill-compiler release `v3.0.0` (tag object `8108593e8978aa979a7c86f5cdd8cdf244b47760`, commit `15935d345f153e7898a59089480131145109b27a`) |
| Compiler binary | `skillc2_v3.0.0_windows_amd64.exe` sha256 `65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342` |
| Artifact API | `connectionagent.io/compiler-artifact/2` |
| Owner publication | `urn:openamsm:mas:tool-contracts` 1.6.0, publicationDigest `sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b` |
| Provider Interface Package | `ca-client-tools v3.0.0`, zip sha256 `6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319` |

The three formal artifacts were independently validated against Host PR
#217 by `_art-integration/validation/validate_artifacts.py`; see
`_art-integration/report.md` (modify: FORMAL_ARTIFACT_READY) and
`_art-integration/validation/validation-results.json`.

## File origins

- `installed/host-context-1.6.0-CANDIDATE/package.json`: ca-skills PR #105 (draft) head ca1fe1c8, contracts/ca-sl-1.6.0/fixtures/host-context-1.6.0-CANDIDATE/package.json; copied byte-identical
- `installed/owner-mas-1.6.0/evidence-guarantees.yaml`: Owner MAS 1.6.0 publication pinned by ca-client-tools PR #59 contract contracts/owner/openamsm-mas/1.6.0 (publicationDigest sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b, manifestDigest sha256:8fa47d2b9b0e8ac67540ff7c8411415fad11efaaa21f5f5a94e1c69a96e488a5); byte-identical copies
- `installed/owner-mas-1.6.0/manifest.json`: Owner MAS 1.6.0 publication pinned by ca-client-tools PR #59 contract contracts/owner/openamsm-mas/1.6.0 (publicationDigest sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b, manifestDigest sha256:8fa47d2b9b0e8ac67540ff7c8411415fad11efaaa21f5f5a94e1c69a96e488a5); byte-identical copies
- `installed/owner-mas-1.6.0/tool-catalog.yaml`: Owner MAS 1.6.0 publication pinned by ca-client-tools PR #59 contract contracts/owner/openamsm-mas/1.6.0 (publicationDigest sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b, manifestDigest sha256:8fa47d2b9b0e8ac67540ff7c8411415fad11efaaa21f5f5a94e1c69a96e488a5); byte-identical copies
- `installed/provider-interface-3.0.0/package.json`: official ca-client-tools v3.0.0 Interface Package ca-client-tools_interface_3.0.0.zip (sha256 6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319); package.json copied byte-identical
- `modify-pdu-session-mas/manifest.json`: ca-skill-compiler v3.0.0 `skillc2 build` output (release binary sha256 65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342); copied byte-identical from the artifact integration workspace _art-integration/artifacts/modify-pdu-session-mas (see _art-integration/report.md and validation/validation-results.json)
- `modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/ingress-links.json`: ca-skill-compiler v3.0.0 `skillc2 build` output (release binary sha256 65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342); copied byte-identical from the artifact integration workspace _art-integration/artifacts/modify-pdu-session-mas (see _art-integration/report.md and validation/validation-results.json)
- `modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/procedure.json`: ca-skill-compiler v3.0.0 `skillc2 build` output (release binary sha256 65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342); copied byte-identical from the artifact integration workspace _art-integration/artifacts/modify-pdu-session-mas (see _art-integration/report.md and validation/validation-results.json)
- `modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/request-schema/descriptor.json`: ca-skill-compiler v3.0.0 `skillc2 build` output (release binary sha256 65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342); copied byte-identical from the artifact integration workspace _art-integration/artifacts/modify-pdu-session-mas (see _art-integration/report.md and validation/validation-results.json)
- `modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/request-schema/g4/resources/1.json`: ca-skill-compiler v3.0.0 `skillc2 build` output (release binary sha256 65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342); copied byte-identical from the artifact integration workspace _art-integration/artifacts/modify-pdu-session-mas (see _art-integration/report.md and validation/validation-results.json)
- `modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/request-schema/g4/root.json`: ca-skill-compiler v3.0.0 `skillc2 build` output (release binary sha256 65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342); copied byte-identical from the artifact integration workspace _art-integration/artifacts/modify-pdu-session-mas (see _art-integration/report.md and validation/validation-results.json)
- `modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/when.checked.pb`: ca-skill-compiler v3.0.0 `skillc2 build` output (release binary sha256 65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342); copied byte-identical from the artifact integration workspace _art-integration/artifacts/modify-pdu-session-mas (see _art-integration/report.md and validation/validation-results.json)
- `modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/when.types.pb`: ca-skill-compiler v3.0.0 `skillc2 build` output (release binary sha256 65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342); copied byte-identical from the artifact integration workspace _art-integration/artifacts/modify-pdu-session-mas (see _art-integration/report.md and validation/validation-results.json)
- `release-pdu-session-mas/manifest.json`: ca-skill-compiler v3.0.0 `skillc2 build` output for the formal release-pdu-session-mas package (release artifact manifest sha256 3725e95f83f51553a96f5ab51ef570796f1afd29c1d4da2b5ddc02ba25a188d4); copied byte-identical from _art-integration/artifacts/release-pdu-session-mas
- `release-pdu-session-mas/skills/release-pdu-session-mas/compiled/ingress-links.json`: ca-skill-compiler v3.0.0 `skillc2 build` output for the formal release-pdu-session-mas package (release artifact manifest sha256 3725e95f83f51553a96f5ab51ef570796f1afd29c1d4da2b5ddc02ba25a188d4); copied byte-identical from _art-integration/artifacts/release-pdu-session-mas
- `release-pdu-session-mas/skills/release-pdu-session-mas/compiled/procedure.json`: ca-skill-compiler v3.0.0 `skillc2 build` output for the formal release-pdu-session-mas package (release artifact manifest sha256 3725e95f83f51553a96f5ab51ef570796f1afd29c1d4da2b5ddc02ba25a188d4); copied byte-identical from _art-integration/artifacts/release-pdu-session-mas
- `release-pdu-session-mas/skills/release-pdu-session-mas/compiled/request-schema/descriptor.json`: ca-skill-compiler v3.0.0 `skillc2 build` output for the formal release-pdu-session-mas package (release artifact manifest sha256 3725e95f83f51553a96f5ab51ef570796f1afd29c1d4da2b5ddc02ba25a188d4); copied byte-identical from _art-integration/artifacts/release-pdu-session-mas
- `release-pdu-session-mas/skills/release-pdu-session-mas/compiled/request-schema/g4/root.json`: ca-skill-compiler v3.0.0 `skillc2 build` output for the formal release-pdu-session-mas package (release artifact manifest sha256 3725e95f83f51553a96f5ab51ef570796f1afd29c1d4da2b5ddc02ba25a188d4); copied byte-identical from _art-integration/artifacts/release-pdu-session-mas
- `release-pdu-session-mas/skills/release-pdu-session-mas/compiled/when.checked.pb`: ca-skill-compiler v3.0.0 `skillc2 build` output for the formal release-pdu-session-mas package (release artifact manifest sha256 3725e95f83f51553a96f5ab51ef570796f1afd29c1d4da2b5ddc02ba25a188d4); copied byte-identical from _art-integration/artifacts/release-pdu-session-mas
- `release-pdu-session-mas/skills/release-pdu-session-mas/compiled/when.types.pb`: ca-skill-compiler v3.0.0 `skillc2 build` output for the formal release-pdu-session-mas package (release artifact manifest sha256 3725e95f83f51553a96f5ab51ef570796f1afd29c1d4da2b5ddc02ba25a188d4); copied byte-identical from _art-integration/artifacts/release-pdu-session-mas
- `skills/modify-pdu-session-mas/SKILL.md`: ca-skills PR #105 (draft) head ca1fe1c8ecf1551aaff1a0c37404871b3d755b67, skills/modify-pdu-session-mas/SKILL.md; copied byte-identical
- `skills/release-pdu-session-mas/SKILL.md`: ca-skills PR #105 (draft) head ca1fe1c8ecf1551aaff1a0c37404871b3d755b67, skills/release-pdu-session-mas/SKILL.md; copied byte-identical

## File digests

```
f73fc58df5c1f7fddb60b8124a7af7790e63d3a0ad2df132fcf06f5b0ee0a073  installed/host-context-1.6.0-CANDIDATE/package.json
a8c98616a6ef8edf409a1f982e8f4e6c183b3caa535bdc73586a4db7db24c8bc  installed/owner-mas-1.6.0/evidence-guarantees.yaml
8fa47d2b9b0e8ac67540ff7c8411415fad11efaaa21f5f5a94e1c69a96e488a5  installed/owner-mas-1.6.0/manifest.json
82b9bae153a3d6d0f70e0f86d9bf0d280d7c71081890643550db9550fe73ab91  installed/owner-mas-1.6.0/tool-catalog.yaml
62f362dfec1e390ef36777a33b273d6399b854d5ec661535ffd517da2e635607  installed/provider-interface-3.0.0/package.json
ec162820ac277702d4d16a3f53d4ad855c179e7c6c5dd58738fe32e932f2a7d1  modify-pdu-session-mas/manifest.json
ba008b3ff2e64fd0f721e62a4159d1068da4c3f8ca432bf40a0414c167013059  modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/ingress-links.json
72f3b40bc5650797f6d449de2ee53f0d8e425b6990644231bb3fc91fc4fa67ac  modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/procedure.json
511ce6d4306cefb5d5e0b71849898d4e734605f9301521242ab810e87e5798de  modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/request-schema/descriptor.json
d1bea62664226e46e0a376db7276da26cff9307a84cc210ab8de76464bfd7c2b  modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/request-schema/g4/resources/1.json
4a5d1d0aa12f05dae9716301c78789a17a93a62642b7e594524e18723ef21c93  modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/request-schema/g4/root.json
9c2c5c6dbe1761b1d283251d8e49139c1f3ed7de354c2344415f4628cf9cb770  modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/when.checked.pb
bc3a10c8d17643c589ee27aad045bf498ee2b774740af75caa97bf2659b48116  modify-pdu-session-mas/skills/modify-pdu-session-mas/compiled/when.types.pb
3725e95f83f51553a96f5ab51ef570796f1afd29c1d4da2b5ddc02ba25a188d4  release-pdu-session-mas/manifest.json
ba008b3ff2e64fd0f721e62a4159d1068da4c3f8ca432bf40a0414c167013059  release-pdu-session-mas/skills/release-pdu-session-mas/compiled/ingress-links.json
3b32d112edc7b37d80b7b640d22a4a2edd2a54db078e6a405991583923e578a4  release-pdu-session-mas/skills/release-pdu-session-mas/compiled/procedure.json
b862b388f58d975d3c49d896cb3927c7f559a39408aa5b8dba1042700684039e  release-pdu-session-mas/skills/release-pdu-session-mas/compiled/request-schema/descriptor.json
5c8367989a5eb54776031fc2f45e53abed4c9e823bda2e9bbf7101954289fcba  release-pdu-session-mas/skills/release-pdu-session-mas/compiled/request-schema/g4/root.json
fd43ed54754c9c8af3a0c07e0e2e860b26f78accb4126064f276c49ef049105b  release-pdu-session-mas/skills/release-pdu-session-mas/compiled/when.checked.pb
0f5ab5a73ea762df5cf58b8624208df9c391606ae4672608d2dbd4fa5b51a364  release-pdu-session-mas/skills/release-pdu-session-mas/compiled/when.types.pb
66a5889987b23b00861240ed216baf489448bb7da4eca54d3b336b650b35991d  skills/modify-pdu-session-mas/SKILL.md
1ef9dd234f57300ee6d558c31d6887fef932c2601b12c53b6f029c1286034766  skills/release-pdu-session-mas/SKILL.md
```
