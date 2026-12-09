#!/usr/bin/env python3
"""Generate / verify the machine-checkable provenance of the three formal
CA-SL 1.6.0 PDU-Session lifecycle Compiler ``/2`` artifacts.

Issue #224 requires: Skill source commit + per-file SHA-256, the complete
artifacts, the exact Compiler identity, the build commands, and an independent
file-by-file rebuild check. This module makes that checkable without network
access once the JSON is committed:

* the Compiler ``build-request.json`` embeds every build input file as base64,
  so the link *source commit -> build input -> output artifact* can be re-derived
  from archived bytes alone;
* every artifact file and every source file is SHA-256 pinned;
* ``--verify`` recomputes all of it from the committed trees and fails closed.

Tree digest definition (documented in the JSON):
``sha256(concat(f"{sha256}  {path}\\n" for sorted entries))``.

Usage:
  # first time / regeneration (needs the ca-skills checkout + build evidence)
  uv run --no-sync --locked --group dev --extra plugins python \
      scripts/e2e/lab/artifact-provenance.py --generate \
      --root tests/e2e/artifacts/ca-sl-1.6.0 \
      --source-checkout .agent-tmp/ca-skills-41c19872 \
      --build-evidence-source .agent-tmp/skill-validation/artifacts \
      --rebuild-summary .agent-tmp/provenance-rebuild/rebuild-summary.json \
      --compiler-binary /path/to/skillc2_v3.0.0_windows_amd64.exe

  # runtime / independent verification
  uv run --no-sync --locked --group dev --extra plugins python \
      scripts/e2e/lab/artifact-provenance.py --verify \
      --root tests/e2e/artifacts/ca-sl-1.6.0 \
      --compiler-binary /path/to/skillc2_v3.0.0_windows_amd64.exe \
      --out artifacts/acceptance/<run>/provenance/artifact-provenance-verify.json
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
import sys
from pathlib import Path

SCHEMA_VERSION = 1
SKILLS = (
    "establish-pdu-session-mas",
    "modify-pdu-session-mas",
    "release-pdu-session-mas",
)
BUILD_EVIDENCE_FILES = (
    "build-request.json",
    "build-result.json",
    "check-result.json",
    "verify-result.json",
)
LANGUAGE_TARGET = "connectionagent.io/v1.6.0"
LANGUAGE_RELEASE = "CA-SL 1.6.0"
ARTIFACT_API = "connectionagent.io/compiler-artifact/2"
COMPILER = {
    "name": "ca-skill-compiler",
    "version": "3.0.0",
    "commit": "15935d345f153e7898a59089480131145109b27a",
    "tagObject": "8108593e8978aa979a7c86f5cdd8cdf244b47760",
    "releaseTag": "v3.0.0",
    "releaseUrl": "https://github.com/odango-chan/ca-skill-compiler/releases/tag/v3.0.0",
    "binaryName": "skillc2_v3.0.0_windows_amd64.exe",
    "binarySha256": "65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342",
    "buildCommand": "skillc2 <check|build|verify> --request <build-request.json> --out <dir>",
}
SKILL_SOURCE = {
    "repo": "odango-chan/ca-skills",
    "pullRequest": 105,
    "state": "OPEN/DRAFT (candidate, not a release)",
    "commit": "41c19872dbc93231bcd31df2e8a509f1eceaf21a",
    "baseCommit": "8f5679afe4bc434333ec6e028f7bf7f06b199c1b",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_digest(entries: list[dict]) -> str:
    payload = "".join(f"{item['sha256']}  {item['path']}\n" for item in entries)
    return sha256_bytes(payload.encode("utf-8"))


def collect_tree(root: Path, *, strip_prefix: Path | None = None) -> list[dict]:
    if not root.is_dir():
        raise SystemExit(f"ARTIFACT_PROVENANCE_INVALID: tree missing: {root}")
    entries: list[dict] = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(strip_prefix) if strip_prefix else path.relative_to(root)
        entries.append(
            {
                "path": rel.as_posix(),
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
        )
    if not entries:
        raise SystemExit(f"ARTIFACT_PROVENANCE_INVALID: empty tree: {root}")
    return entries


def canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def build_evidence_digest(files: list[dict]) -> str:
    return tree_digest(files)


def decoded_build_inputs(build_request: dict) -> list[dict]:
    entries = []
    for item in build_request.get("files") or []:
        raw = base64.b64decode(item["bytes"], validate=True)
        entries.append(
            {
                "path": item["path"],
                "sha256": sha256_bytes(raw),
                "bytes": len(raw),
            }
        )
    return sorted(entries, key=lambda row: row["path"])


def skill_provenance(
    skill: str,
    *,
    root: Path,
    source_checkout: Path,
    build_evidence_source: Path,
    rebuild_summary: dict,
) -> dict:
    source_dir = source_checkout / "skills" / skill
    if not source_dir.is_dir():
        raise SystemExit(f"ARTIFACT_PROVENANCE_INVALID: source skill missing: {source_dir}")
    source_files = collect_tree(source_dir, strip_prefix=source_checkout)
    artifact_dir = root / skill
    artifact_files = collect_tree(artifact_dir)

    evidence_dir = root / "build-evidence" / skill
    evidence_dir.mkdir(parents=True, exist_ok=True)
    copied_evidence = []
    for name in BUILD_EVIDENCE_FILES:
        source_file = build_evidence_source / skill / name
        if not source_file.is_file():
            raise SystemExit(
                f"ARTIFACT_PROVENANCE_INVALID: build evidence missing: {source_file}"
            )
        shutil.copyfile(source_file, evidence_dir / name)
        copied_evidence.append(
            {
                "path": name,
                "sha256": sha256_file(evidence_dir / name),
                "bytes": (evidence_dir / name).stat().st_size,
            }
        )

    build_request = load_json(evidence_dir / "build-request.json")
    build_result = load_json(evidence_dir / "build-result.json")
    check_result = load_json(evidence_dir / "check-result.json")
    verify_result = load_json(evidence_dir / "verify-result.json")

    api = build_request.get("apiVersion")
    if api != "connectionagent.io/compiler-build-request/2":
        raise SystemExit(
            f"ARTIFACT_PROVENANCE_INVALID: {skill}: build-request apiVersion={api!r}"
        )
    if build_request.get("languageTarget") != LANGUAGE_TARGET:
        raise SystemExit(
            f"ARTIFACT_PROVENANCE_INVALID: {skill}: languageTarget mismatch"
        )
    if not (build_result.get("success") is True
            and check_result.get("success") is True
            and verify_result.get("success") is True):
        raise SystemExit(f"ARTIFACT_PROVENANCE_INVALID: {skill}: build/check/verify not success")

    build_inputs = decoded_build_inputs(build_request)
    source_by_path = {row["path"]: row for row in source_files}
    mismatched = [
        row["path"]
        for row in build_inputs
        if row["path"] not in source_by_path
        or source_by_path[row["path"]]["sha256"] != row["sha256"]
    ]
    if mismatched:
        raise SystemExit(
            "ARTIFACT_PROVENANCE_INVALID: build inputs do not match the pinned "
            f"source commit for {skill}: {mismatched}"
        )

    artifact_paths = {row["path"] for row in artifact_files}
    if "manifest.json" not in artifact_paths:
        raise SystemExit(f"ARTIFACT_PROVENANCE_INVALID: {skill}: manifest.json missing")
    output_files = [row["path"] for row in build_result.get("outputFiles") or []]
    missing_outputs = [path for path in output_files if path not in artifact_paths]
    if missing_outputs:
        raise SystemExit(
            f"ARTIFACT_PROVENANCE_INVALID: {skill}: build outputs absent from tree: "
            f"{missing_outputs}"
        )
    extra_outputs = sorted(
        path
        for path in artifact_paths
        if path != "manifest.json" and path not in set(output_files)
    )
    if extra_outputs:
        raise SystemExit(
            f"ARTIFACT_PROVENANCE_INVALID: {skill}: unexpected artifact files not in "
            f"build result: {extra_outputs}"
        )

    summary = rebuild_summary.get(skill) or {}
    if summary.get("status") != "VERIFIED":
        raise SystemExit(
            f"ARTIFACT_PROVENANCE_INVALID: {skill}: deterministic independent rebuild "
            f"is not VERIFIED (status={summary.get('status')!r})"
        )
    run_digests = summary.get("runDigests") or []
    if not run_digests:
        raise SystemExit(
            f"ARTIFACT_PROVENANCE_INVALID: {skill}: no independent rebuild run digests "
            "were supplied (deterministic rebuild is unproven)"
        )
    if len(set(run_digests)) != 1:
        raise SystemExit(
            f"ARTIFACT_PROVENANCE_INVALID: {skill}: rebuild digests differ: {run_digests}"
        )
    if run_digests[0] != tree_digest(artifact_files):
        raise SystemExit(
            f"ARTIFACT_PROVENANCE_INVALID: {skill}: deterministic rebuild digest "
            f"{run_digests[0]} != archived artifact tree digest "
            f"{tree_digest(artifact_files)}"
        )

    return {
        "name": skill,
        "source": {
            **SKILL_SOURCE,
            "sourcePrefix": f"skills/{skill}",
            "files": source_files,
            "fileCount": len(source_files),
            "treeDigest": tree_digest(source_files),
        },
        "buildInputs": {
            "apiVersion": api,
            "languageTarget": build_request.get("languageTarget"),
            "files": build_inputs,
            "fileCount": len(build_inputs),
            "treeDigest": tree_digest(build_inputs),
            "resolvedDependencies": build_request.get("resolvedDependencies"),
        },
        "artifact": {
            "api": ARTIFACT_API,
            "files": artifact_files,
            "fileCount": len(artifact_files),
            "treeDigest": tree_digest(artifact_files),
            "buildOutputFiles": build_result.get("outputFiles"),
            "dependencyClosure": build_result.get("dependencyClosure"),
        },
        "buildEvidence": {
            "files": copied_evidence,
            "treeDigest": build_evidence_digest(copied_evidence),
            "check": {"success": check_result.get("success"),
                      "diagnostics": check_result.get("diagnostics")},
            "build": {"success": build_result.get("success"),
                      "diagnostics": build_result.get("diagnostics")},
            "verify": {"success": verify_result.get("success"),
                       "diagnostics": verify_result.get("diagnostics")},
        },
        "deterministicRebuild": summary,
    }


def generate(args) -> int:
    root = Path(args.root).resolve()
    source_checkout = Path(args.source_checkout).resolve()
    build_evidence_source = Path(args.build_evidence_source).resolve()
    rebuild_summary = (
        load_json(Path(args.rebuild_summary).resolve())
        if args.rebuild_summary
        else {}
    )
    if rebuild_summary.get("skills"):
        rebuild_summary = rebuild_summary["skills"]
    skills = [
        skill_provenance(
            skill,
            root=root,
            source_checkout=source_checkout,
            build_evidence_source=build_evidence_source,
            rebuild_summary=rebuild_summary,
        )
        for skill in SKILLS
    ]
    document = {
        "schemaVersion": SCHEMA_VERSION,
        "purpose": "Issue #224 artifact provenance: source commit -> Compiler /2 build "
                   "input -> artifact, fully SHA-256 pinned and offline re-checkable.",
        "generator": {
            "script": "scripts/e2e/lab/artifact-provenance.py",
            "sourceContent": "canonical git-blob (LF) bytes of the pinned commit passed as "
                             "--source-checkout; a CRLF working-tree checkout yields different "
                             "source digests and must not be used",
            "buildEvidence": "the Stage-M executed Compiler /2 request/result files; every "
                             "embedded build input is compared to source.files",
            "deterministicRebuild": "two independent builds with the pinned Compiler binary; "
                                    "each run digest must equal the archived tree digest",
        },
        "treeDigestAlgorithm": "sha256(concat(f'{sha256}  {path}\\n' for sorted entries))",
        "languageTarget": LANGUAGE_TARGET,
        "languageRelease": LANGUAGE_RELEASE,
        "artifactApi": ARTIFACT_API,
        "compiler": COMPILER,
        "skillSource": SKILL_SOURCE,
        "skills": skills,
    }
    out = root / "ARTIFACT-PROVENANCE.json"
    out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "GENERATED", "path": str(out),
                      "skills": {row["name"]: row["artifact"]["treeDigest"]
                                 for row in skills}}, indent=2))
    return 0


def verify(root: Path, compiler_binary: Path | None) -> dict:
    problems: list[str] = []
    manifest = root / "ARTIFACT-PROVENANCE.json"
    if not manifest.is_file():
        raise SystemExit(f"ARTIFACT_PROVENANCE_INVALID: missing {manifest}")
    document = load_json(manifest)

    if document.get("schemaVersion") != SCHEMA_VERSION:
        problems.append(f"schemaVersion={document.get('schemaVersion')!r}")
    if document.get("languageTarget") != LANGUAGE_TARGET:
        problems.append("languageTarget mismatch")
    compiler = document.get("compiler") or {}
    for field in ("version", "commit", "tagObject", "binarySha256", "buildCommand"):
        if not compiler.get(field):
            problems.append(f"compiler.{field} missing")
    if compiler.get("binarySha256") != COMPILER["binarySha256"]:
        problems.append("compiler.binarySha256 != pinned release asset")
    if compiler_binary is not None:
        if not compiler_binary.is_file():
            problems.append(f"compiler binary missing: {compiler_binary}")
        else:
            actual = sha256_file(compiler_binary)
            if actual != COMPILER["binarySha256"]:
                problems.append(
                    f"compiler binary sha256 {actual} != pinned "
                    f"{COMPILER['binarySha256']}"
                )
            if compiler_binary.name != COMPILER["binaryName"]:
                problems.append(
                    f"compiler binary name {compiler_binary.name!r} != "
                    f"{COMPILER['binaryName']!r}"
                )

    source_commit = (document.get("skillSource") or {}).get("commit") or ""
    if len(source_commit) != 40 or any(c not in "0123456789abcdef" for c in source_commit):
        problems.append(f"skillSource.commit not a 40-hex SHA: {source_commit!r}")

    skills = document.get("skills") or []
    names = [row.get("name") for row in skills]
    if names != list(SKILLS):
        problems.append(f"skills list mismatch: {names}")

    for row in skills:
        skill = row.get("name")
        source = row.get("source") or {}
        artifact = row.get("artifact") or {}
        evidence = row.get("buildEvidence") or {}
        try:
            artifact_files = collect_tree(root / skill)
        except SystemExit as error:
            problems.append(str(error))
            continue
        if tree_digest(artifact_files) != artifact.get("treeDigest"):
            problems.append(f"{skill}: artifact tree digest mismatch")
        if artifact_files != artifact.get("files"):
            problems.append(f"{skill}: artifact file manifest mismatch")
        if source.get("commit") != source_commit:
            problems.append(f"{skill}: source commit differs from skillSource.commit")
        if source.get("treeDigest") != tree_digest(source.get("files") or []):
            problems.append(f"{skill}: source tree digest self-inconsistent")

        evidence_dir = root / "build-evidence" / skill
        if not evidence_dir.is_dir():
            problems.append(f"{skill}: build-evidence dir missing")
            continue
        actual_evidence = collect_tree(evidence_dir)
        if actual_evidence != evidence.get("files"):
            problems.append(f"{skill}: build evidence files mismatch")
        if tree_digest(actual_evidence) != evidence.get("treeDigest"):
            problems.append(f"{skill}: build evidence tree digest mismatch")
        try:
            build_request = load_json(evidence_dir / "build-request.json")
            build_result = load_json(evidence_dir / "build-result.json")
            check_result = load_json(evidence_dir / "check-result.json")
            verify_result = load_json(evidence_dir / "verify-result.json")
        except (OSError, ValueError) as error:
            problems.append(f"{skill}: unreadable build evidence ({error})")
            continue
        if build_request.get("apiVersion") != "connectionagent.io/compiler-build-request/2":
            problems.append(f"{skill}: build-request apiVersion mismatch")
        if build_request.get("languageTarget") != LANGUAGE_TARGET:
            problems.append(f"{skill}: build-request languageTarget mismatch")
        build_inputs = decoded_build_inputs(build_request)
        if build_inputs != (row.get("buildInputs") or {}).get("files"):
            problems.append(f"{skill}: decoded build inputs != recorded build inputs")
        if tree_digest(build_inputs) != (row.get("buildInputs") or {}).get("treeDigest"):
            problems.append(f"{skill}: build input tree digest mismatch")
        source_by_path = {item["path"]: item for item in source.get("files") or []}
        for item in build_inputs:
            recorded = source_by_path.get(item["path"])
            if recorded is None or recorded["sha256"] != item["sha256"]:
                problems.append(
                    f"{skill}: build input {item['path']} does not match the pinned "
                    "source commit"
                )
        if not (build_result.get("success") is True
                and check_result.get("success") is True
                and verify_result.get("success") is True):
            problems.append(f"{skill}: compiler build/check/verify not success")
        artifact_paths = {item["path"] for item in artifact_files}
        for output in build_result.get("outputFiles") or []:
            if output.get("path") not in artifact_paths:
                problems.append(
                    f"{skill}: build output {output.get('path')} absent from artifact tree"
                )
        rebuild = row.get("deterministicRebuild") or {}
        if rebuild.get("status") != "VERIFIED":
            problems.append(f"{skill}: deterministic rebuild not VERIFIED")
        run_digests = rebuild.get("runDigests") or []
        if not run_digests:
            problems.append(f"{skill}: no independent rebuild run digests recorded")
        if run_digests and len(set(run_digests)) != 1:
            problems.append(f"{skill}: rebuild digests differ")
        if run_digests and run_digests[0] != artifact.get("treeDigest"):
            problems.append(
                f"{skill}: rebuild digest does not equal the archived artifact tree digest"
            )
        if run_digests and run_digests[0] != tree_digest(artifact_files):
            problems.append(
                f"{skill}: archived artifact tree does not equal the rebuild output"
            )

    result = {
        "status": "PASS" if not problems else "ARTIFACT_PROVENANCE_INVALID",
        "root": str(root),
        "schemaVersion": document.get("schemaVersion"),
        "compiler": compiler,
        "skillSourceCommit": source_commit,
        "skills": {
            row.get("name"): {
                "sourceTreeDigest": (row.get("source") or {}).get("treeDigest"),
                "artifactTreeDigest": (row.get("artifact") or {}).get("treeDigest"),
                "fileCount": (row.get("artifact") or {}).get("fileCount"),
                "deterministicRebuild": (row.get("deterministicRebuild") or {}).get("status"),
            }
            for row in skills
        },
        "problems": problems,
    }
    return result


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--generate", action="store_true")
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--root", required=True)
    parser.add_argument("--source-checkout")
    parser.add_argument("--build-evidence-source")
    parser.add_argument("--rebuild-summary")
    parser.add_argument("--compiler-binary")
    parser.add_argument("--out")
    args = parser.parse_args(argv)

    if args.generate:
        missing = [
            name
            for name in ("source_checkout", "build_evidence_source", "rebuild_summary")
            if not getattr(args, name)
        ]
        if missing:
            raise SystemExit(
                "ARTIFACT_PROVENANCE_INVALID: --generate requires "
                + ", ".join("--" + name.replace("_", "-") for name in missing)
            )
        return generate(args)

    root = Path(args.root).resolve()
    compiler_binary = Path(args.compiler_binary).resolve() if args.compiler_binary else None
    result = verify(root, compiler_binary)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
