#!/usr/bin/env bash
# M2 Host-driven live E2E driver: real ca-agent-next Host -> real Provider ->
# real Owner (OpenAMSM MAS 1.6.0 lab), one real PDU session, one QoS Modify.
#
# The Host runtime (ProcedureRunner -> ActionBoundary -> MutationGateway ->
# PluginManager -> StdioProviderV2Driver) runs in WSL because the Provider
# executable is a Linux binary and the lab SBI/PFCP endpoints live on WSL
# loopback aliases. The repository's unittest gates run with the repo Windows
# venv separately (`uv run python -m unittest ...`).
#
# Usage: run-m2-host-owner.sh [--keep-running] [--no-release]
set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd -- "$HERE/../.." && pwd -P)"
LAB="$HERE/lab"
ENVROOT=${ENVROOT:-/tmp/env-main}
OUT=${OUT:-$REPO/artifacts/acceptance/20261208-m2-host-owner}
WORK=${WORK:-/tmp/m2-host-owner}
PROVIDER_BIN=${PROVIDER_BIN:-/tmp/provider-live/ca-client-tools}
MOCK_AMF=${MOCK_AMF:-/tmp/m1-20261208/evidence/run-02/tools/mock-amf-linux}
VENV_PY=${VENV_PY:-/home/z00587616/d3-run/venv-h2/bin/python}
PYTHON=${PYTHON:-python3}
TOKEN=${OPENAMSM_ORCH_TOKEN:-change-me}
QUERY_TOKEN=${OPENAMSM_QUERY_TOKEN:-change-me}
MAS_ORIGIN=${MAS_ORIGIN:-http://10.30.20.4:7777}
SMF_STATE=${SMF_STATE:-http://10.30.20.4:9090/pdu-info}
UPF_METRICS=${UPF_METRICS:-http://10.30.20.7:9090/metrics}
SUPI=${SUPI:-imsi-999700000000001}
PSI=${PSI:-6}
SESSION_REF=${SESSION_REF:-host-m2-session-20261208}
RECEIPTS_DIR=${RECEIPTS_DIR:-/tmp/m2-host-owner/receipts}
EXPECTED_OWNER_BUILD_IDENTITY=sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b
EXPECTED_SIDECAR_SHA=bcd838a8e8b7e77de58a17cbd3435cc0be5b2ce72da4ae74be352453a817a3b3
KEEP_RUNNING=0

while (($#)); do
  case "$1" in
    --keep-running) KEEP_RUNNING=1; shift ;;
    *) echo "[FAIL] unknown argument: $1" >&2; exit 2 ;;
  esac
done

mkdir -p "$OUT" "$WORK" "$RECEIPTS_DIR"
chmod 777 "$RECEIPTS_DIR"
RUNLOG="$OUT/run.log"
: > "$RUNLOG"
say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$RUNLOG"; }
fail() {
  say "FAIL: $*"
  printf 'FAIL: %s\n' "$*" > "$OUT/run-outcome.txt"
  [ -f "$ENVROOT/.runtime/state/log/smf.log" ] && cp "$ENVROOT/.runtime/state/log/smf.log" "$OUT/smf.log.failure" 2>/dev/null || true
  cleanup
  exit 1
}
cleanup_soft() {
  for pidfile in tcpdump.pid mock-amf.pid nw-agent.pid; do
    if [ -s "$WORK/$pidfile" ]; then
      kill "$(cat "$WORK/$pidfile")" 2>/dev/null || true
      rm -f "$WORK/$pidfile"
    fi
  done
  pkill -f 'tcpdump -i lo .*port 8805' 2>/dev/null || true
  pkill -f 'server.py --host 127.0.0.1 --port 18091' 2>/dev/null || true
  pkill -f 'mock-amf-linux run' 2>/dev/null || true
}
cleanup() {
  cleanup_soft
  if [ "$KEEP_RUNNING" = "0" ]; then
    ( cd "$ENVROOT" && sudo ./bin/env-openamsm stop --profile local ) >>"$RUNLOG" 2>&1 || true
    rm -f "$ENVROOT/.runtime/state/run/"*.json 2>/dev/null || true
    ( cd "$ENVROOT" && ENV_OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN" ./bin/env-openamsm configure --profile local ) >>"$RUNLOG" 2>&1 || true
  fi
}
trap cleanup EXIT INT TERM

# ---------------------------------------------------------------------------
say "=== 0. preflight, pins and Host artifact verification ==="
for cmd in curl jq tshark tcpdump "$PYTHON" sudo ss; do
  command -v "$cmd" >/dev/null 2>&1 || fail "missing command: $cmd"
done
[ -x "$PROVIDER_BIN" ] || fail "Provider binary missing: $PROVIDER_BIN"
[ -x "$MOCK_AMF" ] || fail "Mock AMF binary missing: $MOCK_AMF"
[ -x "$VENV_PY" ] || fail "NW-Agent venv python missing: $VENV_PY"
[ -d "$ENVROOT" ] || fail "env-openamsm root missing: $ENVROOT"

{
  echo "run_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "host_runtime_python=$("$PYTHON" -V 2>&1) (WSL; Provider binary is ELF)"
  echo "repo=$REPO"
  echo "host_head=$(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "envroot=$ENVROOT"
  echo "provider_bin=$PROVIDER_BIN"
  echo "mock_amf=$MOCK_AMF"
  echo "mas_origin=$MAS_ORIGIN"
  echo "orch_token=<lab-orch-token>"
  echo "supi=$SUPI psi=$PSI session_ref=$SESSION_REF"
  echo "receipts_dir=$RECEIPTS_DIR"
  echo "uname=$(uname -a)"
  echo "go=$(go version 2>&1)"
  echo "python=$(python3 -V 2>&1)"
} > "$OUT/environment.txt"
cat "$OUT/environment.txt" | tee -a "$RUNLOG" >/dev/null

sha256sum "$PROVIDER_BIN" > "$OUT/provider-sha256.txt"
go version -m "$PROVIDER_BIN" > "$OUT/provider-buildinfo.txt" 2>&1 || true
sha256sum "$MOCK_AMF" > "$OUT/mock-amf-sha256.txt"

bash "$LAB/compute-owner-identity.sh" "$ENVROOT" > "$OUT/owner-build-identity.txt" 2>&1
OWNER_PATCH_IDENTITY="$(awk -F= '/^patch_identity=/ {print $2}' "$OUT/owner-build-identity.txt")"
[ -n "$OWNER_PATCH_IDENTITY" ] || fail "cannot recompute the Owner build patch identity"
OWNER_BUILD_IDENTITY="sha256:$OWNER_PATCH_IDENTITY"
[ "$OWNER_BUILD_IDENTITY" = "$EXPECTED_OWNER_BUILD_IDENTITY" ] \
  || fail "Owner build identity $OWNER_BUILD_IDENTITY != pinned contract $EXPECTED_OWNER_BUILD_IDENTITY"

SIDECAR="$REPO/tests/e2e/artifacts/provider/runtime-bindings-owner160.yaml"
SIDECAR_SHA="$(sha256sum "$SIDECAR" | awk '{print $1}')"
[ "$SIDECAR_SHA" = "$EXPECTED_SIDECAR_SHA" ] || fail "runtime-bindings sidecar sha mismatch: $SIDECAR_SHA"
{ echo "sidecar_sha256=$SIDECAR_SHA"; echo "sidecar_path=$SIDECAR"; echo "host_fixture_sha256=$(sha256sum "$REPO/tests/fixtures/provider/runtime-bindings-owner160.yaml" | awk '{print $1}')"; } > "$OUT/sidecar-sha256.txt"
( cd "$REPO/tests/e2e/artifacts/ca-sl-1.6.0" && sha256sum -c SHA256SUMS.txt ) > "$OUT/artifacts-sha256-check.txt" 2>&1 \
  || fail "committed CA-SL 1.6.0 artifact digests do not verify"
say "owner build identity: $OWNER_BUILD_IDENTITY"
say "provider sha256: $(cat "$OUT/provider-sha256.txt")"
say "artifact digests: $(grep -c ' OK$' "$OUT/artifacts-sha256-check.txt") files OK"

# ---------------------------------------------------------------------------
say "=== 1. reset lab and render the Scheme C + receipt lab profile ==="
cleanup_soft
sleep 1
( cd "$ENVROOT" && sudo ./bin/env-openamsm stop --profile local ) 2>&1 | tee -a "$RUNLOG" | tail -1
( cd "$ENVROOT" && ENV_OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN" ./bin/env-openamsm configure --profile local ) 2>&1 | tee -a "$RUNLOG" | tail -1
SMF_YAML="$ENVROOT/.runtime/config/openamsm/local/smf.yaml"
cp "$SMF_YAML" "$OUT/smf-baseline.yaml"
OPENAMSM_ORCH_TOKEN="$TOKEN" python3 "$LAB/patch-smf-scheme-c.py" "$SMF_YAML" | tee -a "$RUNLOG"
python3 "$LAB/patch-smf-trace-debug.py" "$SMF_YAML" "$OUT/mas-trace.jsonl" | tee -a "$RUNLOG"
grep -qF 'plan_provider: agent_step' "$SMF_YAML" || fail "Scheme C plan_provider not applied"
cp "$SMF_YAML" "$OUT/smf-config-used.yaml"

say "=== 2. start the real OpenAMSM stack with durable-receipt environment ==="
rm -rf "$RECEIPTS_DIR"; mkdir -p "$RECEIPTS_DIR"; chmod 777 "$RECEIPTS_DIR"
( cd "$ENVROOT" && sudo env \
    OPENAMSM_MAS_RECEIPT_DIR="$RECEIPTS_DIR" \
    OPENAMSM_BUILD_IDENTITY="$OWNER_BUILD_IDENTITY" \
    ./bin/env-openamsm start --profile local ) > "$WORK/runtime-start.log" 2>&1
tail -2 "$WORK/runtime-start.log" | tee -a "$RUNLOG"
grep -q 'full-5gc processes started' "$WORK/runtime-start.log" || fail "lab stack did not start"

for _ in $(seq 1 150); do
  ss -lnt 2>/dev/null | grep -q '10.30.20.4:9090' && ss -lnt 2>/dev/null | grep -q '10.30.20.200:7777' && break
  sleep 0.2
done
ss -lnt 2>/dev/null | grep -q '10.30.20.4:9090' || fail "SMF metrics listener missing"

SMF_PID="$(python3 -c 'import json;print(json.load(open("'"$ENVROOT"'/.runtime/state/run/smf.json"))["pid"])')"
[ -n "$SMF_PID" ] || fail "cannot read the SMF runtime pid"
{
  echo "smf_pid=$SMF_PID"
  sudo cat "/proc/$SMF_PID/environ" | tr '\0' '\n' | grep -E 'OPENAMSM_(MAS_RECEIPT_DIR|BUILD_IDENTITY)' || true
} > "$OUT/owner-process-environment.txt"
cat "$OUT/owner-process-environment.txt" | tee -a "$RUNLOG" >/dev/null
grep -qF "OPENAMSM_MAS_RECEIPT_DIR=$RECEIPTS_DIR" "$OUT/owner-process-environment.txt" \
  || fail "SMF did not receive OPENAMSM_MAS_RECEIPT_DIR"

SMF_LOG="$ENVROOT/.runtime/state/log/smf.log"
N4_BEFORE=$(grep -c 'PFCP associated \[10.30.20.7\]' "$SMF_LOG" 2>/dev/null || true); N4_BEFORE=${N4_BEFORE:-0}
N4_NOW=$N4_BEFORE
for _ in $(seq 1 300); do
  N4_NOW=$(grep -c 'PFCP associated \[10.30.20.7\]' "$SMF_LOG" 2>/dev/null || true); N4_NOW=${N4_NOW:-0}
  [ "$N4_NOW" -gt "$N4_BEFORE" ] && break
  sleep 0.2
done
[ "$N4_NOW" -gt "$N4_BEFORE" ] || fail "SMF did not PFCP-associate with the UPF"
grep 'PFCP associated \[10.30.20.7\]' "$SMF_LOG" | tail -1 > "$OUT/n4-association.txt"
say "N4: $(cat "$OUT/n4-association.txt")"

say "=== 3. NW-Agent Scheme C facade + Mock AMF session (no UERANSIM) ==="
( cd "$ENVROOT/build/openamsm-source/tools/nw-agent" && \
  OPENAMSM_PLAN_PROVIDER=agent_step \
  OPENAMSM_SMF_SBI_BASE="$MAS_ORIGIN" \
  OPENAMSM_AMF_BASE=http://127.0.0.1:18092 \
  OPENAMSM_ORCH_TOKEN="$TOKEN" \
  OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN" \
  nohup "$VENV_PY" -u server.py --host 127.0.0.1 --port 18091 \
  > "$WORK/nw-agent.log" 2>&1 & echo $! > "$WORK/nw-agent.pid" )
for _ in $(seq 1 100); do timeout 1 bash -c '</dev/tcp/127.0.0.1/18091' 2>/dev/null && break; sleep 0.1; done
timeout 1 bash -c '</dev/tcp/127.0.0.1/18091' 2>/dev/null || fail "NW-Agent did not listen on 18091"

SCENARIO="$LAB/mock-amf-scheme-c-hold.yaml" OUT="$WORK" MOCK="$MOCK_AMF" \
  bash "$LAB/establish-scheme-c-hold.sh" 2>&1 | tee -a "$RUNLOG"
grep -q BARRIER_REACHED "$RUNLOG" || fail "Mock AMF never reached the establish barrier"
cp "$WORK/mock-amf-result.json" "$OUT/mock-amf-result.json" 2>/dev/null || true
cp "$WORK/peer-sessions-at-barrier.json" "$OUT/session-at-barrier.json" 2>/dev/null || true
cp "$WORK/mock-amf.log" "$OUT/mock-amf.log" 2>/dev/null || true

for _ in $(seq 1 50); do
  curl -s --max-time 5 "$SMF_STATE" | grep -q '"pdu_state":"active"' && break
  sleep 0.2
done
curl -s "$SMF_STATE" > "$OUT/pdu-info-at-barrier.json"
curl -s "$UPF_METRICS" > "$OUT/upf-metrics-at-barrier.txt"
grep -q '"pdu_state":"active"' "$OUT/pdu-info-at-barrier.json" || fail "no active PDU session at the barrier"
say "session: $(cat "$OUT/session-at-barrier.json" | head -c 300)"

# ---------------------------------------------------------------------------
say "=== 4. pre-state + PFCP capture, then Host-driven dispatch ==="
curl -s "$SMF_STATE" > "$OUT/pdu-info-pre.json"
curl -s "$UPF_METRICS" > "$OUT/upf-metrics-pre.txt"
wc -c "$SMF_LOG" "$ENVROOT/.runtime/state/log/upf.log" > "$OUT/log-offsets.txt"
sudo tcpdump -i lo -U -w "$OUT/host-mutation-pfcp.pcap" 'udp port 8805' > "$WORK/tcpdump.log" 2>&1 &
echo $! > "$WORK/tcpdump.pid"
sleep 1
sudo test -s "$OUT/host-mutation-pfcp.pcap" || fail "PFCP capture did not start"

export CA_OPENAMSM_MAS_INVOKE_ORIGIN="$MAS_ORIGIN"
export CA_OPENAMSM_ORCH_TOKEN="$TOKEN"
export CA_OPENAMSM_SMF_SBI_ORIGIN="$MAS_ORIGIN"
export CA_OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN"
export PYTHONPATH="$REPO/src"
export M2_PROVIDER_BINARY="$PROVIDER_BIN"

"$PYTHON" "$HERE/m2_host_owner_live.py" \
  --out "$OUT" \
  --supi "$SUPI" --psi "$PSI" --session-ref "$SESSION_REF" \
  --deployment-id urn:connectionagent:deployment:ac-lab \
  --owner-instance-id urn:openamsm:owner-instance:smf-local-wsl \
  > "$OUT/host-run.stdout.json" 2> "$WORK/host-run.stderr.log"
HOST_RC=$?
cp "$WORK/host-run.stderr.log" "$OUT/host-run.stderr.log" 2>/dev/null || true
say "Host driver exit=$HOST_RC"
tail -20 "$OUT/host-run.stdout.json" | tee -a "$RUNLOG"

sleep 1
kill "$(cat "$WORK/tcpdump.pid")" 2>/dev/null || true
rm -f "$WORK/tcpdump.pid"
sleep 0.5

say "=== 5. post-state, PFCP decode, Owner log window ==="
curl -s "$SMF_STATE" > "$OUT/pdu-info-post.json"
curl -s "$UPF_METRICS" > "$OUT/upf-metrics-post.txt"
SMF_OFF=$(awk '$2 ~ /smf\.log$/ {print $1}' "$OUT/log-offsets.txt")
UPF_OFF=$(awk '$2 ~ /upf\.log$/ {print $1}' "$OUT/log-offsets.txt")
tail -c +$((SMF_OFF + 1)) "$SMF_LOG" > "$WORK/smf-window.log"
tail -c +$((UPF_OFF + 1)) "$ENVROOT/.runtime/state/log/upf.log" > "$WORK/upf-window.log"
python3 "$LAB/log-window.py" "$WORK/smf-window.log" > "$OUT/smf-window.txt" 2>/dev/null || cp "$WORK/smf-window.log" "$OUT/smf-window.txt"
grep -E 'MODIFY_UP_SESSION|QOS_DELTA|Updat|QER|MAS' "$OUT/smf-window.txt" > "$OUT/smf-key-lines.txt" 2>/dev/null || true

tshark -r "$OUT/host-mutation-pfcp.pcap" -Y pfcp -T fields \
  -e frame.number -e frame.time_relative -e ip.src -e ip.dst -e pfcp.msg_type -e pfcp.seid \
  > "$OUT/pfcp-messages.tsv" 2>/dev/null || true
tshark -r "$OUT/host-mutation-pfcp.pcap" -Y 'pfcp.msg_type == 52 || pfcp.msg_type == 53' -V \
  > "$OUT/pfcp-update-qer.txt" 2>/dev/null || true
grep -E 'Message Type|Update QER|QER ID|GBR|MBR' "$OUT/pfcp-update-qer.txt" > "$OUT/pfcp-update-qer-summary.txt" 2>/dev/null || true
cat "$OUT/pfcp-update-qer-summary.txt" | tee -a "$RUNLOG" >/dev/null

ORIGINAL_ID="$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));p=d.get("phases",{});print((p.get("full") or p.get("mutation") or {}).get("originalInvocationId") or "")' "$OUT/host-run.json" 2>/dev/null)"
echo "original_invocation_id=$ORIGINAL_ID" > "$OUT/original-invocation-id.txt"
if [ -n "$ORIGINAL_ID" ]; then
  if sudo ls "$RECEIPTS_DIR"/*.json >/dev/null 2>&1; then
    mkdir -p "$OUT/owner-receipts"
    for file in $(sudo ls "$RECEIPTS_DIR"/*.json); do sudo cp "$file" "$OUT/owner-receipts/$(basename "$file")"; done
    sudo chmod 644 "$OUT/owner-receipts"/*.json 2>/dev/null || true
    sudo chown "$(id -u):$(id -g)" "$OUT/owner-receipts"/*.json 2>/dev/null || true
  fi
  curl -s --http2-prior-knowledge --max-time 10 \
    -H 'Content-Type: application/json' -H "x-openamsm-orch-token: $TOKEN" \
    -d "{\"originalInvocationId\":\"$ORIGINAL_ID\",\"deploymentId\":\"urn:connectionagent:deployment:ac-lab\",\"ownerInstanceId\":\"urn:openamsm:owner-instance:smf-local-wsl\",\"ue_identity\":\"$SUPI\",\"psi\":$PSI}" \
    "$MAS_ORIGIN/nsmf-mas-orchestration/v1/receipt" > "$OUT/owner-receipt-direct.json" 2>/dev/null || true
fi

say "=== 6. independent verification (Not the Host receipt) ==="
python3 - "$OUT" "$ORIGINAL_ID" <<'PY'
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
original = sys.argv[2]
host = json.loads((out / "host-run.json").read_text()) if (out / "host-run.json").is_file() else {}
phases = host.get("phases") or {}
phase = phases.get("full") or phases.get("mutation") or {}
receipt = phase.get("ownerReceipt") or {}
commit = phase.get("ownerCommit") or {}
direct = json.loads((out / "owner-receipt-direct.json").read_text()) if (out / "owner-receipt-direct.json").is_file() else {}
direct_receipt = direct.get("receipt") or {}
pdu = json.loads((out / "pdu-info-post.json").read_text()) if (out / "pdu-info-post.json").is_file() else {}
flows = []
if pdu.get("items"):
    flows = ((pdu["items"][0].get("pdu") or [{}])[0].get("qos_flows") or [])
upf = ""
if (out / "upf-metrics-post.txt").is_file():
    for line in (out / "upf-metrics-post.txt").read_text().splitlines():
        if line.startswith("fivegs_upffunction_upf_sessionnbr"):
            upf = line.split()[-1]
qer_text = (out / "pfcp-update-qer-summary.txt").read_text() if (out / "pfcp-update-qer-summary.txt").is_file() else ""
def qer(label):
    for line in qer_text.splitlines():
        if label in line and ":" in line:
            return line.split(":", 1)[1].strip()
    return None
checks = []
def check(name, ok, detail=""):
    checks.append({"check": name, "ok": bool(ok), "detail": detail})

check("host_driver_verdict_pass", host.get("verdict") == "PASS", host.get("failedChecks"))
check("journal_original_invocation_id", bool(phase.get("originalInvocationId")), original)
journal_entries = phase.get("journalEntries") or {}
check("journal_only_the_mutation",
      len(journal_entries) == 1
      and next(iter(journal_entries.values()), {}).get("capability_id")
      == "mas.upn.up.qos.delta",
      {"count": len(journal_entries)})
n1 = host.get("n1Material") or {}
check("host_n1_material_digest",
      n1.get("sha256") == "sha256:21c9f0f9338b929a41a1f5bff833f4b022d9d53f8f0a7ddce9edfc0445581f6b"
      and n1.get("bytes") == 33,
      {"sha256": n1.get("sha256"), "bytes": n1.get("bytes")})
decode = (phase.get("decodeProviderResponse") or {}).get("response") or {}
decode_header = decode.get("header") or {}
check("decode_message_type",
      decode.get("messageType") == "PDU_SESSION_MODIFICATION_REQUEST",
      decode.get("messageType"))
check("decode_psi_pti_raw_length",
      decode_header.get("pduSessionIdentity") == 6
      and isinstance(decode_header.get("procedureTransactionIdentity"), int)
      and decode.get("rawLength") == 33,
      {"psi": decode_header.get("pduSessionIdentity"),
       "pti": decode_header.get("procedureTransactionIdentity"),
       "rawLength": decode.get("rawLength")})
check("provider_decode_request_uses_host_material",
      isinstance(((phase.get("decodeProviderRequest") or {}).get("preparedArguments") or {}).get("n1_sm"), dict),
      ((phase.get("decodeProviderRequest") or {}).get("preparedArguments") or {}).get("n1_sm"))
check("full_procedure_goal_pass",
      phase.get("finalStatus") == "goal-pass",
      [phase.get("finalStatus"), phase.get("finalCode")])
check("journal_dispatch_attempted",
      any(entry.get("dispatch_phase") == "attempted"
          for entry in (phase.get("journalEntries") or {}).values()),
      [value.get("dispatch_phase") for value in (phase.get("journalEntries") or {}).values()])
check("owner_receipt_direct_read_state", direct_receipt.get("state") == "COMMITTED", direct_receipt.get("state"))
check("direct_and_host_receipt_same_id",
      bool(direct_receipt.get("receiptId")) and direct_receipt.get("receiptId") == receipt.get("receiptId"),
      {"direct": direct_receipt.get("receiptId"), "host": receipt.get("receiptId")})
check("receipt_original_invocation_matches_journal",
      direct_receipt.get("originalInvocationId") == original == receipt.get("originalInvocationId"),
      direct_receipt.get("originalInvocationId"))
check("commit_state_committed", commit.get("commitState") == "COMMITTED", commit.get("commitState"))
journal_corr = next((entry.get("transaction", {}).get("correlation_id")
                     for entry in (phase.get("journalEntries") or {}).values()), None)
check("receipt_transaction_correlation_matches_journal",
      (direct_receipt.get("transaction") or {}).get("correlationId") == journal_corr,
      {"receipt": (direct_receipt.get("transaction") or {}).get("correlationId"),
       "journal": journal_corr})
wire_key = None
if (out / "smf-window.txt").is_file():
    import re as _re
    for line in (out / "smf-window.txt").read_text(errors="replace").splitlines():
        if '"idempotencyKey"' in line and original and original in line:
            start = line.find("{")
            text = line[start:] if start >= 0 else ""
            cut = text.find(" (../")
            if cut >= 0:
                text = text[:cut]
            try:
                wire_key = json.loads(text).get("idempotencyKey")
            except Exception:
                wire_key = None
            if wire_key:
                break
check("provider_wire_idempotency_key_prefix",
      isinstance(wire_key, str) and isinstance(journal_corr, str)
      and wire_key.startswith(journal_corr) and len(wire_key) == 64,
      {"wire": wire_key, "journal": journal_corr})
check("full_procedure_entry_node",
      (phase.get("procedureInputBinding") or {}).get("entryNode")
      == "formal start (admit_request)",
      (phase.get("procedureInputBinding") or {}).get("entryNode"))
check("owner_build_identity",
      (direct_receipt.get("owner") or {}).get("buildIdentity")
      == "sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b",
      (direct_receipt.get("owner") or {}).get("buildIdentity"))
check("pfcp_update_qer_52_53",
      qer("UL GBR") == "200" and qer("DL GBR") == "400"
      and qer("UL MBR") == "500" and qer("DL MBR") == "1000",
      {"ulGbr": qer("UL GBR"), "dlGbr": qer("DL GBR"),
       "ulMbr": qer("UL MBR"), "dlMbr": qer("DL MBR")})
check("pdu_info_modified_qos",
      [flow.get("gbr_ul") for flow in flows] == [200000]
      and [flow.get("gbr_dl") for flow in flows] == [400000]
      and [flow.get("mbr_ul") for flow in flows] == [500000]
      and [flow.get("mbr_dl") for flow in flows] == [1000000],
      flows)
check("upf_session_count", upf == "1", upf)
failed = [item for item in checks if not item["ok"]]
verdict = {
    "verdict": "PASS" if not failed else "FAIL",
    "checks": checks,
    "failedChecks": [item["check"] for item in failed],
    "receipt": {"receiptId": receipt.get("receiptId"), "phase": receipt.get("phase"),
                "state": receipt.get("state"), "commitState": commit.get("commitState"),
                "ownerBuildIdentity": (receipt.get("owner") or {}).get("buildIdentity"),
                "originalInvocationId": receipt.get("originalInvocationId")},
}
(out / "independent-verification.json").write_text(json.dumps(verdict, indent=2) + "\n")
print(json.dumps({"verdict": verdict["verdict"], "failedChecks": verdict["failedChecks"]}, indent=2))
sys.exit(0 if not failed else 1)
PY
INDEPENDENT_RC=$?
say "independent verification exit=$INDEPENDENT_RC"

printf 'host_driver_exit=%s\nindependent_verification_exit=%s\n' "$HOST_RC" "$INDEPENDENT_RC" > "$OUT/run-outcome.txt"

say "=== 7. stop lab, restore config, leave WSL clean ==="
cleanup_soft
if [ "$KEEP_RUNNING" = "0" ]; then
  ( cd "$ENVROOT" && sudo ./bin/env-openamsm stop --profile local ) 2>&1 | tee -a "$RUNLOG" | tail -1
  ( cd "$ENVROOT" && ENV_OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN" ./bin/env-openamsm configure --profile local ) >>"$RUNLOG" 2>&1 || true
  trap - EXIT INT TERM
  sleep 1
  ps -eo args | grep -E 'open5gs-|mock-amf-linux|server\.py --host 127\.0\.0\.1 --port 18091|tcpdump -i lo' | grep -v grep > "$OUT/leftover-processes.txt" 2>/dev/null || true
  if [ -s "$OUT/leftover-processes.txt" ]; then say "WARN: leftovers recorded"; fi
fi

say "=== 8. package digests ==="
( cd "$OUT" && find . -type f ! -name SHA256SUMS ! -name run.log -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS ) || true
say "evidence: $OUT"
say "done host_rc=$HOST_RC independent_rc=$INDEPENDENT_RC"
[ "$HOST_RC" -eq 0 ] && [ "$INDEPENDENT_RC" -eq 0 ] || exit 1
exit 0
