#!/usr/bin/env bash
# SR-010 Stage M: one real OpenAMSM lab, one real PDU-session lifecycle
# (Create -> QoS Modify -> Release) driven through the real ca-agent-next Host
# runtime / Provider / Owner, with one evidence package.
#
# Legs:
#   1. Create  - scripts/e2e/m2_host_create_full.py: real Mock AMF
#                PostSmContexts -> real OpenAMSM plugin ingress -> Host
#                establish Procedure (parked SIGNAL resumed by the real AMF
#                UpdateSMContext continuation) -> 13 Owner receipts.
#   2. Modify  - scripts/e2e/m2_host_modify_live.py --facade-listen: the SAME
#                live session, the SAME real AMF peer sends a real bitrate-only
#                0xC9; the h2c facade feeds the Host-owned N1 to the formal
#                modify Procedure -> Owner COMMITTED -> PFCP 52/53.
#   3. Release - scripts/e2e/m2_host_release_live.py: the SAME real AMF peer's
#                0xD1 / 0xD4 / N2 release response drive the formal release
#                Procedure -> Owner COMMITTED -> PFCP 54/55 -> session gone.
#
# One lab instance, one Mock AMF peer process/session, one PFCP capture.
#
# Usage: bash scripts/e2e/run-lifecycle-full.sh [--keep-running]
set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO="$(cd -- "$HERE/../.." && pwd -P)"
LAB="$HERE/lab"

ENVROOT=${ENVROOT:-/home/z00587616/env-main}
OUT=${OUT:-$REPO/artifacts/acceptance/20261209-sr010-lifecycle-full}
WORK=${WORK:-/tmp/sr010-lifecycle}
RECEIPTS_DIR=${RECEIPTS_DIR:-/tmp/provider-live/receipts-live}
PROVIDER_BIN=${PROVIDER_BIN:-/home/z00587616/provider-live/ca-client-tools}
MOCK_AMF=${MOCK_AMF:-/home/z00587616/provider-live/mock-amf}
PLUGIN_PKG=${PLUGIN_PKG:-/home/z00587616/plugin-build/pkg}
PY=${PY:-/home/z00587616/d3-run/venv-h2/bin/python}
ESTABLISH_ARTIFACT=${ESTABLISH_ARTIFACT:-/mnt/c/Users/z00587616/Documents/ConnectionAgent/.agent-tmp/skill-validation/artifacts/establish-pdu-session-mas/artifact}
SIDECAR=${SIDECAR:-$REPO/tests/e2e/artifacts/provider/runtime-bindings-owner160.yaml}
GATEWAY=127.0.0.1:18094
AMF_LISTEN=127.0.0.1:18091
CONTROL="http://$AMF_LISTEN/mock-amf/v1/continue"
TOKEN=${OPENAMSM_ORCH_TOKEN:-change-me}
QUERY_TOKEN=${OPENAMSM_QUERY_TOKEN:-change-me}
MAS_ORIGIN=${MAS_ORIGIN:-http://10.30.20.4:7777}
SMF_STATE=${SMF_STATE:-http://10.30.20.4:9090/pdu-info}
UPF_METRICS=${UPF_METRICS:-http://10.30.20.7:9090/metrics}
SUPI=${SUPI:-imsi-999700000000001}
PSI=${PSI:-6}
EXPECTED_OWNER_BUILD_IDENTITY=sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b
EXPECTED_PROVIDER_SHA=2179833e1270dba4cc447fcf58a2ff405f4871f2ff24430d2254ccc704c7972f
KEEP_RUNNING=0
RUN_STAMP=${RUN_STAMP:-$(date -u +%Y%m%dT%H%M%SZ)}
while (($#)); do
  case "$1" in
    --keep-running) KEEP_RUNNING=1; shift ;;
    *) echo "[FAIL] unknown argument: $1" >&2; exit 2 ;;
  esac
done

# Earlier legs run as root (the Owner receipt store is root-only), so leftover
# work dirs and daemons must be reclaimed with sudo before a fresh run.
sudo rm -rf "$WORK" 2>/dev/null || true
rm -rf "$OUT"; mkdir -p "$OUT" "$WORK" "$WORK/create" "$WORK/modify" "$WORK/release"
sudo pkill -f 'mock-amf run --config' 2>/dev/null || true
sudo pkill -f 'tcpdump -i lo .*udp port 8805' 2>/dev/null || true
for port in 18091 18094; do
  PIDS=$(sudo ss -lntp 2>/dev/null | awk -v p=":$port" '$4 ~ p {print $0}' | grep -oP 'pid=\K[0-9]+' | sort -u || true)
  for pid in $PIDS; do sudo kill -9 "$pid" 2>/dev/null || true; done
done
sleep 0.5
sudo ss -lnt 2>/dev/null | grep -qE ':18091|:18094' && { echo "STALE_LISTENER_ON_LIFECYCLE_PORT"; exit 1; }
mkdir -p "$RECEIPTS_DIR"; chmod 777 "$RECEIPTS_DIR" 2>/dev/null || true
RUNLOG="$OUT/run.log"; : > "$RUNLOG"
say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$RUNLOG"; }
fail() {
  say "FAIL: $*"
  printf 'FAIL: %s\n' "$*" > "$OUT/run-outcome.txt"
  [ -f "$ENVROOT/.runtime/state/log/smf.log" ] && cp "$ENVROOT/.runtime/state/log/smf.log" "$OUT/smf.log.failure" 2>/dev/null || true
  cleanup; exit 1
}
cleanup_soft() {
  for pidfile in "$WORK"/tcpdump.pid "$WORK"/modify.pid "$WORK"/release.pid; do
    [ -s "$pidfile" ] || continue
    kill "$(cat "$pidfile")" 2>/dev/null || true
    rm -f "$pidfile"
  done
  if [ -s "$WORK/create/lifecycle-create-state.json" ]; then
    AMF_PID=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["pid"])' "$WORK/create/lifecycle-create-state.json" 2>/dev/null || true)
    [ -n "${AMF_PID:-}" ] && { sudo kill "$AMF_PID" 2>/dev/null || true; sleep 0.3; sudo kill -9 "$AMF_PID" 2>/dev/null || true; }
  fi
  pkill -f 'mock-amf run --config' 2>/dev/null || true
  pkill -f 'tcpdump -i lo .*udp port 8805' 2>/dev/null || true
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

wait_port() { # host port timeout_s
  local host=$1 port=$2 deadline=$((SECONDS + ${3:-30}))
  while (( SECONDS < deadline )); do
    (exec 3<>"/dev/tcp/$host/$port") 2>/dev/null && { exec 3>&- 3<&-; return 0; }
    sleep 0.2
  done
  return 1
}

release_barrier() { # label
  say "releasing real Mock AMF barrier: $1"
  curl -sS --http2-prior-knowledge --max-time 10 -X POST \
    -H 'Content-Type: application/json' -d '{}' "$CONTROL" \
    > "$WORK/barrier-$1.json" 2>"$WORK/barrier-$1.err"
  local rc=$?
  say "barrier $1 http rc=$rc body=$(head -c 300 "$WORK/barrier-$1.json" 2>/dev/null)"
  return $rc
}

wait_for_file() { # path timeout_s
  local path=$1 deadline=$((SECONDS + ${2:-180}))
  while (( SECONDS < deadline )); do
    [ -s "$path" ] && return 0
    sleep 0.3
  done
  return 1
}

# ===========================================================================
say "=== 0. preflight / pins ==="
for cmd in curl jq tshark tcpdump sudo ss python3; do command -v "$cmd" >/dev/null || fail "missing $cmd"; done
[ -x "$PROVIDER_BIN" ] || fail "Provider binary missing: $PROVIDER_BIN"
[ -x "$MOCK_AMF" ] || fail "Mock AMF binary missing: $MOCK_AMF"
[ -x "$PY" ] || fail "Host python missing: $PY"
[ -d "$PLUGIN_PKG" ] || fail "plugin package missing: $PLUGIN_PKG"
[ -d "$ENVROOT" ] || fail "env-openamsm root missing: $ENVROOT"
[ -d "$ESTABLISH_ARTIFACT" ] || fail "establish artifact missing: $ESTABLISH_ARTIFACT"
[ -f "$SIDECAR" ] || fail "provider sidecar missing: $SIDECAR"
[ "$(sha256sum "$PROVIDER_BIN" | awk '{print $1}')" = "$EXPECTED_PROVIDER_SHA" ] \
  || fail "Provider binary sha256 does not match the pinned PR #59 build"

bash "$LAB/compute-owner-identity.sh" "$ENVROOT" > "$OUT/owner-build-identity.txt" 2>&1
OWNER_PATCH_IDENTITY="$(awk -F= '/^patch_identity=/ {print $2}' "$OUT/owner-build-identity.txt")"
[ -n "$OWNER_PATCH_IDENTITY" ] || fail "cannot recompute the Owner build identity"
OWNER_BUILD_IDENTITY="sha256:$OWNER_PATCH_IDENTITY"
[ "$OWNER_BUILD_IDENTITY" = "$EXPECTED_OWNER_BUILD_IDENTITY" ] \
  || fail "Owner build identity $OWNER_BUILD_IDENTITY != pinned $EXPECTED_OWNER_BUILD_IDENTITY"
say "owner build identity: $OWNER_BUILD_IDENTITY"

{
  echo "run_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "host_python=$("$PY" -V 2>&1) (WSL; Provider ELF)"
  echo "repo=$REPO"
  echo "host_head=$(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo unknown)"
  echo "envroot=$ENVROOT owner_build_identity=$OWNER_BUILD_IDENTITY"
  echo "provider_bin=$PROVIDER_BIN"
  echo "mock_amf_bin=$MOCK_AMF"
  echo "plugin_pkg=$PLUGIN_PKG"
  echo "establish_artifact=$ESTABLISH_ARTIFACT"
  echo "sidecar=$SIDECAR"
  echo "gateway=$GATEWAY amf_listen=$AMF_LISTEN"
  echo "supi=$SUPI psi=$PSI receipts_dir=$RECEIPTS_DIR"
  echo "uname=$(uname -a)"
  echo "go=$(go version 2>&1)"
} > "$OUT/environment.txt"
sha256sum "$PROVIDER_BIN" > "$OUT/provider-sha256.txt"
go version -m "$PROVIDER_BIN" > "$OUT/provider-buildinfo.txt" 2>&1 || true
sha256sum "$MOCK_AMF" > "$OUT/mock-amf-sha256.txt"
go version -m "$MOCK_AMF" >> "$OUT/mock-amf-sha256.txt" 2>&1 || true
sha256sum "$PLUGIN_PKG/bin/ca-openamsm-plugin" "$PLUGIN_PKG/plugin.yaml" > "$OUT/plugin-sha256.txt"
sha256sum "$SIDECAR" > "$OUT/sidecar-sha256.txt"
( cd "$ESTABLISH_ARTIFACT" && find . -type f -print0 | sort -z | xargs -0 sha256sum ) > "$OUT/artifact-establish-sha256.txt" 2>&1 || true
for leg in modify release; do
  ( cd "$REPO/tests/e2e/artifacts/ca-sl-1.6.0/$leg-pdu-session-mas" 2>/dev/null \
      && find . -type f -print0 | sort -z | xargs -0 sha256sum ) > "$OUT/artifact-$leg-sha256.txt" 2>&1 || true
done

say "=== 1. reset + render lab profile, start the real OpenAMSM stack ==="
( cd "$ENVROOT" && sudo ./bin/env-openamsm stop --profile local ) 2>&1 | tee -a "$RUNLOG" | tail -1
( cd "$ENVROOT" && ENV_OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN" ./bin/env-openamsm configure --profile local ) 2>&1 | tee -a "$RUNLOG" | tail -1
SMF_YAML="$ENVROOT/.runtime/config/openamsm/local/smf.yaml"
cp "$SMF_YAML" "$OUT/smf-baseline.yaml"
OPENAMSM_ORCH_TOKEN="$TOKEN" OPENAMSM_AGENT_RELAY="http://$AMF_LISTEN" \
  python3 "$LAB/patch-smf-agent-relay.py" "$SMF_YAML" agent_relay | tee -a "$RUNLOG"
grep -qF 'plan_provider: agent_step' "$SMF_YAML" || fail "agent_step plan provider not applied"
grep -qF "agent_relay_url: http://$AMF_LISTEN" "$SMF_YAML" || fail "agent relay URL not applied"
cp "$SMF_YAML" "$OUT/smf-config-used.yaml"

mkdir -p "$RECEIPTS_DIR"; chmod 777 "$RECEIPTS_DIR" 2>/dev/null || true
sudo bash -c "cd '$RECEIPTS_DIR' && sha256sum *.json 2>/dev/null | sort" > "$OUT/receipts-before.sha256" 2>/dev/null || true
sudo ls -la "$RECEIPTS_DIR" > "$OUT/receipts-before.txt" 2>&1 || true
sudo find "$RECEIPTS_DIR" -name '*.json' -printf '%f\n' 2>/dev/null | sort > "$WORK/receipts-before-list.txt"

# The Owner MAS plan provider / relay / token are read from the SMF process
# environment (not from the rendered YAML), exactly as the create-full lab start
# did: agent_step enables the Owner-side orchestration and the N1N2 relay to the
# real Mock AMF peer.
( cd "$ENVROOT" && sudo env \
    OPENAMSM_MAS_RECEIPT_DIR="$RECEIPTS_DIR" \
    OPENAMSM_BUILD_IDENTITY="$OWNER_BUILD_IDENTITY" \
    OPENAMSM_PLAN_PROVIDER=agent_step \
    OPENAMSM_AGENT_RELAY_URL="http://$AMF_LISTEN" \
    OPENAMSM_ORCH_TOKEN="$TOKEN" \
    ./bin/env-openamsm start --profile local ) > "$WORK/runtime-start.log" 2>&1
grep -q 'full-5gc processes started' "$WORK/runtime-start.log" || fail "lab stack did not start"
for _ in $(seq 1 300); do
  ss -lnt 2>/dev/null | grep -q '10.30.20.4:9090' && ss -lnt 2>/dev/null | grep -q '10.30.20.200:7777' && break
  sleep 0.2
done
ss -lnt 2>/dev/null | grep -q '10.30.20.4:9090' || fail "SMF metrics listener missing"
SMF_PID=$(python3 -c 'import json;print(json.load(open("'"$ENVROOT"'/.runtime/state/run/smf.json"))["pid"])')
{
  echo "smf_pid=$SMF_PID"
  sudo cat "/proc/$SMF_PID/environ" | tr '\0' '\n' | grep -E 'OPENAMSM_(MAS_RECEIPT_DIR|BUILD_IDENTITY)' || true
} > "$OUT/owner-process-environment.txt"
grep -qF "OPENAMSM_MAS_RECEIPT_DIR=$RECEIPTS_DIR" "$OUT/owner-process-environment.txt" \
  || fail "SMF did not receive the receipt dir"
SMF_LOG="$ENVROOT/.runtime/state/log/smf.log"
SMF_BOOT_OFFSET=$(wc -c < "$SMF_LOG" 2>/dev/null || echo 0)
for _ in $(seq 1 300); do
  tail -c +$((SMF_BOOT_OFFSET + 1)) "$SMF_LOG" | grep -q 'PFCP associated \[10.30.20.7\]' && break
  sleep 0.2
done
tail -c +$((SMF_BOOT_OFFSET + 1)) "$SMF_LOG" | grep -q 'PFCP associated \[10.30.20.7\]' \
  || fail "SMF did not PFCP-associate with the UPF"
tail -c +$((SMF_BOOT_OFFSET + 1)) "$SMF_LOG" | grep 'PFCP associated \[10.30.20.7\]' | tail -1 > "$OUT/n4-association.txt"
say "N4 association: $(cat "$OUT/n4-association.txt")"
wc -c "$SMF_LOG" "$ENVROOT/.runtime/state/log/upf.log" "$ENVROOT/.runtime/state/log/amf.log" > "$OUT/log-offsets.txt"
curl -s --max-time 5 "$SMF_STATE" > "$OUT/pdu-info-pre.json" || true
curl -s --max-time 5 "$UPF_METRICS" > "$OUT/upf-metrics-pre.txt" || true

say "=== 2. one PFCP capture for the whole lifecycle ==="
PFCP_TMP="$WORK/lifecycle-pfcp.pcap"
sudo tcpdump -i lo -U -w "$PFCP_TMP" 'udp port 8805' > "$WORK/tcpdump.log" 2>&1 &
echo $! > "$WORK/tcpdump.pid"
sleep 1
sudo test -s "$PFCP_TMP" || fail "PFCP capture did not start"

# ===========================================================================
say "=== 3. LEG 1/3 CREATE: real Mock AMF -> plugin ingress -> Host establish ==="
export PYTHONPATH="$REPO/src:$REPO/scripts/e2e"
export CA_OPENAMSM_MAS_INVOKE_ORIGIN="$MAS_ORIGIN"
export CA_OPENAMSM_ORCH_TOKEN="$TOKEN"
export CA_OPENAMSM_SMF_SBI_ORIGIN="$MAS_ORIGIN"
export CA_OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN"
CREATE_STAMP=$RUN_STAMP
sudo env PYTHONPATH="$PYTHONPATH" \
  CA_OPENAMSM_MAS_INVOKE_ORIGIN="$CA_OPENAMSM_MAS_INVOKE_ORIGIN" \
  CA_OPENAMSM_ORCH_TOKEN="$CA_OPENAMSM_ORCH_TOKEN" \
  CA_OPENAMSM_SMF_SBI_ORIGIN="$CA_OPENAMSM_SMF_SBI_ORIGIN" \
  CA_OPENAMSM_QUERY_TOKEN="$CA_OPENAMSM_QUERY_TOKEN" \
  "$PY" "$HERE/m2_host_create_full.py" \
  --out "$WORK/create" \
  --work "$WORK/create-work" \
  --artifact "$ESTABLISH_ARTIFACT" \
  --manifest-schema "$REPO/tests/fixtures/compiler2/artifact-manifest.schema.json" \
  --sidecar "$SIDECAR" \
  --plugin-package "$PLUGIN_PKG" \
  --provider-binary "$PROVIDER_BIN" \
  --mock-amf-binary "$MOCK_AMF" \
  --mock-amf-listen "$AMF_LISTEN" \
  --gateway-listen "$GATEWAY" \
  --lifecycle --keep-mock-amf --amf-update-mode early \
  --receipts-dir "$RECEIPTS_DIR" \
  --session-ref "host-lifecycle-$CREATE_STAMP" \
  --invocation-prefix "cf-orig-$CREATE_STAMP" \
  --external-request-id "lifecycle-create-$CREATE_STAMP" \
  > "$WORK/create.stdout.json" 2> "$WORK/create.stderr.log"
CREATE_RC=$?
cp "$WORK/create.stdout.json" "$OUT/create.stdout.json" 2>/dev/null || true
cp "$WORK/create.stderr.log" "$OUT/create.stderr.log" 2>/dev/null || true
cp "$WORK/create/host-create-full-run.json" "$OUT/host-create-full-run.json" 2>/dev/null || true
cp "$WORK/create/lifecycle-create-state.json" "$OUT/lifecycle-create-state.json" 2>/dev/null || true
say "create leg exit=$CREATE_RC"
cat "$OUT/create.stdout.json" 2>/dev/null | tee -a "$RUNLOG"

curl -s --max-time 5 "$SMF_STATE" > "$OUT/pdu-info-create-post.json" || true
curl -s --max-time 5 "$UPF_METRICS" > "$OUT/upf-metrics-create-post.txt" || true
grep -q '"pdu_state":"active"' "$OUT/pdu-info-create-post.json" \
  || fail "create leg did not leave an active PDU session (pdu-info-create-post)"
[ "$CREATE_RC" = "0" ] || fail "create leg failed (driver exit $CREATE_RC)"
PY_AMF_PID=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["pid"])' "$OUT/lifecycle-create-state.json" 2>/dev/null || true)
[ -n "${PY_AMF_PID:-}" ] && sudo kill -0 "$PY_AMF_PID" 2>/dev/null || fail "real Mock AMF peer is not running after the create leg"
say "create leg: session active, Mock AMF peer pid=$PY_AMF_PID kept at the modify barrier"
wc -c "$SMF_LOG" >> "$OUT/log-offsets.txt"

# ===========================================================================
say "=== 4. LEG 2/3 MODIFY: same session, real 0xC9 through the Host facade ==="
rm -f "$WORK/modify/host-run.json"
sudo env PYTHONPATH="$PYTHONPATH" \
  CA_OPENAMSM_MAS_INVOKE_ORIGIN="$CA_OPENAMSM_MAS_INVOKE_ORIGIN" \
  CA_OPENAMSM_ORCH_TOKEN="$CA_OPENAMSM_ORCH_TOKEN" \
  CA_OPENAMSM_SMF_SBI_ORIGIN="$CA_OPENAMSM_SMF_SBI_ORIGIN" \
  CA_OPENAMSM_QUERY_TOKEN="$CA_OPENAMSM_QUERY_TOKEN" \
  M2_PROVIDER_BINARY="$PROVIDER_BIN" \
  "$PY" "$HERE/m2_host_modify_live.py" \
  --out "$WORK/modify" \
  --facade-listen "$GATEWAY" \
  --facade-timeout 300 \
  --invocation-prefix "mod-orig-$RUN_STAMP" \
  --supi "$SUPI" --psi "$PSI" \
  --session-ref "host-lifecycle-$CREATE_STAMP" \
  --deployment-id urn:connectionagent:deployment:ac-lab \
  --owner-instance-id urn:openamsm:owner-instance:smf-local-wsl \
  > "$WORK/modify.stdout.json" 2> "$WORK/modify.stderr.log" &
echo $! > "$WORK/modify.pid"
wait_port "${GATEWAY%%:*}" "${GATEWAY##*:}" 30 || fail "modify facade did not bind $GATEWAY"
release_barrier modify >/dev/null || fail "could not release the Mock AMF modify barrier"
if ! wait_for_file "$WORK/modify/host-run.json" 300; then
  cp "$WORK/modify.stderr.log" "$OUT/modify.stderr.log" 2>/dev/null || true
  fail "modify leg produced no host-run.json"
fi
wait "$(cat "$WORK/modify.pid")" 2>/dev/null; MODIFY_RC=$?
rm -f "$WORK/modify.pid"
cp "$WORK/modify.stdout.json" "$OUT/modify.stdout.json" 2>/dev/null || true
cp "$WORK/modify.stderr.log" "$OUT/modify.stderr.log" 2>/dev/null || true
cp "$WORK/modify/host-run.json" "$OUT/host-run-modify.json" 2>/dev/null || true
cp "$WORK/modify/modify-facade-events.json" "$OUT/modify-facade-events.json" 2>/dev/null || true
cp "$WORK/modify/provider-frames.json" "$OUT/provider-frames-modify.json" 2>/dev/null || true
cp "$WORK/modify/decode-gate-evaluations.json" "$OUT/decode-gate-evaluations.json" 2>/dev/null || true
cp "$WORK/modify/decode-provider-response.json" "$OUT/decode-provider-response.json" 2>/dev/null || true
cp "$WORK/modify/n1-modify-request.n1" "$OUT/n1-modify-request.n1" 2>/dev/null || true
cp "$WORK/modify/n1-sha256.txt" "$OUT/n1-sha256.txt" 2>/dev/null || true
say "modify leg exit=$MODIFY_RC"
cat "$OUT/modify.stdout.json" 2>/dev/null | tee -a "$RUNLOG"
[ "$MODIFY_RC" = "0" ] || fail "modify leg driver failed (exit $MODIFY_RC)"
curl -s --max-time 5 "$SMF_STATE" > "$OUT/pdu-info-modify-post.json" || true
curl -s --max-time 5 "$UPF_METRICS" > "$OUT/upf-metrics-modify-post.txt" || true
grep -q '"pdu_state":"active"' "$OUT/pdu-info-modify-post.json" \
  || fail "modify leg lost the active PDU session"
grep -q '"gbr_ul":200000' "$OUT/pdu-info-modify-post.json" \
  || fail "modify leg did not apply the requested GBR/MBR for QFI 1"
wc -c "$SMF_LOG" >> "$OUT/log-offsets.txt"
say "modify leg: same session active with GBR/MBR applied"

# ===========================================================================
say "=== 5. LEG 3/3 RELEASE: same session, real 0xD1/0xD4/N2 through the Host facade ==="
rm -f "$WORK/release/release-host-run.json"
sudo env PYTHONPATH="$PYTHONPATH" \
  CA_OPENAMSM_MAS_INVOKE_ORIGIN="$CA_OPENAMSM_MAS_INVOKE_ORIGIN" \
  CA_OPENAMSM_ORCH_TOKEN="$CA_OPENAMSM_ORCH_TOKEN" \
  CA_OPENAMSM_SMF_SBI_ORIGIN="$CA_OPENAMSM_SMF_SBI_ORIGIN" \
  CA_OPENAMSM_QUERY_TOKEN="$CA_OPENAMSM_QUERY_TOKEN" \
  M2_PROVIDER_BINARY="$PROVIDER_BIN" \
  "$PY" "$HERE/m2_host_release_live.py" \
  --out "$WORK/release" \
  --listen "$GATEWAY" \
  --invocation-prefix "rel-orig-$RUN_STAMP" \
  --supi "$SUPI" --psi "$PSI" --pti 1 --sm-context-ref 1 \
  --session-ref "host-lifecycle-$CREATE_STAMP" \
  --timeout 240 \
  > "$WORK/release.stdout.json" 2> "$WORK/release.stderr.log" &
echo $! > "$WORK/release.pid"
wait_port "${GATEWAY%%:*}" "${GATEWAY##*:}" 30 || fail "release facade did not bind $GATEWAY"
release_barrier release >/dev/null || fail "could not release the Mock AMF release barrier"
if ! wait_for_file "$WORK/release/release-host-run.json" 300; then
  cp "$WORK/release.stderr.log" "$OUT/release.stderr.log" 2>/dev/null || true
  fail "release leg produced no release-host-run.json"
fi
wait "$(cat "$WORK/release.pid")" 2>/dev/null; RELEASE_RC=$?
rm -f "$WORK/release.pid"
cp "$WORK/release.stdout.json" "$OUT/release.stdout.json" 2>/dev/null || true
cp "$WORK/release.stderr.log" "$OUT/release.stderr.log" 2>/dev/null || true
cp "$WORK/release/release-host-run.json" "$OUT/release-host-run.json" 2>/dev/null || true
cp "$WORK/release/mock-amf-result.json" "$OUT/mock-amf-result.json" 2>/dev/null || true
cp "$WORK/release/mock-amf.log" "$OUT/mock-amf.log" 2>/dev/null || true
say "release leg exit=$RELEASE_RC"
cat "$OUT/release.stdout.json" 2>/dev/null | tee -a "$RUNLOG"
[ "$RELEASE_RC" = "0" ] || fail "release leg driver failed (exit $RELEASE_RC)"
# The kept real Mock AMF peer has now finished its scenario: collect its JSON
# result, stdout and the exact scenario/config it ran.
for _ in $(seq 1 100); do sudo kill -0 "$PY_AMF_PID" 2>/dev/null || break; sleep 0.2; done
AMF_STDOUT=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["stdout"])' "$OUT/lifecycle-create-state.json" 2>/dev/null || true)
AMF_SCENARIO=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["scenario"])' "$OUT/lifecycle-create-state.json" 2>/dev/null || true)
AMF_CONFIG=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["config"])' "$OUT/lifecycle-create-state.json" 2>/dev/null || true)
[ -n "${AMF_STDOUT:-}" ] && cp "$AMF_STDOUT" "$OUT/mock-amf-result.json" 2>/dev/null || true
[ -n "${AMF_SCENARIO:-}" ] && cp "$AMF_SCENARIO" "$OUT/mock-amf-scenario.yaml" 2>/dev/null || true
[ -n "${AMF_CONFIG:-}" ] && cp "$AMF_CONFIG" "$OUT/mock-amf-config.yaml" 2>/dev/null || true
sleep 1
curl -s --max-time 5 "$SMF_STATE" > "$OUT/pdu-info-release-post.json" || true
curl -s --max-time 5 "$UPF_METRICS" > "$OUT/upf-metrics-release-post.txt" || true
wc -c "$SMF_LOG" >> "$OUT/log-offsets.txt"

# ===========================================================================
say "=== 6. independent state: PFCP / SMF / UPF / receipts / log windows ==="
kill "$(cat "$WORK/tcpdump.pid")" 2>/dev/null || true
rm -f "$WORK/tcpdump.pid"
sleep 1
sudo cp "$PFCP_TMP" "$OUT/lifecycle-pfcp.pcap" 2>/dev/null || true
sudo chmod 644 "$OUT/lifecycle-pfcp.pcap" 2>/dev/null || true

SMF_OFF=$(head -1 "$OUT/log-offsets.txt" | awk '{print $1}')
tail -c +$((SMF_OFF + 1)) "$SMF_LOG" > "$WORK/smf-window.log"
python3 "$LAB/log-window.py" "$WORK/smf-window.log" > "$OUT/smf-window.txt" 2>/dev/null || cp "$WORK/smf-window.log" "$OUT/smf-window.txt"
grep -E 'PFCP|Session|QER|MODIFY|RELEASE|DELETE|Removed|MAS|orchestration|N1N2|SIGNAL' \
  "$OUT/smf-window.txt" > "$OUT/smf-key-lines.txt" 2>/dev/null || true
UPF_OFF=$(awk '$2 ~ /upf\.log$/ {print $1}' "$OUT/log-offsets.txt" | head -1)
tail -c +$((UPF_OFF + 1)) "$ENVROOT/.runtime/state/log/upf.log" > "$WORK/upf-window.log"
python3 "$LAB/log-window.py" "$WORK/upf-window.log" > "$OUT/upf-window.txt" 2>/dev/null || cp "$WORK/upf-window.log" "$OUT/upf-window.txt"
AMF_OFF=$(awk '$2 ~ /amf\.log$/ {print $1}' "$OUT/log-offsets.txt" | head -1)
tail -c +$((AMF_OFF + 1)) "$ENVROOT/.runtime/state/log/amf.log" > "$OUT/amf-window.txt" 2>/dev/null || true
grep -E 'N1N2|ERROR|SIGNAL|sm-context|UpdateSM' "$OUT/amf-window.txt" > "$OUT/amf-key-lines.txt" 2>/dev/null || true
grep -c '\[Removed\] Number of SMF-Sessions is now 0' "$OUT/smf-window.txt" > "$OUT/smf-sessions-removed-count.txt" 2>/dev/null || echo 0 > "$OUT/smf-sessions-removed-count.txt"

if command -v tshark >/dev/null 2>&1; then
  tshark -r "$OUT/lifecycle-pfcp.pcap" -Y pfcp -T fields \
    -e frame.number -e frame.time_relative -e ip.src -e ip.dst \
    -e pfcp.msg_type -e pfcp.seid > "$OUT/pfcp-messages.tsv" 2>/dev/null || true
  tshark -r "$OUT/lifecycle-pfcp.pcap" -Y pfcp -V > "$OUT/pfcp-detail.txt" 2>/dev/null || true
  grep -E 'Message Type|Node ID|F-SEID|PDI|PDR ID|F-TEID|Create (PDR|FAR|QER|URR)|Update QER|Session Deletion|GBR|MBR|Cause' \
    "$OUT/pfcp-detail.txt" > "$OUT/pfcp-summary.txt" 2>/dev/null || true
fi

sudo find "$RECEIPTS_DIR" -name '*.json' -printf '%f\n' 2>/dev/null | sort > "$WORK/receipts-after-list.txt"
comm -13 "$WORK/receipts-before-list.txt" "$WORK/receipts-after-list.txt" > "$WORK/receipts-new.txt" || true
rm -rf "$OUT/owner-receipts"; mkdir -p "$OUT/owner-receipts"
while read -r name; do
  [ -n "$name" ] || continue
  sudo cp "$RECEIPTS_DIR/$name" "$OUT/owner-receipts/$name" 2>/dev/null || true
  sudo chmod 644 "$OUT/owner-receipts/$name" 2>/dev/null || true
  sudo chown "$(id -u):$(id -g)" "$OUT/owner-receipts/$name" 2>/dev/null || true
done < "$WORK/receipts-new.txt"
wc -l < "$WORK/receipts-new.txt" > "$OUT/receipts-new-count.txt"
sudo bash -c "cd '$RECEIPTS_DIR' && { ls -la; sha256sum *.json 2>/dev/null | sort; }" > "$OUT/receipts-after.txt" 2>&1 || true
sudo bash -c "cd '$RECEIPTS_DIR' && sha256sum *.json 2>/dev/null | sort" > "$OUT/receipts-after.sha256" 2>/dev/null || true
for f in "$OUT/owner-receipts"/*.json; do [ -f "$f" ] && sha256sum "$f"; done > "$OUT/owner-receipts-sha256.txt" 2>/dev/null || true

say "=== 7. finalizer: independent checks + README + digests ==="
"$PY" "$LAB/finalize-lifecycle-evidence.py" "$OUT" 2>&1 | tee -a "$RUNLOG"
FINAL_RC=${PIPESTATUS[0]}

say "=== 8. stop lab, restore config, leave WSL clean ==="
cleanup_soft
if [ "$KEEP_RUNNING" = "0" ]; then
  ( cd "$ENVROOT" && sudo ./bin/env-openamsm stop --profile local ) 2>&1 | tee -a "$RUNLOG" | tail -1
  ( cd "$ENVROOT" && ENV_OPENAMSM_QUERY_TOKEN="$QUERY_TOKEN" ./bin/env-openamsm configure --profile local ) >>"$RUNLOG" 2>&1 || true
  trap - EXIT INT TERM
  sleep 1
  ps -eo args | grep -E 'open5gs-|mock-amf run|m2_host_|tcpdump -i lo' | grep -v grep > "$OUT/leftover-processes.txt" 2>/dev/null || true
  ss -lnt 2>/dev/null | grep -E '10\.30\.20\.|127\.0\.0\.1:1809[0-9]' > "$OUT/leftover-listeners.txt" 2>/dev/null || true
fi
cp "$ENVROOT/.runtime/config/openamsm/local/smf.yaml" "$OUT/smf-config-restored.yaml" 2>/dev/null || true
diff -q "$OUT/smf-baseline.yaml" "$OUT/smf-config-restored.yaml" > "$OUT/restored-config-check.txt" 2>&1 || true

( cd "$OUT" && find . -type f ! -name SHA256SUMS ! -name run.log -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS ) || true
printf 'finalizer_exit=%s\n' "$FINAL_RC" > "$OUT/run-outcome.txt"
say "evidence: $OUT"
say "done finalizer_rc=$FINAL_RC"
exit "$FINAL_RC"
