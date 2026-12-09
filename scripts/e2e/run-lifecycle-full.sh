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
OUT=${OUT:-$REPO/artifacts/acceptance/20261209-sr010-lifecycle-provenance}
WORK=${WORK:-/tmp/sr010-lifecycle}
RECEIPTS_DIR=${RECEIPTS_DIR:-/tmp/provider-live/receipts-live}
PROVIDER_BIN=${PROVIDER_BIN:-/home/z00587616/provider-live/ca-client-tools}
MOCK_AMF=${MOCK_AMF:-/home/z00587616/provider-live/mock-amf}
PLUGIN_PKG=${PLUGIN_PKG:-/home/z00587616/plugin-build/pkg}
PY=${PY:-/home/z00587616/d3-run/venv-h2/bin/python}
ARTIFACT_ROOT=${ARTIFACT_ROOT:-$REPO/tests/e2e/artifacts/ca-sl-1.6.0}
ESTABLISH_ARTIFACT=${ESTABLISH_ARTIFACT:-$ARTIFACT_ROOT/establish-pdu-session-mas}
SIDECAR=${SIDECAR:-$REPO/tests/e2e/artifacts/provider/runtime-bindings-owner160.yaml}
COMPILER_BIN=${COMPILER_BIN:-/mnt/c/Users/z00587616/Documents/ConnectionAgent/_rel-compiler300/skillc2_v3.0.0_windows_amd64.exe}
PROVIDER_SOURCE_REPO=${PROVIDER_SOURCE_REPO:-odango-chan/ca-client-tools}
PROVIDER_SOURCE_COMMIT=${PROVIDER_SOURCE_COMMIT:-6ac964561406353e4699a0bb6213c998e37c7ea9}
PROVIDER_SOURCE_WORKTREE=${PROVIDER_SOURCE_WORKTREE:-/mnt/c/Users/z00587616/Documents/ConnectionAgent/_wt-provider59}
PLUGIN_SOURCE_REPO=${PLUGIN_SOURCE_REPO:-odango-chan/ca-openamsm-plugin}
PLUGIN_SOURCE_COMMIT=${PLUGIN_SOURCE_COMMIT:-c821f4e027a1ac0dff599367e0b694a577d8f25b}
MOCK_AMF_SOURCE_REPO=${MOCK_AMF_SOURCE_REPO:-odango-chan/env-5gc-sim}
MOCK_AMF_SOURCE_COMMIT=${MOCK_AMF_SOURCE_COMMIT:-fb8aa523167df51deaa2980d8d0feadf1bfc2e62}
MOCK_AMF_SOURCE_WORKTREE=${MOCK_AMF_SOURCE_WORKTREE:-/mnt/c/Users/z00587616/Documents/ConnectionAgent/_env-5gc-sim}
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
# The evidence directory may itself be committed by a previous run. It is NOT
# deleted here: provenance capture must first observe the committed worktree,
# then the directory is reset for the new package (see preflight).
mkdir -p "$OUT" "$WORK" "$WORK/create" "$WORK/modify" "$WORK/release"
sudo pkill -f 'mock-amf run --config' 2>/dev/null || true
sudo pkill -f 'tcpdump -i lo .*udp port 8805' 2>/dev/null || true
for port in 18091 18094; do
  PIDS=$(sudo ss -lntp 2>/dev/null | awk -v p=":$port" '$4 ~ p {print $0}' | grep -oP 'pid=\K[0-9]+' | sort -u || true)
  for pid in $PIDS; do sudo kill -9 "$pid" 2>/dev/null || true; done
done
sleep 0.5
sudo ss -lnt 2>/dev/null | grep -qE ':18091|:18094' && { echo "STALE_LISTENER_ON_LIFECYCLE_PORT"; exit 1; }
mkdir -p "$RECEIPTS_DIR"; chmod 777 "$RECEIPTS_DIR" 2>/dev/null || true
RUNLOG="$OUT/run.log"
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
# Issue #224 provenance capture. The executing Host is the WSL Python process
# reading $REPO from drvfs, so two views are recorded:
#   * checkout identity: the Windows git that owns the worktree (.git holds a
#     C:/... gitdir the WSL git cannot resolve);
#   * runtime view: the WSL git view of the bytes the executing process reads.
#     drvfs reports CRLF-only text differences; that is measured, not guessed
#     (the EOL-insensitive diff must be byte-empty).
# Anything that cannot be captured is recorded as a problem and makes the run
# PROVENANCE_INCOMPLETE; the script never writes a silent "unknown" value.

to_win_path() {
  local p="$1"
  if [[ "$p" =~ ^/mnt/([a-zA-Z])/(.*)$ ]]; then
    local d="${BASH_REMATCH[1]}"
    d=$(printf '%s' "$d" | tr 'a-z' 'A-Z')
    printf '%s:/%s' "$d" "${BASH_REMATCH[2]}"
  else
    printf '%s' "$p"
  fi
}

find_win_git() {
  if command -v git.exe >/dev/null 2>&1; then command -v git.exe; return 0; fi
  if [ -x "/mnt/c/Program Files/Git/cmd/git.exe" ]; then printf '%s\n' "/mnt/c/Program Files/Git/cmd/git.exe"; return 0; fi
  return 1
}

WINREPO="$(to_win_path "$REPO")"
WIN_GIT="$(find_win_git 2>/dev/null || true)"

win_git() { [ -n "$WIN_GIT" ] || return 1; "$WIN_GIT" -C "$WINREPO" "$@"; }
win_git_at() { local wt="$1"; shift; [ -n "$WIN_GIT" ] || return 1; "$WIN_GIT" -C "$(to_win_path "$wt")" "$@"; }

resolve_wsl_gitdir() {
  if git -C "$REPO" rev-parse --is-inside-work-tree >/dev/null 2>&1; then printf '%s\n' "$REPO"; return 0; fi
  [ -f "$REPO/.git" ] || return 1
  local gd
  gd=$(sed -n 's/^gitdir:[[:space:]]*//p' "$REPO/.git" | head -1)
  [ -n "$gd" ] || return 1
  case "$gd" in
    [A-Za-z]:[\\/]*)
      local drive="${gd%%:*}" rest="${gd#*:}"
      drive=$(printf '%s' "$drive" | tr 'A-Z' 'a-z')
      rest="${rest//\\//}"
      gd="/mnt/$drive$rest"
      ;;
  esac
  printf '%s\n' "$gd"
}

wsl_gitdir=""
wsl_git() {
  if [ -z "$wsl_gitdir" ]; then wsl_gitdir="$(resolve_wsl_gitdir)" || return 1; fi
  if [ "$wsl_gitdir" = "$REPO" ]; then git -C "$REPO" "$@"; else git --git-dir="$wsl_gitdir" --work-tree="$REPO" "$@"; fi
}

PROVENANCE_DIR="$OUT/provenance"
# Host provenance is captured into an untracked WSL path first, so writing it
# cannot dirty the very worktree state being measured.
HOST_CAPTURE_DIR="$WORK/host-provenance"
HOST_DIR="$HOST_CAPTURE_DIR"
PROVENANCE_PROBLEMS="$HOST_CAPTURE_DIR/problems.txt"

restore_tracked_evidence() {
  # A previous evidence package may be committed and thus part of the worktree
  # state this run must measure. Restore it from HEAD before capturing, so the
  # capture observes the committed tree rather than our own cleanup step.
  local out_rel="${OUT#"$REPO"/}"
  if [ "$out_rel" != "$OUT" ] && win_git ls-files --error-unmatch "$out_rel" >/dev/null 2>&1; then
    win_git restore -- "$out_rel" >/dev/null 2>&1 || win_git checkout -- "$out_rel" >/dev/null 2>&1 || true
  fi
}

install_captured_provenance() {
  # Start a fresh evidence directory and install the captured host state.
  rm -rf "$OUT"
  mkdir -p "$OUT" "$PROVENANCE_DIR" "$PROVENANCE_DIR/host"
  : > "$RUNLOG"
  cp -a "$HOST_CAPTURE_DIR/." "$PROVENANCE_DIR/host/"
  # The capture-local problems file is not part of the host block layout; the
  # canonical problems file lives at provenance/problems.txt (installed below).
  rm -f "$PROVENANCE_DIR/host/problems.txt"
  PROVENANCE_PROBLEMS="$PROVENANCE_DIR/problems.txt"
  if [ -s "$HOST_CAPTURE_DIR/problems.txt" ]; then
    cp "$HOST_CAPTURE_DIR/problems.txt" "$PROVENANCE_PROBLEMS"
  else
    : > "$PROVENANCE_PROBLEMS"
  fi
  HOST_DIR="$PROVENANCE_DIR/host"
}

prov_problem() { printf '%s\n' "$*" >> "$PROVENANCE_PROBLEMS"; say "PROVENANCE: $*"; }

capture_host_provenance() {
  mkdir -p "$HOST_DIR"
  : > "$PROVENANCE_PROBLEMS"
  local head="" branch="" win_ok=0 wsl_ok=0
  if win_git rev-parse HEAD >/dev/null 2>&1; then
    win_ok=1
    head=$(win_git rev-parse HEAD)
    branch=$(win_git rev-parse --abbrev-ref HEAD)
  fi
  if wsl_git rev-parse HEAD >/dev/null 2>&1; then
    wsl_ok=1
    [ -n "$head" ] || head=$(wsl_git rev-parse HEAD)
    [ -n "$branch" ] || branch=$(wsl_git rev-parse --abbrev-ref HEAD)
  fi
  if ! [[ "$head" =~ ^[0-9a-f]{40}$ ]]; then
    prov_problem "HOST_HEAD_UNRESOLVED (windows_git=$win_ok wsl_git=$wsl_ok value=${head:-<empty>})"
    head=""
  fi
  printf '%s\n' "$head" > "$HOST_DIR/head.txt"
  printf '%s\n' "$branch" > "$HOST_DIR/branch.txt"
  printf 'repo=%s\nwinrepo=%s\nwindows_git=%s\nwindows_git_resolved=%s\nwsl_git_resolved=%s\n' \
    "$REPO" "$WINREPO" "$WIN_GIT" "$win_ok" "$wsl_ok" > "$HOST_DIR/git-resolution.txt"
  [ "$wsl_ok" = 1 ] || prov_problem "HOST_RUNTIME_GIT_UNRESOLVED"
  [ "$win_ok" = 1 ] || prov_problem "HOST_CHECKOUT_GIT_UNRESOLVED"

  if [ "$win_ok" = 1 ]; then
    win_git status --porcelain=v1 > "$HOST_DIR/status.txt" 2>&1 || true
    win_git status --porcelain=v1 --untracked-files=no > "$HOST_DIR/status-tracked.txt" 2>&1 || true
    win_git diff HEAD --binary > "$HOST_DIR/worktree.patch" 2> "$HOST_DIR/worktree-patch.err" || true
    win_git remote get-url origin > "$HOST_DIR/remote.txt" 2>&1 || true
    win_git log -1 --format='%H%n%cI%n%s' > "$HOST_DIR/commit.txt" 2>&1 || true
    win_git rev-parse --show-toplevel > "$HOST_DIR/toplevel.txt" 2>&1 || true
  fi
  if [ "$wsl_ok" = 1 ]; then
    wsl_git status --porcelain=v1 > "$HOST_DIR/wsl-status.txt" 2>&1 || true
    wsl_git status --porcelain=v1 --untracked-files=no > "$HOST_DIR/wsl-status-tracked.txt" 2>&1 || true
    wsl_git diff --ignore-space-at-eol --binary HEAD > "$HOST_DIR/wsl-diff-ignore-eol.patch" 2>/dev/null || true
    # The full runtime-view diff is drvfs-CRLF dominated and can be tens of MB.
    # It is not archived byte-for-byte: the empty EOL-insensitive diff plus the
    # recorded digest/byte-count prove that the runtime view differs only by EOL.
    wsl_git diff HEAD --binary 2>/dev/null | tee "$WORK/wsl-view.patch" \
      | sha256sum | awk '{print $1}' > "$HOST_DIR/wsl-view-patch.sha256" || true
    wc -c < "$WORK/wsl-view.patch" > "$HOST_DIR/wsl-view-patch.bytes" 2>/dev/null || true
    rm -f "$WORK/wsl-view.patch"
    printf 'core.autocrlf=%s\ncore.eol=%s\n' \
      "$(wsl_git config --get core.autocrlf 2>/dev/null || echo unset)" \
      "$(wsl_git config --get core.eol 2>/dev/null || echo unset)" > "$HOST_DIR/wsl-git-config.txt"
  fi

  local tracked_dirty=0 untracked_count=0 untracked_participating=0
  if [ -f "$HOST_DIR/status-tracked.txt" ]; then
    tracked_dirty=$(grep -c . "$HOST_DIR/status-tracked.txt" 2>/dev/null || true)
    [ -n "$tracked_dirty" ] || tracked_dirty=0
  else
    prov_problem "HOST_TRACKED_STATUS_MISSING"
    tracked_dirty=0
  fi
  if [ -f "$HOST_DIR/status.txt" ]; then
    grep '^??' "$HOST_DIR/status.txt" 2>/dev/null | sed 's/^?? //' > "$HOST_DIR/untracked.txt" || true
    untracked_count=$(grep -c . "$HOST_DIR/untracked.txt" 2>/dev/null || true)
    [ -n "$untracked_count" ] || untracked_count=0
    grep -vE '^(\.agent-tmp/|artifacts/|pytest-tmp-|tmpl[0-9a-z]+/)' "$HOST_DIR/untracked.txt" > "$HOST_DIR/untracked-participating.txt" 2>/dev/null || true
    untracked_participating=$(grep -c . "$HOST_DIR/untracked-participating.txt" 2>/dev/null || true)
    [ -n "$untracked_participating" ] || untracked_participating=0
  else
    prov_problem "HOST_STATUS_MISSING"
  fi
  [ "$untracked_participating" = 0 ] || prov_problem "HOST_UNTRACKED_PARTICIPATING_FILES"

  local patch_sha="" patch_bytes=0 patch_present=0 wsl_eol_only=0 wsl_tracked_dirty=0
  if [ -f "$HOST_DIR/worktree.patch" ]; then
    patch_present=1
    patch_bytes=$(wc -c < "$HOST_DIR/worktree.patch" 2>/dev/null || echo 0)
    patch_sha=$(sha256sum "$HOST_DIR/worktree.patch" | awk '{print $1}')
  fi
  if [ "$tracked_dirty" != 0 ] && [ "$patch_bytes" = 0 ]; then
    prov_problem "HOST_DIRTY_WITHOUT_PATCH"
  fi
  if [ -f "$HOST_DIR/wsl-status-tracked.txt" ]; then
    wsl_tracked_dirty=$(grep -c . "$HOST_DIR/wsl-status-tracked.txt" 2>/dev/null || true)
    [ -n "$wsl_tracked_dirty" ] || wsl_tracked_dirty=0
  fi
  if [ "$wsl_tracked_dirty" != 0 ] && [ -f "$HOST_DIR/wsl-diff-ignore-eol.patch" ] \
     && [ ! -s "$HOST_DIR/wsl-diff-ignore-eol.patch" ]; then
    wsl_eol_only=1
  fi

  {
    echo "repo=$REPO"
    echo "winrepo=$WINREPO"
    echo "head=$head"
    echo "branch=$branch"
    echo "commit_date_and_subject=$(tr '\n' '|' < "$HOST_DIR/commit.txt" 2>/dev/null || true)"
    echo "remote=$(cat "$HOST_DIR/remote.txt" 2>/dev/null || true)"
    echo "checkout_view=windows-git"
    echo "runtime_view=wsl-git"
    echo "tracked_dirty=$tracked_dirty"
    echo "untracked_count=$untracked_count"
    echo "untracked_participating=$untracked_participating"
    echo "patch_present=$patch_present"
    echo "patch_bytes=$patch_bytes"
    echo "patch_sha256=$patch_sha"
    echo "wsl_tracked_dirty=$wsl_tracked_dirty"
    echo "wsl_eol_only=$wsl_eol_only"
    echo "wsl_patch_sha256=$(cat "$HOST_DIR/wsl-view-patch.sha256" 2>/dev/null || true)"
    echo "wsl_patch_bytes=$(cat "$HOST_DIR/wsl-view-patch.bytes" 2>/dev/null || true)"
  } > "$HOST_DIR/summary.txt"
  say "host head: ${head:-<unresolved>} branch: ${branch:-<unresolved>} tracked_dirty=$tracked_dirty patch_sha256=${patch_sha:-<none>}"
}

capture_component_identities() {
  mkdir -p "$PROVENANCE_DIR/components"
  sha256sum "$PROVIDER_BIN" > "$OUT/provider-sha256.txt"
  go version -m "$PROVIDER_BIN" > "$OUT/provider-buildinfo.txt" 2>&1 || true
  sha256sum "$MOCK_AMF" > "$OUT/mock-amf-sha256.txt"
  go version -m "$MOCK_AMF" >> "$OUT/mock-amf-sha256.txt" 2>&1 || true
  sha256sum "$PLUGIN_PKG/bin/ca-openamsm-plugin" "$PLUGIN_PKG/plugin.yaml" > "$OUT/plugin-sha256.txt"
  go version -m "$PLUGIN_PKG/bin/ca-openamsm-plugin" >> "$OUT/plugin-sha256.txt" 2>&1 || true
  sha256sum "$SIDECAR" > "$OUT/sidecar-sha256.txt"

  local provider_head="unavailable" provider_dirty="unavailable"
  if [ -e "$PROVIDER_SOURCE_WORKTREE/.git" ]; then
    provider_head=$(win_git_at "$PROVIDER_SOURCE_WORKTREE" rev-parse HEAD 2>/dev/null \
      || git -C "$PROVIDER_SOURCE_WORKTREE" rev-parse HEAD 2>/dev/null || echo unresolved)
    provider_dirty=$(
      { win_git_at "$PROVIDER_SOURCE_WORKTREE" status --porcelain --untracked-files=no 2>/dev/null \
          || git -C "$PROVIDER_SOURCE_WORKTREE" status --porcelain --untracked-files=no 2>/dev/null; } \
        | wc -l | tr -d ' '
    )
    [ -n "$provider_dirty" ] || provider_dirty=0
  fi
  local amf_head="unavailable" amf_dirty="unavailable"
  if [ -e "$MOCK_AMF_SOURCE_WORKTREE/.git" ]; then
    amf_head=$(win_git_at "$MOCK_AMF_SOURCE_WORKTREE" rev-parse HEAD 2>/dev/null \
      || git -C "$MOCK_AMF_SOURCE_WORKTREE" rev-parse HEAD 2>/dev/null || echo unresolved)
    amf_dirty=$(
      { win_git_at "$MOCK_AMF_SOURCE_WORKTREE" status --porcelain --untracked-files=no 2>/dev/null \
          || git -C "$MOCK_AMF_SOURCE_WORKTREE" status --porcelain --untracked-files=no 2>/dev/null; } \
        | wc -l | tr -d ' '
    )
    [ -n "$amf_dirty" ] || amf_dirty=0
  fi
  {
    echo "provider_repo=$PROVIDER_SOURCE_REPO"
    echo "provider_commit=$PROVIDER_SOURCE_COMMIT"
    echo "provider_worktree=$PROVIDER_SOURCE_WORKTREE"
    echo "provider_worktree_head=$provider_head"
    echo "provider_worktree_dirty=$provider_dirty"
    echo "provider_binary=$PROVIDER_BIN"
    echo "provider_expected_sha256=$EXPECTED_PROVIDER_SHA"
    echo "provider_build_command=CGO_ENABLED=1 GOWORK=off GOPROXY=off go build -o ca-client-tools ./cmd/ca-client-tools"
    echo "plugin_repo=$PLUGIN_SOURCE_REPO"
    echo "plugin_commit=$PLUGIN_SOURCE_COMMIT"
    echo "plugin_package=$PLUGIN_PKG"
    echo "plugin_build_command=git archive <plugin_commit> | tar -x; GOWORK=off GOPROXY=off CGO_ENABLED=0 go build -buildvcs=false -trimpath -o bin/ca-openamsm-plugin ./cmd/openamsm-plugin"
    echo "mock_amf_repo=$MOCK_AMF_SOURCE_REPO"
    echo "mock_amf_commit=$MOCK_AMF_SOURCE_COMMIT"
    echo "mock_amf_worktree=$MOCK_AMF_SOURCE_WORKTREE"
    echo "mock_amf_worktree_head=$amf_head"
    echo "mock_amf_worktree_dirty=$amf_dirty"
    echo "mock_amf_binary=$MOCK_AMF"
    echo "mock_amf_build_command=CGO_ENABLED=0 GOWORK=off GOPROXY=off go build -trimpath -o mock-amf ./cmd/mock-amf"
    echo "owner_envroot=$ENVROOT"
    echo "owner_env_head=$(git -C "$ENVROOT" rev-parse HEAD 2>/dev/null || echo unresolved)"
    echo "owner_env_dirty=$(git -C "$ENVROOT" status --porcelain 2>/dev/null | wc -l | tr -d ' ')"
    echo "owner_upstream_tree=$(awk -F= '/^source.tree_sha256=/ {print $2}' "$OUT/owner-build-identity.txt")"
    echo "owner_patch_identity=$(awk -F= '/^patch_identity=/ {print $2}' "$OUT/owner-build-identity.txt")"
    echo "owner_build_identity=$OWNER_BUILD_IDENTITY"
  } > "$PROVENANCE_DIR/components/identities.txt"
  ( cd "$ENVROOT/patches/openamsm" 2>/dev/null && sha256sum *.patch 2>/dev/null | sort ) > "$PROVENANCE_DIR/components/owner-patches.sha256" || true
  local owner_patch_count
  owner_patch_count=$(grep -c . "$PROVENANCE_DIR/components/owner-patches.sha256" 2>/dev/null || true)
  printf 'owner_patch_count=%s\n' "${owner_patch_count:-0}" >> "$PROVENANCE_DIR/components/identities.txt"
}

verify_artifact_provenance() {
  local manifest="$ARTIFACT_ROOT/ARTIFACT-PROVENANCE.json"
  if [ ! -f "$manifest" ]; then
    prov_problem "ARTIFACT_PROVENANCE_MANIFEST_MISSING ($manifest)"
    return 1
  fi
  local args=(--verify --root "$ARTIFACT_ROOT" --out "$PROVENANCE_DIR/artifact-provenance-verify.json")
  [ -f "$COMPILER_BIN" ] && args+=(--compiler-binary "$COMPILER_BIN")
  if ! "$PY" "$LAB/artifact-provenance.py" "${args[@]}" > "$PROVENANCE_DIR/artifact-provenance-verify.txt" 2>&1; then
    prov_problem "ARTIFACT_PROVENANCE_INVALID (see provenance/artifact-provenance-verify.txt)"
    return 1
  fi
  mkdir -p "$PROVENANCE_DIR/artifacts"
  local skill
  for skill in establish-pdu-session-mas modify-pdu-session-mas release-pdu-session-mas; do
    rm -rf "$PROVENANCE_DIR/artifacts/$skill"
    cp -a "$ARTIFACT_ROOT/$skill" "$PROVENANCE_DIR/artifacts/$skill"
  done
  cp "$manifest" "$PROVENANCE_DIR/ARTIFACT-PROVENANCE.json"
  if [ -d "$ARTIFACT_ROOT/build-evidence" ]; then
    rm -rf "$PROVENANCE_DIR/build-evidence"
    cp -a "$ARTIFACT_ROOT/build-evidence" "$PROVENANCE_DIR/build-evidence"
  else
    prov_problem "ARTIFACT_BUILD_EVIDENCE_MISSING"
    return 1
  fi
  if [ -f "$COMPILER_BIN" ]; then
    sha256sum "$COMPILER_BIN" > "$PROVENANCE_DIR/components/compiler-binary.sha256"
  else
    prov_problem "COMPILER_BINARY_UNAVAILABLE ($COMPILER_BIN)"
  fi
  return 0
}

# ===========================================================================
# Capture the executed Host checkout/runtime state BEFORE touching our own
# evidence directory (a previous package may be committed and therefore part of
# the state being measured). The fresh package directory is installed after.
restore_tracked_evidence
capture_host_provenance
install_captured_provenance
say "captured host head: $(awk -F= '/^head=/ {print $2}' "$HOST_DIR/summary.txt" 2>/dev/null)"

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

# Issue #224: the Host checkout/runtime state was already captured before the
# fresh evidence directory was installed. Capture only the component identities
# and verify the Compiler /2 artifact provenance here.
capture_component_identities
if ! verify_artifact_provenance; then
  say "artifact provenance verification failed; continuing so the failure is archived"
fi

HOST_HEAD=$(awk -F= '/^head=/ {print $2}' "$PROVENANCE_DIR/host/summary.txt" 2>/dev/null || true)
HOST_BRANCH=$(awk -F= '/^branch=/ {print $2}' "$PROVENANCE_DIR/host/summary.txt" 2>/dev/null || true)
HOST_DIRTY=$(awk -F= '/^tracked_dirty=/ {print $2}' "$PROVENANCE_DIR/host/summary.txt" 2>/dev/null || true)
HOST_PATCH_SHA=$(awk -F= '/^patch_sha256=/ {print $2}' "$PROVENANCE_DIR/host/summary.txt" 2>/dev/null || true)
{
  echo "run_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "host_python=$("$PY" -V 2>&1) (WSL; Provider ELF)"
  echo "repo=$REPO"
  echo "host_head=${HOST_HEAD:-unknown}"
  echo "host_branch=${HOST_BRANCH:-unknown}"
  echo "host_worktree_tracked_dirty=${HOST_DIRTY:-unknown}"
  echo "host_worktree_patch_sha256=${HOST_PATCH_SHA:-none}"
  echo "host_provenance=$PROVENANCE_DIR/host/summary.txt"
  echo "envroot=$ENVROOT owner_build_identity=$OWNER_BUILD_IDENTITY"
  echo "provider_bin=$PROVIDER_BIN"
  echo "mock_amf_bin=$MOCK_AMF"
  echo "plugin_pkg=$PLUGIN_PKG"
  echo "artifact_root=$ARTIFACT_ROOT"
  echo "establish_artifact=$ESTABLISH_ARTIFACT"
  echo "compiler_bin=$COMPILER_BIN"
  echo "sidecar=$SIDECAR"
  echo "gateway=$GATEWAY amf_listen=$AMF_LISTEN"
  echo "supi=$SUPI psi=$PSI receipts_dir=$RECEIPTS_DIR"
  echo "uname=$(uname -a)"
  echo "go=$(go version 2>&1)"
} > "$OUT/environment.txt"

# Complete executed artifact trees (Issue #224): archived under
# provenance/artifacts/<skill>/ by verify_artifact_provenance, and per-tree
# sha256 manifests are kept in the historical artifact-*-sha256.txt files.
for skill in establish modify release; do
  ( cd "$PROVENANCE_DIR/artifacts/$skill-pdu-session-mas" 2>/dev/null \
      && find . -type f -print0 | sort -z | xargs -0 sha256sum ) > "$OUT/artifact-$skill-sha256.txt" 2>&1 || true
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
run_finalizer() {
  "$PY" "$LAB/finalize-lifecycle-evidence.py" "$OUT" 2>&1 | tee -a "$RUNLOG"
  FINAL_RC=${PIPESTATUS[0]}
}
run_provenance_verifier() {
  "$PY" "$LAB/verify-provenance.py" \
    --evidence "$OUT" \
    --pins "$LAB/provenance-pins.json" \
    --out "$PROVENANCE_DIR/provenance-verification.json" \
    --provider-binary "$PROVIDER_BIN" \
    --plugin-binary "$PLUGIN_PKG/bin/ca-openamsm-plugin" \
    --plugin-manifest "$PLUGIN_PKG/plugin.yaml" \
    --mock-amf-binary "$MOCK_AMF" \
    --compiler-binary "$COMPILER_BIN" \
    --sidecar "$SIDECAR" \
    --envroot "$ENVROOT" \
    --compute-owner-identity "$LAB/compute-owner-identity.sh" \
    > "$PROVENANCE_DIR/verification.txt" 2>&1
  return $?
}
write_sums() {
  ( cd "$OUT" && find . -type f \
      ! -name SHA256SUMS \
      ! -name run.log \
      ! -name verification.txt \
      ! -name provenance-verification.json \
      ! -name verification-sums.json \
      -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS ) || true
}
run_finalizer
write_sums

say "=== 7b. independent provenance verification (Issue #224) ==="
run_provenance_verifier
PROV_RC=$?
if [ "$PROV_RC" = 0 ]; then
  say "provenance verification PASS"
else
  say "provenance verification FAILED; re-finalizing with the failure recorded"
  printf '%s\n' "PROVENANCE_INCOMPLETE: independent verification failed (see provenance/verification.txt)" >> "$PROVENANCE_PROBLEMS"
  run_finalizer
  write_sums
  run_provenance_verifier || true
  [ "$FINAL_RC" = 0 ] && FINAL_RC=1
fi
tail -40 "$PROVENANCE_DIR/verification.txt" 2>/dev/null | tee -a "$RUNLOG" || true
{
  echo "provenance_verification_rc=$PROV_RC"
  if [ -s "$PROVENANCE_PROBLEMS" ] || [ "$PROV_RC" != 0 ]; then
    echo "provenance_status=PROVENANCE_INCOMPLETE"
  else
    echo "provenance_status=PROVENANCE_COMPLETE"
  fi
  cat "$PROVENANCE_PROBLEMS" 2>/dev/null || true
} > "$PROVENANCE_DIR/status.txt"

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

printf 'finalizer_exit=%s\n' "$FINAL_RC" > "$OUT/run-outcome.txt"
cat "$PROVENANCE_DIR/status.txt" >> "$OUT/run-outcome.txt" 2>/dev/null || true
write_sums
# Final index-only check. The verifier report files are excluded from the
# indexed set, so this run cannot invalidate SHA256SUMS.
"$PY" "$LAB/verify-provenance.py" --evidence "$OUT" --pins "$LAB/provenance-pins.json" \
  --sums-only > "$PROVENANCE_DIR/verification-sums.json" 2>&1
SUMS_RC=$?
if [ "$SUMS_RC" != 0 ]; then
  say "final SHA256SUMS index check FAILED (provenance/verification-sums.json)"
  PROV_RC=1
  [ "$FINAL_RC" = 0 ] && FINAL_RC=1
else
  say "final SHA256SUMS index check PASS"
fi
say "evidence: $OUT"
say "done finalizer_rc=$FINAL_RC provenance_rc=$PROV_RC sums_rc=$SUMS_RC"
exit "$FINAL_RC"
