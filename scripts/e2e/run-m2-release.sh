#!/usr/bin/env bash
# M2 round-5: Host-driven RELEASE Procedure E2E against the real lab.
#
# Real Host (ProcedureRunner -> ActionBoundary -> MutationGateway -> PluginManager
# -> StdioProviderV2Driver) drives the formal CA-SL 1.6.0 release Procedure across
# the real AMF-side events (0xD1 release request, 0xD4 release complete, N2 release
# response), through a minimal harness h2c Nsmf UpdateSMContext facade, with all
# seven owner mutations executed by the real Provider against the real OpenAMSM.
#
# Usage: run-m2-release.sh [--keep-running]
set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd -- "$HERE/../.." && pwd -P)"
LAB="$HERE/lab"
ENVROOT=${ENVROOT:-/tmp/env-main}
OUT=${OUT:-$REPO/artifacts/acceptance/20261208-m2-host-release}
WORK=${WORK:-/tmp/m2-release-work}
PROVIDER_BIN=${PROVIDER_BIN:-/tmp/provider-live/ca-client-tools}
MOCK_AMF=${MOCK_AMF:-/tmp/m1-20261208/evidence/run-02/tools/mock-amf-linux}
NW_VENV=${NW_VENV:-/home/z00587616/d3-run/venv-h2/bin/python}
PYTHON=${PYTHON:-$NW_VENV}
TOKEN=${OPENAMSM_ORCH_TOKEN:-change-me}
QUERY_TOKEN=${OPENAMSM_QUERY_TOKEN:-change-me}
MAS_ORIGIN=${MAS_ORIGIN:-http://10.30.20.4:7777}
SMF_STATE=${SMF_STATE:-http://10.30.20.4:9090/pdu-info}
SMF_METRICS=${SMF_METRICS:-http://10.30.20.4:9090/metrics}
UPF_METRICS=${UPF_METRICS:-http://10.30.20.7:9090/metrics}
SUPI=${SUPI:-imsi-999700000000001}
PSI=${PSI:-6}
RECEIPTS_DIR=${RECEIPTS_DIR:-/tmp/m2-host-release/receipts}
EXPECTED_OWNER_BUILD_IDENTITY=sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b
EXPECTED_SIDECAR_SHA=bcd838a8e8b7e77de58a17cbd3435cc0be5b2ce72da4ae74be352453a817a3b3
KEEP_RUNNING=0
while (($#)); do
  case "$1" in
    --keep-running) KEEP_RUNNING=1; shift ;;
    *) echo "[FAIL] unknown argument: $1" >&2; exit 2 ;;
  esac
done

rm -rf "$WORK" "$OUT"; mkdir -p "$OUT" "$WORK" "$RECEIPTS_DIR"
chmod 777 "$RECEIPTS_DIR"
RUNLOG="$OUT/run.log"; : > "$RUNLOG"
say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$RUNLOG"; }
fail() {
  say "FAIL: $*"
  printf 'FAIL: %s\n' "$*" > "$OUT/run-outcome.txt"
  [ -f "$ENVROOT/.runtime/state/log/smf.log" ] && cp "$ENVROOT/.runtime/state/log/smf.log" "$OUT/smf.log.failure" 2>/dev/null || true
  cleanup; exit 1
}
cleanup_soft() {
  for pidfile in tcpdump.pid mock-amf.pid nw-agent.pid facade.pid; do
    [ -s "$WORK/$pidfile" ] && { kill "$(cat "$WORK/$pidfile")" 2>/dev/null || true; rm -f "$WORK/$pidfile"; }
  done
  pkill -f 'tcpdump -i lo .*port 8805' 2>/dev/null || true
  pkill -f 'server.py --host 127.0.0.1 --port 18091' 2>/dev/null || true
  pkill -f 'm2_host_release_live.py' 2>/dev/null || true
  [ -s "$WORK/scp-new.pid" ] && { sudo kill "$(cat "$WORK/scp-new.pid")" 2>/dev/null || true; rm -f "$WORK/scp-new.pid"; }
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

say "=== 0. preflight, pins and artifact verification ==="
for cmd in curl jq tshark tcpdump sudo ss; do command -v "$cmd" >/dev/null || fail "missing $cmd"; done
[ -x "$PROVIDER_BIN" ] || fail "Provider binary missing"
[ -x "$MOCK_AMF" ] || fail "Mock AMF missing"
[ -x "$PYTHON" ] || fail "Host python missing: $PYTHON"
{
  echo "run_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "host_runtime_python=$("$PYTHON" -V 2>&1) (WSL)"
  echo "repo=$REPO"
  echo "host_head=$(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "envroot=$ENVROOT"
  echo "provider_bin=$PROVIDER_BIN"
  echo "mock_amf=$MOCK_AMF"; sha256sum "$MOCK_AMF"
  echo "mas_origin=$MAS_ORIGIN"
  echo "orch_token=<lab-orch-token>"
  echo "supi=$SUPI psi=$PSI receipts_dir=$RECEIPTS_DIR"
  echo "uname=$(uname -a)"; echo "go=$(go version 2>&1)"
} > "$OUT/environment.txt"
cat "$OUT/environment.txt" | tee -a "$RUNLOG" >/dev/null
sha256sum "$PROVIDER_BIN" > "$OUT/provider-sha256.txt"
go version -m "$PROVIDER_BIN" > "$OUT/provider-buildinfo.txt" 2>&1 || true

bash "$LAB/compute-owner-identity.sh" "$ENVROOT" > "$OUT/owner-build-identity.txt" 2>&1
OWNER_PATCH_IDENTITY="$(awk -F= '/^patch_identity=/ {print $2}' "$OUT/owner-build-identity.txt")"
[ -n "$OWNER_PATCH_IDENTITY" ] || fail "cannot recompute Owner build identity"
OWNER_BUILD_IDENTITY="sha256:$OWNER_PATCH_IDENTITY"
[ "$OWNER_BUILD_IDENTITY" = "$EXPECTED_OWNER_BUILD_IDENTITY" ] \
  || fail "Owner build identity $OWNER_BUILD_IDENTITY != pinned contract"
SIDECAR="$REPO/tests/e2e/artifacts/provider/runtime-bindings-owner160.yaml"
SIDECAR_SHA="$(sha256sum "$SIDECAR" | awk '{print $1}')"
[ "$SIDECAR_SHA" = "$EXPECTED_SIDECAR_SHA" ] || fail "sidecar sha mismatch"
echo "sidecar_sha256=$SIDECAR_SHA" > "$OUT/sidecar-sha256.txt"
( cd "$REPO/tests/e2e/artifacts/ca-sl-1.6.0" && sha256sum -c SHA256SUMS.txt ) > "$OUT/artifacts-sha256-check.txt" 2>&1 \
  || fail "artifact digests do not verify"
say "owner build identity: $OWNER_BUILD_IDENTITY"
say "artifact digests: $(grep -c ' OK$' "$OUT/artifacts-sha256-check.txt") files OK"

say "=== 1. reset lab and render the Scheme C + receipt profile ==="
cleanup_soft; sleep 1
( cd "$ENVROOT" && sudo ./bin/env-openamsm stop --profile local ) 2>&1 | tee -a "$RUNLOG" | tail -1
( cd "$ENVROOT" && ENV_OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN" ./bin/env-openamsm configure --profile local ) 2>&1 | tee -a "$RUNLOG" | tail -1
SMF_YAML="$ENVROOT/.runtime/config/openamsm/local/smf.yaml"
cp "$SMF_YAML" "$OUT/smf-baseline.yaml"
OPENAMSM_ORCH_TOKEN="$TOKEN" python3 "$LAB/patch-smf-scheme-c.py" "$SMF_YAML" | tee -a "$RUNLOG"
python3 "$LAB/patch-smf-trace-debug.py" "$SMF_YAML" "$OUT/mas-trace.jsonl" | tee -a "$RUNLOG"
grep -qF 'plan_provider: agent_step' "$SMF_YAML" || fail "Scheme C not applied"
cp "$SMF_YAML" "$OUT/smf-config-used.yaml"

say "=== 2. start the real OpenAMSM stack (identity-matched, real receipts) ==="
rm -rf "$RECEIPTS_DIR"; mkdir -p "$RECEIPTS_DIR"; chmod 777 "$RECEIPTS_DIR"
( cd "$ENVROOT" && sudo env \
    OPENAMSM_MAS_RECEIPT_DIR="$RECEIPTS_DIR" \
    OPENAMSM_BUILD_IDENTITY="$OWNER_BUILD_IDENTITY" \
    ./bin/env-openamsm start --profile local ) > "$WORK/runtime-start.log" 2>&1
tail -2 "$WORK/runtime-start.log" | tee -a "$RUNLOG"
grep -q 'full-5gc processes started' "$WORK/runtime-start.log" || fail "lab did not start"
for _ in $(seq 1 150); do
  ss -lnt 2>/dev/null | grep -q '10.30.20.4:9090' && break; sleep 0.2
done
SMF_PID="$(python3 -c 'import json;print(json.load(open("'"$ENVROOT"'/.runtime/state/run/smf.json"))["pid"])')"
{
  echo "smf_pid=$SMF_PID"
  sudo cat "/proc/$SMF_PID/environ" | tr '\0' '\n' | grep -E 'OPENAMSM_(MAS_RECEIPT_DIR|BUILD_IDENTITY)' || true
} > "$OUT/owner-process-environment.txt"
grep -qF "OPENAMSM_MAS_RECEIPT_DIR=$RECEIPTS_DIR" "$OUT/owner-process-environment.txt" \
  || fail "SMF did not receive the receipt dir"
SMF_LOG="$ENVROOT/.runtime/state/log/smf.log"
N4_BEFORE=$(grep -c 'PFCP associated \[10.30.20.7\]' "$SMF_LOG" 2>/dev/null || true); N4_BEFORE=${N4_BEFORE:-0}
for _ in $(seq 1 300); do
  N4_NOW=$(grep -c 'PFCP associated \[10.30.20.7\]' "$SMF_LOG" 2>/dev/null || true); N4_NOW=${N4_NOW:-0}
  [ "$N4_NOW" -gt "$N4_BEFORE" ] && break; sleep 0.2
done
[ "${N4_NOW:-0}" -gt "$N4_BEFORE" ] || fail "SMF did not PFCP-associate with UPF"

say "=== 3. establish the real session (NW-Agent Scheme C), then swap in the Host facade ==="
( cd "$ENVROOT/build/openamsm-source/tools/nw-agent" && \
  OPENAMSM_PLAN_PROVIDER=agent_step OPENAMSM_SMF_SBI_BASE="$MAS_ORIGIN" \
  OPENAMSM_AMF_BASE=http://127.0.0.1:18092 OPENAMSM_ORCH_TOKEN="$TOKEN" \
  OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN" \
  nohup "$NW_VENV" -u server.py --host 127.0.0.1 --port 18091 \
  > "$WORK/nw-agent.log" 2>&1 & echo $! > "$WORK/nw-agent.pid" )
for _ in $(seq 1 100); do timeout 1 bash -c '</dev/tcp/127.0.0.1/18091' 2>/dev/null && break; sleep 0.1; done
timeout 1 bash -c '</dev/tcp/127.0.0.1/18091' 2>/dev/null || fail "NW-Agent not listening"
SCENARIO="$LAB/mock-amf-release-hold.yaml" OUT="$WORK" MOCK="$MOCK_AMF" \
  bash "$LAB/establish-scheme-c-hold.sh" 2>&1 | tee -a "$RUNLOG"
grep -q BARRIER_REACHED "$RUNLOG" || fail "session establish barrier not reached"
cp "$WORK/mock-amf-result.json" "$OUT/mock-amf-result-at-barrier.json" 2>/dev/null || true
cp "$WORK/peer-sessions-at-barrier.json" "$OUT/session-at-barrier.json" 2>/dev/null || true
curl -s "$SMF_STATE" > "$OUT/pdu-info-at-barrier.json"
curl -s "$UPF_METRICS" > "$OUT/upf-metrics-at-barrier.txt"
grep -q '"pdu_state":"active"' "$OUT/pdu-info-at-barrier.json" || fail "no active session"
say "session: $(cat "$OUT/session-at-barrier.json" | head -c 260)"

say "=== 4. pre-state + PFCP capture, swap facade, release the barrier ==="
curl -s "$SMF_STATE" > "$OUT/pdu-info-pre.json"
curl -s "$UPF_METRICS" > "$OUT/upf-metrics-pre.txt"
wc -c "$SMF_LOG" "$ENVROOT/.runtime/state/log/upf.log" > "$OUT/log-offsets.txt"
sudo tcpdump -i lo -U -w "$OUT/release-pfcp.pcap" 'udp port 8805' > "$WORK/tcpdump.log" 2>&1 &
echo $! > "$WORK/tcpdump.pid"; sleep 1
sudo test -s "$OUT/release-pfcp.pcap" || fail "PFCP capture did not start"

kill "$(cat "$WORK/nw-agent.pid")" 2>/dev/null || true; rm -f "$WORK/nw-agent.pid"
for _ in $(seq 1 100); do ss -lnt 2>/dev/null | grep -q '127.0.0.1:18091' || break; sleep 0.1; done
pkill -f 'server.py --host 127.0.0.1 --port 18091' 2>/dev/null || true
sleep 0.5
export CA_OPENAMSM_MAS_INVOKE_ORIGIN="$MAS_ORIGIN"
export CA_OPENAMSM_ORCH_TOKEN="$TOKEN"
export CA_OPENAMSM_SMF_SBI_ORIGIN="$MAS_ORIGIN"
export CA_OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN"
export PYTHONPATH="$REPO/src:$HERE"
export M2_PROVIDER_BINARY="$PROVIDER_BIN"
rm -f "$OUT/release-host-run.json" "$OUT/release-host.stdout.json"
nohup "$PYTHON" -u "$HERE/m2_host_release_live.py" --out "$OUT" \
  --supi "$SUPI" --psi "$PSI" --pti 1 --sm-context-ref 1 \
  --session-ref host-m2-release-session-20261208 \
  > "$OUT/release-host.stdout.json" 2> "$WORK/release-host.stderr.log" &
echo $! > "$WORK/facade.pid"
for _ in $(seq 1 150); do timeout 1 bash -c '</dev/tcp/127.0.0.1/18091' 2>/dev/null && break; sleep 0.1; done
timeout 1 bash -c '</dev/tcp/127.0.0.1/18091' 2>/dev/null || { cp "$WORK/release-host.stderr.log" "$OUT/release-host.stderr.log" 2>/dev/null; fail "Host facade not listening on 18091"; }
# SCP is a relay: it may still hold a pooled HTTP/2 connection to the killed
# NW-Agent on 127.0.0.1:18091. Restarting SCP forces a fresh connection to the
# Host facade for the release exchange (the lab NFs re-register with the NRF).
SCP_PID="$(python3 -c 'import json;print(json.load(open("'"$ENVROOT"'/.runtime/state/run/scp.json"))["pid"])')"
say "restarting SCP (old pid=$SCP_PID) so the facade gets a fresh connection"
sudo kill -TERM "$SCP_PID" 2>/dev/null || true
for _ in $(seq 1 100); do ps -p "$SCP_PID" >/dev/null 2>&1 || break; sleep 0.1; done
sudo env LD_LIBRARY_PATH="$ENVROOT/.runtime/install/lib" \
  nohup "$ENVROOT/.runtime/install/bin/open5gs-scpd" \
  -c "$ENVROOT/.runtime/config/openamsm/local/scp.yaml" \
  > /dev/null 2>&1 < /dev/null &
echo $! > "$WORK/scp-new.pid"
for _ in $(seq 1 150); do
  ss -lnt 2>/dev/null | grep -q '10.30.20.200:7777' && break; sleep 0.2
done
ss -lnt 2>/dev/null | grep -q '10.30.20.200:7777' || fail "SCP did not restart"
# Give the restarted SCP time to re-establish its NF service clients (PCF is
# needed by the r-pa release step, whose Owner round trip is bounded).
sleep 8
curl -sS --http2-prior-knowledge -X POST -H 'Content-Type: application/json' -d '{}' \
  http://127.0.0.1:18092/mock-amf/v1/continue > "$OUT/continue-response.json" 2>/dev/null || true
say "barrier released; waiting for the Host-driven release exchange"
FACADE_DONE=0
for _ in $(seq 1 600); do
  if [ -s "$OUT/release-host-run.json" ]; then FACADE_DONE=1; break; fi
  if ! kill -0 "$(cat "$WORK/facade.pid")" 2>/dev/null; then FACADE_DONE=1; break; fi
  sleep 0.5
done
[ "$FACADE_DONE" = "1" ] || fail "Host facade did not finish the release exchange"
sleep 1
kill "$(cat "$WORK/facade.pid")" 2>/dev/null || true; rm -f "$WORK/facade.pid"
cp "$WORK/release-host.stderr.log" "$OUT/release-host.stderr.log" 2>/dev/null || true
cp "$WORK/nw-agent.log" "$OUT/nw-agent-during-establish.log" 2>/dev/null || true
kill "$(cat "$WORK/tcpdump.pid")" 2>/dev/null || true; rm -f "$WORK/tcpdump.pid"; sleep 0.5
cp "$WORK/mock-amf-result.json" "$OUT/mock-amf-result.json" 2>/dev/null || true
cp "$LAB/mock-amf-release-hold.yaml" "$OUT/mock-amf-scenario.yaml" 2>/dev/null || true
cp "$WORK/mock-amf.log" "$OUT/mock-amf.log" 2>/dev/null || true
[ -s "$OUT/release-host-run.json" ] || fail "no Host release evidence written"

say "=== 5. independent state: PFCP, SMF, UPF, pdu-info ==="
curl -s "$SMF_STATE" > "$OUT/pdu-info-post.json"
curl -s "$UPF_METRICS" > "$OUT/upf-metrics-post.txt"
curl -s "$SMF_METRICS" > "$OUT/smf-metrics-post.txt"
for _ in $(seq 1 100); do grep -q '\[Removed\] Number of SMF-Sessions is now 0' "$SMF_LOG" && break; sleep 0.2; done
SMF_OFF=$(awk '$2 ~ /smf\.log$/ {print $1}' "$OUT/log-offsets.txt")
tail -c +$((SMF_OFF + 1)) "$SMF_LOG" > "$WORK/smf-window.log"
python3 "$LAB/log-window.py" "$WORK/smf-window.log" > "$OUT/smf-window.txt" 2>/dev/null || cp "$WORK/smf-window.log" "$OUT/smf-window.txt"
grep -E '\[Removed\]|release|RELEASE|DELETE|Deleted|Session Deletion|MAS' "$OUT/smf-window.txt" > "$OUT/smf-key-lines.txt" 2>/dev/null || true
grep -c '\[Removed\] Number of SMF-Sessions is now 0' "$OUT/smf-window.txt" > "$OUT/smf-sessions-removed-count.txt" 2>/dev/null || echo 0 > "$OUT/smf-sessions-removed-count.txt"
tshark -r "$OUT/release-pfcp.pcap" -Y pfcp -T fields \
  -e frame.number -e frame.time_relative -e ip.src -e ip.dst -e pfcp.msg_type -e pfcp.seid \
  > "$OUT/pfcp-messages.tsv" 2>/dev/null || true
tshark -r "$OUT/release-pfcp.pcap" -Y 'pfcp.msg_type == 54 || pfcp.msg_type == 55' -V \
  > "$OUT/pfcp-delete.txt" 2>/dev/null || true
grep -E 'Message Type|Session Deletion|F-SEID|SEID|Cause' "$OUT/pfcp-delete.txt" > "$OUT/pfcp-delete-summary.txt" 2>/dev/null || true

say "=== 6. per-mutation direct Owner receipts + independent verification ==="
python3 - "$OUT" > "$WORK/receipt-ids.tsv" <<'PY'
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
host = json.loads((out / "release-host-run.json").read_text())
for row in host.get("mutations") or []:
    print(row["capabilityId"] + "\t" + row["originalInvocationId"])
PY
: > "$WORK/direct-receipts.jsonl"
while IFS=$'\t' read -r capability invocation; do
  [ -n "$capability" ] || continue
  safe="$(printf '%s' "$capability" | tr '.' '_')"
  response="$WORK/receipt-$safe.json"
  curl -sS --http2-prior-knowledge --max-time 10 \
    -H 'Content-Type: application/json' -H "x-openamsm-orch-token: $TOKEN" \
    -d "{\"originalInvocationId\":\"$invocation\",\"deploymentId\":\"urn:connectionagent:deployment:ac-lab\",\"ownerInstanceId\":\"urn:openamsm:owner-instance:smf-local-wsl\",\"ue_identity\":\"$SUPI\",\"psi\":$PSI}" \
    "$MAS_ORIGIN/nsmf-mas-orchestration/v1/receipt" > "$response" 2>"$WORK/receipt-$safe.err" || true
  cp "$response" "$OUT/owner-receipt-$safe.json" 2>/dev/null || true
  python3 - "$response" "$capability" "$invocation" >> "$WORK/direct-receipts.jsonl" <<'PY'
import json
import sys
from pathlib import Path

path, capability, invocation = sys.argv[1], sys.argv[2], sys.argv[3]
try:
    doc = json.loads(Path(path).read_text())
    receipt = doc.get("receipt") or {}
except Exception as error:  # noqa: BLE001
    receipt = {"error": f"{type(error).__name__}: {error}"}
print(json.dumps({"capabilityId": capability,
                  "originalInvocationId": invocation,
                  "receipt": receipt}))
PY
done < "$WORK/receipt-ids.tsv"
python3 - "$WORK/direct-receipts.jsonl" "$OUT" <<'PY'
import json
import sys
from pathlib import Path

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines() if line.strip()]
Path(sys.argv[2], "owner-receipts-direct.json").write_text(
    json.dumps(rows, indent=2) + "\n")
PY

python3 - "$OUT" <<'PY'
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
def read(name):
    path = out / name
    return json.loads(path.read_text()) if path.is_file() else None
host = read("release-host-run.json") or {}
direct = read("owner-receipts-direct.json") or []
pdu = read("pdu-info-post.json") or {}
upf = ""
if (out / "upf-metrics-post.txt").is_file():
    for line in (out / "upf-metrics-post.txt").read_text().splitlines():
        if line.startswith("fivegs_upffunction_upf_sessionnbr"):
            upf = line.split()[-1]
smf_removed = (out / "smf-sessions-removed-count.txt")
smf_removed_count = int(smf_removed.read_text().strip() or 0) if smf_removed.is_file() else 0
pfcp = (out / "pfcp-delete-summary.txt").read_text() if (out / "pfcp-delete-summary.txt").is_file() else ""
mutations = host.get("mutations") or []
checks = []
def check(name, ok, detail=""):
    checks.append({"check": name, "ok": bool(ok), "detail": detail})

check("host_procedure_verdict", host.get("verdict") == "PASS", host.get("failure"))
check("seven_mutations", len(mutations) == 7, len(mutations))
for row in mutations:
    receipt = row.get("receipt") or {}
    commit = row.get("commit") or {}
    check(f"host_receipt_committed:{row['capabilityId']}",
          receipt.get("phase") == "TERMINAL" and receipt.get("state") == "COMMITTED"
          and commit.get("commitState") == "COMMITTED"
          and commit.get("originalInvocationId") == row["originalInvocationId"]
          and row.get("committed"), receipt.get("receiptId"))
for row in direct:
    capability = row["capabilityId"]
    receipt = row.get("receipt") or {}
    host_row = next((m for m in mutations if m["capabilityId"] == capability), {})
    host_receipt = host_row.get("receipt") or {}
    check(f"direct_owner_receipt:{capability}",
          receipt.get("state") == "COMMITTED"
          and receipt.get("phase") == "TERMINAL"
          and receipt.get("receiptId") == host_receipt.get("receiptId")
          and (receipt.get("owner") or {}).get("buildIdentity")
              == "sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b",
          {"direct": receipt.get("receiptId"), "host": host_receipt.get("receiptId")})
check("smf_sessions_removed", smf_removed_count > 0, smf_removed_count)
pdu_items = pdu.get("items") or []
check("pdu_info_empty", pdu_items == [], pdu)
check("upf_sessions_zero", upf == "0", upf)
check("pfcp_delete_54_55",
      "Session Deletion Request" in pfcp and "Session Deletion Response" in pfcp, pfcp)
failed = [c for c in checks if not c["ok"]]
verdict = {"verdict": "PASS" if not failed else "FAIL",
           "checks": checks,
           "failedChecks": [c["check"] for c in failed],
           "mutationReceipts": [
               {"capabilityId": row["capabilityId"],
                "originalInvocationId": row["originalInvocationId"],
                "receiptId": (row.get("receipt") or {}).get("receiptId"),
                "state": (row.get("receipt") or {}).get("state"),
                "commitState": (row.get("commit") or {}).get("commitState")}
               for row in mutations]}
(out / "independent-verification.json").write_text(json.dumps(verdict, indent=2) + "\n")
print(json.dumps({"verdict": verdict["verdict"], "failedChecks": verdict["failedChecks"]}, indent=2))
sys.exit(0 if not failed else 1)
PY
INDEPENDENT_RC=$?
say "independent verification exit=$INDEPENDENT_RC"
HOST_RC=0
python3 -c "import json,sys;d=json.load(open('$OUT/release-host-run.json'));sys.exit(0 if d.get('verdict')=='PASS' else 1)" 2>/dev/null || HOST_RC=1
printf 'host_driver_exit=%s\nindependent_verification_exit=%s\n' "$HOST_RC" "$INDEPENDENT_RC" > "$OUT/run-outcome.txt"

say "=== 7. stop lab, restore config, leave WSL clean ==="
cleanup_soft
if [ "$KEEP_RUNNING" = "0" ]; then
  ( cd "$ENVROOT" && sudo ./bin/env-openamsm stop --profile local ) 2>&1 | tee -a "$RUNLOG" | tail -1
  ( cd "$ENVROOT" && ENV_OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN" ./bin/env-openamsm configure --profile local ) >>"$RUNLOG" 2>&1 || true
  trap - EXIT INT TERM
  sleep 1
  ps -eo args | grep -E 'open5gs-|mock-amf-linux|m2_host_release|server\.py --host 127\.0\.0\.1 --port 18091|tcpdump -i lo' | grep -v grep > "$OUT/leftover-processes.txt" 2>/dev/null || true
fi
say "=== 8. package digests ==="
( cd "$OUT" && find . -type f ! -name SHA256SUMS ! -name run.log -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS ) || true
say "evidence: $OUT"
say "done host_rc=$HOST_RC independent_rc=$INDEPENDENT_RC"
[ "$HOST_RC" -eq 0 ] && [ "$INDEPENDENT_RC" -eq 0 ] || exit 1
exit 0
