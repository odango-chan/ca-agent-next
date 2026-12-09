#!/usr/bin/env python3
"""Independent provenance verifier for the SR-010 Stage-M lifecycle evidence.

Issue #224 requires an independent check that Source, Artifact, Compiler, Host,
Provider, Plugin, Mock AMF and Owner identities and the evidence SHA256SUMS all
match the pinned run, without trusting the run's own finalizer. This script
re-derives everything from bytes:

* the evidence index (``SHA256SUMS``) is recomputed file by file;
* the executed Host HEAD / worktree state is re-read from the captured git
  probe and the recorded patch digest is recomputed;
* every archived Compiler ``/2`` artifact tree and every embedded build input
  is re-hashed and cross-checked against the pinned Skill source commit;
* the Component identities are compared to ``provenance-pins.json`` and, when
  the live binary paths are supplied, re-hashed from the executed binary bytes;
* the per-dimension semantics status is machine-checked so a PASS in one
  dimension can never mask a BLOCKED/NOT_RUN in another (Issues #222/#223/#225).

Exit code 0 only when every check passes. ``PROVENANCE_INCOMPLETE`` otherwise.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import sys
from pathlib import Path

SKILLS = (
    "establish-pdu-session-mas",
    "modify-pdu-session-mas",
    "release-pdu-session-mas",
)
# Report files written by the verifier itself and the run log are not part of
# the indexed evidence set: the verifier may run before/after the final index
# without invalidating SHA256SUMS. They are still readable evidence reports.
EXCLUDED_FROM_INDEX = {
    "SHA256SUMS",
    "run.log",
    "provenance/verification.txt",
    "provenance/provenance-verification.json",
    "provenance/verification-sums.json",
}
REQUIRED_FILES = (
    "environment.txt",
    "host-create-full-run.json",
    "host-run-modify.json",
    "release-host-run.json",
    "owner-build-identity.txt",
    "provider-sha256.txt",
    "provider-buildinfo.txt",
    "mock-amf-sha256.txt",
    "plugin-sha256.txt",
    "sidecar-sha256.txt",
    "independent-verification.json",
    "provenance.json",
    "semantics-status.json",
    "provenance/host/summary.txt",
    "provenance/host/head.txt",
    "provenance/ARTIFACT-PROVENANCE.json",
    "provenance/problems.txt",
    "SHA256SUMS",
)
HOST_PROBLEM_MARKERS = ("PROVENANCE_INCOMPLETE",)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def tree_digest(entries: list[dict]) -> str:
    payload = "".join(f"{item['sha256']}  {item['path']}\n" for item in entries)
    return sha256_bytes(payload.encode("utf-8"))


def collect_tree(root: Path) -> list[dict]:
    entries = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        entries.append(
            {
                "path": path.relative_to(root).as_posix(),
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
        )
    return entries


def load_json(path: Path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def parse_kv(path: Path) -> dict:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line:
            key, _, value = line.partition("=")
            values.setdefault(key.strip(), value.strip())
    return values


def parse_sha256sums(path: Path) -> tuple[dict, list[str]]:
    entries: dict[str, str] = {}
    problems: list[str] = []
    if not path.is_file():
        return entries, [f"missing {path}"]
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        if "  " not in line:
            problems.append(f"malformed SHA256SUMS line: {line!r}")
            continue
        digest, _, name = line.partition("  ")
        name = name.strip()
        if name.startswith("./"):
            name = name[2:]
        entries[name] = digest.strip()
    return entries, problems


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


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--pins", required=True)
    parser.add_argument("--out")
    parser.add_argument("--provider-binary")
    parser.add_argument("--plugin-binary")
    parser.add_argument("--plugin-manifest")
    parser.add_argument("--mock-amf-binary")
    parser.add_argument("--compiler-binary")
    parser.add_argument("--sidecar")
    parser.add_argument("--envroot")
    parser.add_argument("--compute-owner-identity")
    parser.add_argument("--sums-only", action="store_true",
                        help="only verify the final SHA256SUMS index (used after the "
                             "final index is written; report files are not indexed)")
    args = parser.parse_args(argv)

    evidence = Path(args.evidence).resolve()
    pins = load_json(Path(args.pins).resolve())
    checks: list[dict] = []

    def check(name: str, ok: bool, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    if not isinstance(pins, dict):
        print(json.dumps({"status": "PROVENANCE_INCOMPLETE",
                          "problems": ["pins file unreadable"]}, indent=2))
        return 1

    def verify_sums() -> None:
        check("sha256sums:index-present", (evidence / "SHA256SUMS").is_file())
        sums, sum_problems = parse_sha256sums(evidence / "SHA256SUMS")
        for problem in sum_problems:
            check(f"sha256sums:{problem}", False)
        for rel, digest in sums.items():
            path = evidence / rel
            if not path.is_file():
                check(f"sha256sums:missing:{rel}", False)
                continue
            actual = sha256_file(path)
            check(f"sha256sums:{rel}", actual == digest,
                  "" if actual == digest else f"{actual} != {digest}")
        on_disk = {
            path.relative_to(evidence).as_posix()
            for path in evidence.rglob("*")
            if path.is_file()
        }
        uncovered = sorted(on_disk - set(sums) - EXCLUDED_FROM_INDEX)
        check("sha256sums:covers-every-evidence-file", not uncovered, uncovered)

    if args.sums_only:
        verify_sums()
        # The index-only mode must not pass vacuously on an empty/truncated
        # package: require a plausible entry count and the core evidence files.
        index, _ = parse_sha256sums(evidence / "SHA256SUMS")
        required = {
            "environment.txt",
            "provenance.json",
            "semantics-status.json",
            "host-create-full-run.json",
            "host-run-modify.json",
            "release-host-run.json",
            "provenance/ARTIFACT-PROVENANCE.json",
            "provenance/host/summary.txt",
        }
        check("sha256sums:minimum-entry-count", len(index) >= 100, len(index))
        check("sha256sums:required-files-indexed",
              required <= set(index), sorted(required - set(index)))
        failed = [row for row in checks if not row["ok"]]
        result = {
            "status": "PASS" if not failed else "PROVENANCE_INCOMPLETE",
            "mode": "sums-only",
            "evidence": str(evidence),
            "checks": checks,
            "failedChecks": [row["check"] for row in failed],
        }
        if args.out:
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        return 0 if not failed else 1

    # --- evidence presence --------------------------------------------------
    for rel in REQUIRED_FILES:
        check(f"present:{rel}", (evidence / rel).is_file(), str(evidence / rel))

    verify_sums()

    # --- Host provenance ----------------------------------------------------
    host_summary = parse_kv(evidence / "provenance/host/summary.txt")
    head_file = (evidence / "provenance/host/head.txt").read_text(
        encoding="utf-8").strip() if (evidence / "provenance/host/head.txt").is_file() else ""
    environment = parse_kv(evidence / "environment.txt")
    prov = load_json(evidence / "provenance.json") or {}
    host = prov.get("host") or {}
    head = str(host.get("head") or "")
    is_sha = len(head) == 40 and all(c in "0123456789abcdef" for c in head)
    check("host:head-is-40-hex", is_sha, head)
    check("host:head-file-agrees", head_file == head, {"file": head_file, "json": head})
    check("host:environment-head-agrees", environment.get("host_head") == head,
          environment.get("host_head"))
    check("host:head-is-not-pr-head-guess", head != "", head)
    check("host:repo-recorded", bool(host.get("repo")), host.get("repo"))
    check("host:branch-recorded", bool(host.get("branch")), host.get("branch"))
    check("host:remote-recorded", bool(host.get("remote")), host.get("remote"))
    patch_path = evidence / "provenance/host/worktree.patch"
    if patch_path.is_file():
        actual_patch = sha256_file(patch_path)
        check("host:worktree-patch-sha256",
              host.get("patchSha256") == actual_patch,
              {"recorded": host.get("patchSha256"), "actual": actual_patch})
        recorded_bytes = host.get("patchBytes")
        check("host:worktree-patch-bytes",
              recorded_bytes is not None
              and int(recorded_bytes) == patch_path.stat().st_size,
              {"recorded": recorded_bytes,
               "actual": patch_path.stat().st_size})
    dirty = host.get("trackedDirty")
    check("host:tracked-dirty-recorded", isinstance(dirty, int), dirty)
    if isinstance(dirty, int) and dirty > 0:
        check("host:dirty-worktree-patch-archived",
              bool(host.get("patchSha256")) and patch_path.is_file(),
              host.get("patchSha256"))
    runtime_view = host.get("runtimeView") or {}
    check("host:runtime-view-recorded",
          isinstance(runtime_view.get("trackedDirty"), int)
          and isinstance(runtime_view.get("eolOnly"), bool),
          runtime_view)
    check("host:runtime-view-eol-only-measured",
          runtime_view.get("eolOnly") is True
          or runtime_view.get("trackedDirty") == 0,
          runtime_view)
    if runtime_view.get("eolOnly") is True and runtime_view.get("trackedDirty", 0) > 0:
        rv_sha = str(runtime_view.get("patchSha256") or "")
        rv_bytes = runtime_view.get("patchBytes")
        check("host:runtime-view-eol-diff-digest-recorded",
              len(rv_sha) == 64 and all(c in "0123456789abcdef" for c in rv_sha),
              rv_sha)
        check("host:runtime-view-eol-diff-bytes-recorded",
              isinstance(rv_bytes, int) and rv_bytes > 0, rv_bytes)
        eol_patch = evidence / "provenance/host/wsl-diff-ignore-eol.patch"
        check("host:runtime-view-content-diff-empty",
              eol_patch.is_file() and eol_patch.stat().st_size == 0,
              eol_patch.stat().st_size if eol_patch.is_file() else "missing")
    problems_text = ""
    problems_path = evidence / "provenance/problems.txt"
    if problems_path.is_file():
        problems_text = problems_path.read_text(encoding="utf-8", errors="replace")
    check("host:no-provenance-problems",
          not any(marker in problems_text for marker in HOST_PROBLEM_MARKERS),
          problems_text.strip().splitlines()[:5])
    check("provenance:complete-flag", prov.get("complete") is True,
          prov.get("incompleteReasons"))

    # --- Compiler /2 artifact provenance -----------------------------------
    artifact_doc = load_json(evidence / "provenance/ARTIFACT-PROVENANCE.json") or {}
    check("artifacts:language-target",
          artifact_doc.get("languageTarget") == pins.get("languageTarget"))
    source_commit = (artifact_doc.get("skillSource") or {}).get("commit")
    check("artifacts:skill-source-commit-pinned",
          source_commit == (pins.get("skillSource") or {}).get("commit"),
          {"recorded": source_commit,
           "pinned": (pins.get("skillSource") or {}).get("commit")})
    compiler = artifact_doc.get("compiler") or {}
    pinned_compiler = pins.get("compiler") or {}
    for field in ("version", "commit", "tagObject", "binarySha256"):
        check(f"artifacts:compiler-{field}",
              compiler.get(field) == pinned_compiler.get(field),
              {"recorded": compiler.get(field), "pinned": pinned_compiler.get(field)})
    artifact_rows = {row.get("name"): row for row in artifact_doc.get("skills") or []}
    check("artifacts:three-formal-artifacts", set(artifact_rows) == set(SKILLS),
          sorted(artifact_rows))
    for skill in SKILLS:
        row = artifact_rows.get(skill) or {}
        archived = evidence / "provenance/artifacts" / skill
        if not archived.is_dir():
            check(f"artifacts:{skill}:tree-archived", False, str(archived))
            continue
        files = collect_tree(archived)
        check(f"artifacts:{skill}:tree-digest",
              tree_digest(files) == (row.get("artifact") or {}).get("treeDigest"),
              {"recorded": (row.get("artifact") or {}).get("treeDigest"),
               "actual": tree_digest(files)})
        check(f"artifacts:{skill}:file-manifest",
              files == (row.get("artifact") or {}).get("files"))
        check(f"artifacts:{skill}:manifest-present",
              (archived / "manifest.json").is_file())
        check(f"artifacts:{skill}:checked-expr-present",
              (archived / f"skills/{skill}/compiled/when.checked.pb").is_file())
        source_files = (row.get("source") or {}).get("files") or []
        check(f"artifacts:{skill}:source-tree-digest",
              tree_digest(source_files) == (row.get("source") or {}).get("treeDigest"))
        check(f"artifacts:{skill}:source-commit",
              (row.get("source") or {}).get("commit") == source_commit)
        evidence_dir = evidence / "provenance/build-evidence" / skill
        if not evidence_dir.is_dir():
            check(f"artifacts:{skill}:build-evidence-present", False)
            continue
        build_request = load_json(evidence_dir / "build-request.json") or {}
        build_result = load_json(evidence_dir / "build-result.json") or {}
        inputs = decoded_build_inputs(build_request)
        check(f"artifacts:{skill}:build-inputs-match-source",
              inputs == (row.get("buildInputs") or {}).get("files")
              and all(
                  any(src["path"] == item["path"] and src["sha256"] == item["sha256"]
                      for src in source_files)
                  for item in inputs
              ),
              [item["path"] for item in inputs])
        check(f"artifacts:{skill}:build-success", build_result.get("success") is True)
        rebuild = row.get("deterministicRebuild") or {}
        check(f"artifacts:{skill}:deterministic-rebuild-verified",
              rebuild.get("status") == "VERIFIED"
              and len(set(rebuild.get("runDigests") or [])) == 1,
              rebuild.get("status"))

    # --- Component identities ----------------------------------------------
    recorded_components = prov.get("components") or {}
    pinned_components = pins.get("components") or {}

    def component_check(name: str, key: str, pinned: dict, live: str | None,
                        live_kind: str = "sha256") -> None:
        recorded = recorded_components.get(name) or {}
        pinned_value = pinned.get(key)
        recorded_value = recorded.get(key)
        check(f"component:{name}:{key}",
              bool(pinned_value) and bool(recorded_value)
              and recorded_value == pinned_value,
              {"recorded": recorded_value, "pinned": pinned_value})
        if live:
            path = Path(live)
            if path.is_file():
                actual = sha256_file(path)
                check(f"component:{name}:{key}-recomputed", actual == pinned.get(key),
                      {"actual": actual, "pinned": pinned.get(key)})
            else:
                check(f"component:{name}:live-binary-present", False, live)

    provider = pinned_components.get("provider") or {}
    plugin = pinned_components.get("plugin") or {}
    mock_amf = pinned_components.get("mockAmf") or {}
    owner = pinned_components.get("owner") or {}
    sidecar = pinned_components.get("sidecar") or {}
    component_check("provider", "commit", provider, None)
    component_check("provider", "binarySha256", provider, args.provider_binary)
    component_check("plugin", "commit", plugin, None)
    component_check("plugin", "binarySha256", plugin, args.plugin_binary)
    component_check("plugin", "manifestSha256", plugin, args.plugin_manifest)
    component_check("mockAmf", "commit", mock_amf, None)
    component_check("mockAmf", "binarySha256", mock_amf, args.mock_amf_binary)
    component_check("owner", "buildIdentity", owner, None)
    component_check("owner", "patchIdentity", owner, None)
    component_check("sidecar", "sha256", sidecar, args.sidecar)
    if args.compiler_binary:
        component_check("compiler", "binarySha256", pinned_compiler, args.compiler_binary)

    # Owner identity is recomputed from the pinned upstream tree + patch chain
    # when the lab root is available; the receipt build identity must agree.
    if args.envroot and args.compute_owner_identity:
        try:
            completed = subprocess.run(
                ["bash", args.compute_owner_identity, args.envroot],
                capture_output=True, text=True, timeout=600, check=False,
            )
            values = {}
            for line in completed.stdout.splitlines():
                if "=" in line:
                    key, _, value = line.partition("=")
                    values[key.strip()] = value.strip()
            expected_identity = f"sha256:{values.get('patch_identity', '')}"
            check("owner:identity-recomputed", expected_identity == owner.get("buildIdentity"),
                  {"recomputed": expected_identity,
                   "pinned": owner.get("buildIdentity")})
            check("owner:upstream-tree-recomputed",
                  values.get("source.tree_sha256") == owner.get("upstreamTreeSha256"),
                  values.get("source.tree_sha256"))
        except (OSError, subprocess.SubprocessError) as error:
            check("owner:identity-recomputed", False, f"{type(error).__name__}: {error}")

    receipts_dir = evidence / "owner-receipts"
    receipt_files = sorted(receipts_dir.glob("*.json")) if receipts_dir.is_dir() else []
    check("receipts:captured", len(receipt_files) > 0, len(receipt_files))
    receipt_bad = []
    receipt_identity_bad = []
    for path in receipt_files:
        receipt = load_json(path) or {}
        if not (receipt.get("phase") == "TERMINAL"
                and receipt.get("state") == "COMMITTED"
                and ((receipt.get("commit") or {}).get("commitState") == "COMMITTED")):
            receipt_bad.append(path.name)
        if ((receipt.get("owner") or {}).get("buildIdentity")
                != owner.get("buildIdentity")):
            receipt_identity_bad.append(path.name)
    check("receipts:all-terminal-committed", not receipt_bad, receipt_bad)
    check("receipts:all-owner-build-identity-pinned",
          not receipt_identity_bad, receipt_identity_bad)

    # --- Per-dimension semantics status ------------------------------------
    semantics = load_json(evidence / "semantics-status.json") or {}
    dimensions = semantics.get("dimensions") or {}
    expected_dimensions = {
        "business_side_effects",
        "product_predicate",
        "decode_data_consumption",
        "plugin_ingress",
        "provenance",
    }
    check("semantics:all-dimensions-reported",
          expected_dimensions <= set(dimensions), sorted(dimensions))
    for name in sorted(expected_dimensions & set(dimensions)):
        row = dimensions[name] if isinstance(dimensions[name], dict) else {}
        check(f"semantics:{name}:has-status", bool(row.get("status")), row.get("status"))
        check(f"semantics:{name}:has-issue-or-evidence",
              bool(row.get("issue") or row.get("evidence")), row)
        if name != "business_side_effects" and name != "provenance":
            check(f"semantics:{name}:not-overclaimed",
                  row.get("status") != "PASS",
                  {"status": row.get("status"), "issue": row.get("issue")})
    check("semantics:provenance-status-consistent",
          (dimensions.get("provenance") or {}).get("status")
          == ("PASS" if prov.get("complete") is True else "PROVENANCE_INCOMPLETE"),
          (dimensions.get("provenance") or {}).get("status"))

    failed = [row for row in checks if not row["ok"]]
    verdict = "PASS" if not failed else "PROVENANCE_INCOMPLETE"
    result = {
        "status": verdict,
        "evidence": str(evidence),
        "pins": str(Path(args.pins).resolve()),
        "checks": checks,
        "failedChecks": [row["check"] for row in failed],
        "contracts": {
            "languageTarget": artifact_doc.get("languageTarget"),
            "skillSourceCommit": source_commit,
            "compiler": compiler,
            "hostHead": head,
        },
    }
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
