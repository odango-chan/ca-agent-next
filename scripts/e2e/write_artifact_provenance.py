#!/usr/bin/env python3
"""Write PROVENANCE.md + SHA256SUMS.txt for the committed CA-SL 1.6.0 artifacts.

All digests are computed from the bytes actually committed under this directory.
No artifact byte is written or modified here.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "tests" / "e2e" / "artifacts" / "ca-sl-1.6.0"

SOURCES = {
    "modify-pdu-session-mas/": (
        "ca-skill-compiler v3.0.0 `skillc2 build` output (release binary sha256 "
        "65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342); "
        "copied byte-identical from the artifact integration workspace "
        "_art-integration/artifacts/modify-pdu-session-mas (see "
        "_art-integration/report.md and validation/validation-results.json)"
    ),
    "skills/modify-pdu-session-mas/SKILL.md": (
        "ca-skills PR #105 (draft) head ca1fe1c8ecf1551aaff1a0c37404871b3d755b67, "
        "skills/modify-pdu-session-mas/SKILL.md; copied byte-identical"
    ),
    "release-pdu-session-mas/": (
        "ca-skill-compiler v3.0.0 `skillc2 build` output for the formal "
        "release-pdu-session-mas package (release artifact manifest sha256 "
        "3725e95f83f51553a96f5ab51ef570796f1afd29c1d4da2b5ddc02ba25a188d4); "
        "copied byte-identical from _art-integration/artifacts/"
        "release-pdu-session-mas"
    ),
    "skills/release-pdu-session-mas/SKILL.md": (
        "ca-skills PR #105 (draft) head ca1fe1c8ecf1551aaff1a0c37404871b3d755b67, "
        "skills/release-pdu-session-mas/SKILL.md; copied byte-identical"
    ),
    "installed/owner-mas-1.6.0/": (
        "Owner MAS 1.6.0 publication pinned by ca-client-tools PR #59 contract "
        "contracts/owner/openamsm-mas/1.6.0 (publicationDigest "
        "sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b, "
        "manifestDigest "
        "sha256:8fa47d2b9b0e8ac67540ff7c8411415fad11efaaa21f5f5a94e1c69a96e488a5); "
        "byte-identical copies"
    ),
    "installed/provider-interface-3.0.0/package.json": (
        "official ca-client-tools v3.0.0 Interface Package "
        "ca-client-tools_interface_3.0.0.zip (sha256 "
        "6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319); "
        "package.json copied byte-identical"
    ),
    "installed/host-context-1.6.0-CANDIDATE/package.json": (
        "ca-skills PR #105 (draft) head ca1fe1c8, "
        "contracts/ca-sl-1.6.0/fixtures/host-context-1.6.0-CANDIDATE/package.json; "
        "copied byte-identical"
    ),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_for(relative: str) -> str:
    for prefix, text in SOURCES.items():
        if relative.startswith(prefix):
            return text
    return "(unclassified)"


def main() -> int:
    files = sorted(
        (path for path in ART.rglob("*") if path.is_file()
         and path.name not in {"PROVENANCE.md", "SHA256SUMS.txt"}),
        key=lambda path: path.relative_to(ART).as_posix(),
    )
    sums = "".join(
        f"{sha256(path)}  {path.relative_to(ART).as_posix()}\n" for path in files
    )
    (ART / "SHA256SUMS.txt").write_text(sums, encoding="utf-8")

    lines = [
        "# Provenance of the committed CA-SL 1.6.0 artifacts",
        "",
        "These files are **generated artifacts**. They are not hand-written and no",
        "byte was edited after generation. Every digest below is computed from the",
        "bytes committed in this directory.",
        "",
        "| item | value |",
        "|---|---|",
        "| Skill source | odango-chan/ca-skills PR #105 (draft, OPEN) head "
        "`ca1fe1c8ecf1551aaff1a0c37404871b3d755b67` |",
        "| Language release | CA-SL 1.6.0 |",
        "| Compiler | ca-skill-compiler release `v3.0.0` (tag object "
        "`8108593e8978aa979a7c86f5cdd8cdf244b47760`, commit "
        "`15935d345f153e7898a59089480131145109b27a`) |",
        "| Compiler binary | `skillc2_v3.0.0_windows_amd64.exe` sha256 "
        "`65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342` |",
        "| Artifact API | `connectionagent.io/compiler-artifact/2` |",
        "| Owner publication | `urn:openamsm:mas:tool-contracts` 1.6.0, "
        "publicationDigest `sha256:630e8206157344b21fc42cb58dc4322f3c6fc5da4b8ed99fd743f2b8eefa061b` |",
        "| Provider Interface Package | `ca-client-tools v3.0.0`, zip sha256 "
        "`6f7f98d5f3b50ea8b286962be560ee4576d0f9689ce106bc6f37854d7493c319` |",
        "",
        "The three formal artifacts were independently validated against Host PR",
        "#217 by `_art-integration/validation/validate_artifacts.py`; see",
        "`_art-integration/report.md` (modify: FORMAL_ARTIFACT_READY) and",
        "`_art-integration/validation/validation-results.json`.",
        "",
        "## File origins",
        "",
    ]
    for path in files:
        relative = path.relative_to(ART).as_posix()
        lines.append(f"- `{relative}`: {source_for(relative)}")
    lines += ["", "## File digests", "", "```", sums.rstrip("\n"), "```", ""]
    (ART / "PROVENANCE.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote PROVENANCE.md and SHA256SUMS.txt for {len(files)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
