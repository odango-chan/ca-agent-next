# SR-010 Stage M 鈥?Artifact / Host / Component Provenance锛圛ssue #224锛?
> 鏂囨。绫诲瀷锛氬疄鐜颁笌璇佹嵁璁捐锛圛ssue #224锛?> 鏃ユ湡锛?026-12-09
> 浣滆€咃細DeepSeek Harness / Stage-M remediation
> 鍏宠仈锛氱埗杩借釜 [#197](https://github.com/odango-chan/ca-agent-next/issues/197) / 瀹炴柦 PR [#221](https://github.com/odango-chan/ca-agent-next/pull/221)锛圤PEN / Draft锛? 涓撻」 [#224](https://github.com/odango-chan/ca-agent-next/issues/224)
> 杩愯璇佹嵁锛歚artifacts/acceptance/20261209-sr010-lifecycle-provenance/`

## 1. 鐩爣

涓哄悓涓€鐪熷疄浼氳瘽锛圕reate 鈫?QoS Modify 鈫?Release锛夊缓绔?*鏈€灏忋€佸畬鏁淬€佸彲鏈哄櫒鏍搁獙**鐨勮繍琛?provenance锛屽洖绛旓細

1. 涓変唤 Skill 鐨勬簮鎻愪氦銆侀€愭枃浠?SHA-256锛?2. 涓変唤**瀹屾暣** Compiler `/2` Artifact锛堜笉鍙槸鍝堝笇鍒楄〃锛夛紱
3. Compiler 鐗堟湰 / Commit / 浜岃繘鍒?SHA-256 / Build 鍛戒护锛?4. **瀹為檯杩愯 Host** 鐨?40 浣?Commit銆佸垎鏀€佸伐浣滃尯鐘舵€侊紙PR Head 涓嶅緱浠ｆ浛杩愯 Head锛夛紱
5. Provider / Provider sidecar / ca-openamsm-plugin / Mock AMF / Owner 鐨勭簿纭増鏈笌 Build Identity锛?6. 浠讳綍蹇呰瀛楁缂哄け鏃?`PROVENANCE_INCOMPLETE`锛屼笉寰楁姤鍙鐜版€?PASS锛?7. 鐙珛鑴氭湰鏍￠獙涓婅堪鍏ㄩ儴韬唤涓?`SHA256SUMS`锛?8. 鐢ㄨ provenance 閲嶈窇鍚屼竴浼氳瘽骞跺綊妗ｈ瘉鎹€?
闈炵洰鏍囷細涓嶆柊澧炵鍚?/ Trust Registry / 鍖呭畬鏁存€т綋绯伙紱涓嶆妸 Draft Skill 鍊欓€夎鎴愭寮?Release锛涗笉鍥?provenance 琛ラ綈鑰屽０绉?#222 / #223 / #225 閫氳繃銆?
## 2. 鍥哄畾蹇収锛堟湰杞疄闄呭€硷級

| 椤?| 绮剧‘鍊?|
|---|---|
| 鎵ц Host Head锛堟湰娆¤繍琛岋紝`provenance.json#host.head`锛?| `11c81fb05747834d9c5a081472be411867892a33`锛堝垎鏀?`feat/sr-010-create-ingress-e2e`锛孊ase main `05319caf36e14f24c170d7a5c960777824f56e1f`锛?|
| PR #221 review snapshot | 杩愯鍚庝粎鏂板璇佹嵁/鏂囨。鐨勬彁浜わ紙绮剧‘ Head 瑙?PR 椤甸潰涓?#197 鍥炲～璇勮锛?|
| Skill source | `odango-chan/ca-skills` PR #105锛圤PEN / Draft锛塰ead `41c19872dbc93231bcd31df2e8a509f1eceaf21a`锛宐ase `8f5679afe4bc434333ec6e028f7bf7f06b199c1b` |
| Compiler | `ca-skill-compiler` `v3.0.0`锛歵ag object `8108593e8978aa979a7c86f5cdd8cdf244b47760` 鈫?commit `15935d345f153e7898a59089480131145109b27a`锛沇indows 浜岃繘鍒?`skillc2_v3.0.0_windows_amd64.exe` sha256 `65e9ffd8432339598af09ed31cf442b32bdfb07e44f930c7f1340ff034ca1342` |
| Provider | `ca-client-tools` PR #59 head `6ac964561406353e4699a0bb6213c998e37c7ea9`锛屼簩杩涘埗 sha256 `2179833e1270dba4cc447fcf58a2ff405f4871f2ff24430d2254ccc704c7972f` |
| Provider sidecar | `tests/e2e/artifacts/provider/runtime-bindings-owner160.yaml` sha256 `bcd838a8e8b7e77de58a17cbd3435cc0be5b2ce72da4ae74be352453a817a3b3` |
| Plugin | `ca-openamsm-plugin` `c821f4e027a1ac0dff599367e0b694a577d8f25b`锛屼簩杩涘埗 sha256 `99ffa897鈥?0d35`锛宍plugin.yaml` sha256 `caae76cb鈥ba4b` |
| Mock AMF | `env-5gc-sim` `fb8aa523167df51deaa2980d8d0feadf1bfc2e62`锛屼簩杩涘埗 sha256 `31c05915鈥?c99e` |
| Owner | `owner-mas-1.6.0` tag `989e064cc02d4851d1e334a226bbcfd37524d5a3`锛涜繍琛?build identity `sha256:5837a9a097a7bf0b5116199f2f9f5e2ddca0e2c2ae7fc19f2fc1ee87b55fe35b`锛坲pstream tree `7dfe5a3d鈥 + 鏈夊簭 patch 閾撅級 |

杩欎簺鍊奸泦涓湪 `scripts/e2e/lab/provenance-pins.json`锛岃繍琛屾湡涓庣嫭绔嬫牎楠岄兘浠ュ畠涓哄敮涓€姣旇緝鍩哄噯銆?
## 3. 瀹炵幇

### 3.1 Artifact provenance锛堝彲绂荤嚎閲嶅锛?
鏂板 `scripts/e2e/lab/artifact-provenance.py`锛?
- `--generate` 浠庡浐瀹?ca-skills checkout + Compiler build evidence + 鍙屾閲嶅缓鎽樿鐢熸垚
  `tests/e2e/artifacts/ca-sl-1.6.0/ARTIFACT-PROVENANCE.json`锛?- `--verify` 鍙閲嶇畻骞?fail-closed銆?
鍏抽敭璁捐锛欳ompiler `/2` 鐨?`build-request.json` **鍐呭祵姣忎釜杈撳叆鏂囦欢鐨?base64**锛屽洜姝?鈥滄簮鎻愪氦 鈫?缂栬瘧杈撳叆 鈫?杈撳嚭 Artifact鈥?鐨勯摼鎺ュ彲浠ュ湪**鏃犵綉缁?*鏉′欢涓嬮€愬瓧鑺傞噸寤猴細

1. 瑙ｇ爜 `build-request.json` 鐨?`files[]`锛屾寜 path 涓?sha256 瀵圭収
   `ARTIFACT-PROVENANCE.json` 涓褰曠殑 `source.files`锛坈anonical Git blob 鍐呭锛夛紱
2. 姣忎釜 Artifact 鏍戦€愭枃浠?SHA-256锛岃绠?tree digest
   锛坄sha256(concat("<sha256>  <relpath>\n" for sorted entries))`锛夛紱
3. `build-result.json.outputFiles` 蹇呴』鍏ㄩ儴瀛樺湪浜?Artifact 鏍戯紝涓斾笉寰楁湁鏈０鏄庣殑澶氫綑鏂囦欢锛?4. 涓ゆ鐙珛閲嶅缓鐨?tree digest 蹇呴』鐩哥瓑**涓旂瓑浜庡綊妗ｆ爲**锛?5. Compiler 鐗堟湰 / Commit / tag object / 浜岃繘鍒?SHA-256 蹇呴』绛変簬鍥哄畾 release銆?
褰掓。鍐呭锛坄tests/e2e/artifacts/ca-sl-1.6.0/`锛夛細

- `establish-pdu-session-mas/`銆乣modify-pdu-session-mas/`銆乣release-pdu-session-mas/`锛氫笁浠藉畬鏁?`/2` Artifact锛坢anifest銆乸rocedure銆乺equest-schema銆乣when.checked.pb`銆乣when.types.pb`銆乮ngress-links锛夛紱
- `build-evidence/<skill>/{build-request,build-result,check-result,verify-result}.json`锛氬疄闄呮墽琛岀殑 Compiler 璇锋眰/缁撴灉锛?- `ARTIFACT-PROVENANCE.json`锛氶€愭枃浠朵笌 tree digest銆乻ource commit銆乥uild commands銆乨eterminism锛?- `PROVENANCE.md` / `SHA256SUMS.txt`锛氫汉璇绘憳瑕佸拰鐩綍瀹屾暣鎬с€?
### 3.2 Host provenance锛氫袱涓繀椤诲尯鍒嗙殑瑙嗗浘

鎵ц Host 鏄?**WSL Python 杩涚▼**锛屼粠 `/mnt/c/...` 璇诲彇宸ヤ綔鏍戯紱鑰?`.git` 鏄?Windows worktree 鎸囬拡
锛坄gitdir: C:/...`锛夛紝WSL git 鏃犳硶瑙ｆ瀽銆俙run-lifecycle-full.sh` 鐨?`capture_host_provenance`
鍦?*浠讳綍 lab 宸ヤ綔寮€濮嬪墠**鍚屾椂閲囬泦锛?
| 瑙嗗浘 | 閲囬泦 | 鐢ㄩ€?|
|---|---|---|
| checkout identity锛圵indows git锛?| `git rev-parse HEAD`銆乣rev-parse --abbrev-ref HEAD`銆乣status --porcelain`銆乣remote get-url origin`銆乣log -1` | 鐪熷疄婧愮爜鎻愪氦涓庡伐浣滃尯鐘舵€?|
| dirty patch | `git diff HEAD --binary` 鈫?`provenance/host/worktree.patch`锛岃褰曞瓧鑺傛暟涓?SHA-256 | 涓嶅共鍑€鏃跺繀椤诲綊妗ｅ疄闄呮墽琛?patch |
| runtime view锛圵SL git锛?| `status --porcelain --untracked-files=no`銆丒OL-insensitive diff銆乣core.autocrlf`/`core.eol`銆乺untime-view diff 鐨?SHA-256 涓庡瓧鑺傛暟 | 璇佹槑 drvfs 浠?CRLF 宸紓銆佹棤鍐呭宸紓锛?6 MB 绾?CRLF diff 鍙褰?digest/瀛楄妭鏁帮紝EOL-insensitive diff 蹇呴』涓虹┖锛?|

鍒ゅ畾瑙勫垯锛?
- HEAD 蹇呴』鏄?40 浣嶅崄鍏繘鍒讹紱鏃犳硶瑙ｆ瀽 鈫?`PROVENANCE_INCOMPLETE`锛堢粷涓嶅啓 `unknown` 鍚庣户缁綋浣?PASS锛夛紱
- tracked dirty 涓旀病鏈夊綊妗?patch 鈫?`PROVENANCE_INCOMPLETE`锛?- 鍙備笌鎵ц鐨勬湭璺熻釜鏂囦欢锛坄src/`銆乣scripts/` 绛夛紝鎺掗櫎 `.agent-tmp/` 绛?scratch锛夆啋 `PROVENANCE_INCOMPLETE`锛?- WSL runtime view 涓?checkout view 鐨勫樊寮傚繀椤诲彲鐢?`wsl_eol_only=true` 瑙ｉ噴锛圗OL-insensitive diff 涓虹┖锛夈€?
**PR Head 涓嶄細琚綋浣滆繍琛?Head**锛氳瘉鎹腑鐨?`host.head` 鏉ヨ嚜杩愯鍚姩鏃剁殑 `git rev-parse HEAD`銆?
### 3.3 缁勪欢韬唤

`capture_component_identities` 閲囬泦 Provider / Plugin / Mock AMF / Owner / sidecar锛?
- 浜岃繘鍒?SHA-256 涓?`go version -m`锛坴cs.revision / vcs.modified / toolchain锛夛紱
- 婧愪粨 commit銆佹簮鐮佸伐浣滄爲 HEAD 涓?dirty 鏁般€佹瀯寤哄懡浠わ紱
- Owner锛歚compute-owner-identity.sh` 閲嶇畻 upstream tree + patch chain锛屽苟璁板綍 env-openamsm 鏋勫缓鏍?HEAD / dirty / patch 娓呭崟 SHA-256锛?- 杩愯鏈熶笌 `provenance-pins.json` 涓嶄竴鑷?鈫?`PROVENANCE_INCOMPLETE`銆?
### 3.4 杩愯鏈熸帴绾?
`scripts/e2e/run-lifecycle-full.sh` 鍚姩鏃讹紙lab 涔嬪墠锛夋墽琛岋細

1. `capture_host_provenance`
2. `capture_component_identities`
3. `verify_artifact_provenance`锛坄artifact-provenance.py --verify`锛涘綊妗ｄ笁浠?Artifact 鏍?+ build evidence 鍒?`provenance/`锛?
杩愯缁撴潫锛坒inalizer 涔嬪悗锛夛細

4. `finalize-lifecycle-evidence.py` 姹囨€?`provenance.json` 涓?`semantics-status.json`锛屽苟鎶?provenance 瀹屾暣鎬х撼鍏ョ嫭绔嬫鏌ワ紱
5. `verify-provenance.py` 鐙珛閲嶇畻鍏ㄩ儴韬唤涓?`SHA256SUMS`锛涘け璐ユ椂閲嶆柊 finalize 鎶婂け璐ュ啓鍥炵姸鎬侊紝鏁翠綋 run 鍒?FAIL锛?6. 鑻ュけ璐ワ紝`provenance/problems.txt` 涓?`provenance/status.txt` 璁板綍 `PROVENANCE_INCOMPLETE`銆?
## 4. 鐙珛鏍￠獙锛坄scripts/e2e/lab/verify-provenance.py`锛?
涓嶄緷璧?finalizer 鐨勭粨璁猴紝鐙珛鎵ц锛堝叏閮ㄥ熀浜庤瘉鎹洰褰曞瓧鑺傦級锛?
- 蹇呴渶鏂囦欢榻愬叏锛沗SHA256SUMS` 瑕嗙洊璇佹嵁鐩綍鍐呴櫎鑷韩涓?`run.log` 澶栫殑鍏ㄩ儴鏂囦欢锛屽苟閫愭枃浠堕噸绠楋紱
- Host HEAD 涓?40 浣嶅崄鍏繘鍒讹紝涓?`provenance/host/head.txt`銆乣environment.txt`銆乣provenance.json` 涓夊涓€鑷达紱patch 鐨?SHA-256/瀛楄妭鏁伴噸绠楋紱runtime EOL-only 瑙嗗浘宸叉祴閲忥紱
- 涓変唤 Artifact 褰掓。鏍戦噸绠?digest 骞朵笌 `ARTIFACT-PROVENANCE.json`銆乣provenance.json` 涓€鑷达紱瑙ｇ爜 `build-request.json` 寰楀埌杈撳叆鍝堝笇锛屼笌鍥哄畾婧愭彁浜ょ殑閫愭枃浠跺搱甯屼竴鑷达紱涓ゆ閲嶅缓 digest 涓€鑷翠笖绛変簬褰掓。鏍戯紱Compiler 韬唤涓庡浐瀹?release 涓€鑷达紱
- Provider / Plugin / Mock AMF / Owner / sidecar / Compiler 韬唤涓?`provenance-pins.json` 涓€鑷达紱鎻愪緵浜嗘椿浣撲簩杩涘埗璺緞鏃?*閲嶆柊璁＄畻**鍏?SHA-256锛汷wner identity 閫氳繃 `compute-owner-identity.sh` 閲嶇畻锛?- 鎵€鏈?Owner receipts 蹇呴』 `TERMINAL/COMMITTED` 涓?`owner.buildIdentity` 绛変簬鍥哄畾 Owner identity锛?- `semantics-status.json` 蹇呴』鍒嗙淮搴︽姤鍛婏紙涓氬姟鍓綔鐢?/ 浜у搧 Predicate / Decode 鏁版嵁娑堣垂 / Plugin ingress / Provenance锛夛紝涓?#222/#223/#225 缁村害涓嶅緱琚爣涓?PASS锛堥槻姝㈢敤涓氬姟 PASS 鎺ㄥ鍏朵粬缁村害 PASS锛夈€?
浠讳竴椤瑰け璐?鈫?閫€鍑虹爜闈?0锛岃瘉鎹姸鎬?`PROVENANCE_INCOMPLETE`銆?
`SHA256SUMS` 瑕嗙洊鍏ㄩ儴杩愯璇佹嵁鏂囦欢锛涙牎楠屽櫒鑷韩浜у嚭鐨勬姤鍛?锛坄provenance/verification.txt`銆乣provenance/provenance-verification.json`銆?`provenance/verification-sums.json`锛変笌 `run.log` 涓嶈繘鍏ョ储寮曢泦锛屽洜姝ゆ牎楠屽櫒鍙湪鏈€缁堢储寮?鍐欏叆鍓嶅悗閲嶅杩愯鑰屼笉浼氫娇绱㈠紩澶辨晥锛涙渶缁堢储寮曞啓瀹屽悗鍙﹀仛涓€娆?`--sums-only` **绱㈠紩瀹屾暣鎬?*
鏍￠獙锛堣姹傛渶灏忔潯鐩暟涓庢牳蹇冩枃浠跺潎鍦ㄧ储寮曚腑锛岄槻姝㈢┖璇佹嵁鐩綍绌鸿窇 PASS锛夈€傚畬鏁?provenance
璇箟鏍￠獙鐢卞悓涓€鑴氭湰鐨勯粯璁ゆā寮忓畬鎴愶紝`--sums-only` 涓嶆槸瀹屾暣鏍￠獙銆?
## 5. 澶嶇幇

```bash
# 1) 閲嶆柊鐢熸垚 artifact provenance锛堥渶瑕佸浐瀹?ca-skills checkout銆丆ompiler 浜岃繘鍒躲€佷袱娆￠噸寤烘憳瑕侊級
#    娉ㄦ剰锛?-source-checkout 蹇呴』鏄?pinned commit 鐨?canonical LF锛坓it blob锛夊唴瀹癸紱
#    CRLF working tree 浼氬緱鍒颁笉鍚岀殑 source digest锛屼笉鑳界敤浜庣敓鎴愩€?#    鏈疆瀹為檯杈撳叆锛歝a-skills `41c19872` 鐨?git-archive 鏍戯紙canonical LF锛夈€?#    Stage-M 鎵ц杩囩殑 `.agent-tmp/skill-validation/artifacts` build evidence銆?#    涓ゆ鐙珛閲嶅缓鐨?summary锛坄.agent-tmp/provenance-rebuild/rebuild-summary.json`锛夈€?uv run --no-sync --locked --group dev --extra plugins python \
  scripts/e2e/lab/artifact-provenance.py --generate \
  --root tests/e2e/artifacts/ca-sl-1.6.0 \
  --source-checkout <ca-skills @ 41c19872, canonical LF> \
  --build-evidence-source <stage-m build evidence> \
  --rebuild-summary <two-run summary.json> \
  --compiler-binary <skillc2_v3.0.0_windows_amd64.exe>

# 2) 鏍￠獙
uv run --no-sync --locked --group dev --extra plugins python \
  scripts/e2e/lab/artifact-provenance.py --verify \
  --root tests/e2e/artifacts/ca-sl-1.6.0 \
  --compiler-binary <skillc2_v3.0.0_windows_amd64.exe>

# 3) 鐪熷疄浼氳瘽閲嶈窇锛圵SL锛屽悓涓€ SUPI/PSI/generation锛?bash scripts/e2e/run-lifecycle-full.sh
# -> artifacts/acceptance/20261209-sr010-lifecycle-provenance/

# 4) 鐙珛 provenance 鏍￠獙锛堣繍琛岃剼鏈細鑷姩鎵ц锛涗篃鍙崟鐙繍琛岋級
uv run --no-sync --locked --group dev --extra plugins python \
  scripts/e2e/lab/verify-provenance.py --evidence <evidence-dir> \
  --pins scripts/e2e/lab/provenance-pins.json
```

## 6. Issue #224 Acceptance 鐘舵€?
| AC | 鐘舵€?| 璇佹嵁 |
|---|---|---|
| 涓変唤 Skill Source 瀹屾暣 40 浣?Commit + 婧愭枃浠惰矾寰?+ SHA-256锛屾爣娉ㄦ寮?Release / Draft 鍊欓€?| **DONE** | `ARTIFACT-PROVENANCE.json` `skillSource` + `skills[].source.files`锛涙槑纭?`OPEN/DRAFT (candidate, not a release)` |
| 涓変唤瀹屾暣 `/2` Artifact 褰掓。,涓嶅彧鍝堝笇鍒楄〃 | **DONE** | `tests/e2e/artifacts/ca-sl-1.6.0/<skill>/`锛?2 files锛? 杩愯璇佹嵁 `provenance/artifacts/` |
| Compiler 鐗堟湰 / 绮剧‘ Commit / 鍙戝竷璧勪骇 SHA-256 / Build 鍛戒护 / 杈撳叆婧?/ 杈撳嚭鏂囦欢娓呭崟锛涚嫭绔嬪寤洪€愭枃浠舵牳瀵?| **DONE** | `compiler` block銆乣build-evidence/`銆佷袱娆＄嫭绔嬮噸寤?tree digest 鐩哥瓑涓旂瓑浜庡綊妗ｆ爲 |
| 杩愯鍚姩閲囬泦 Host `git rev-parse HEAD` / branch / `status --porcelain`锛涜剰宸ヤ綔鍖哄綊妗?patch + SHA-256锛涚姝?PR Head 浠ｆ浛 | **DONE**锛堟湰杞繍琛岃璇佹嵁 `provenance/host/`锛?| `run-lifecycle-full.sh` `capture_host_provenance`锛沗provenance.json#host` |
| Provider / sidecar / plugin / Mock AMF / Owner 绮剧‘鐗堟湰鎴?Build Identity | **DONE** | `provenance-pins.json` + `provenance/components/*` + `go version -m` |
| 蹇呰瀛楁鏈煡 鈫?`PROVENANCE_INCOMPLETE`锛屼笉寰楁姤 PASS | **DONE** | finalizer `incompleteReasons` + verifier 閫€鍑虹爜 + `provenance/status.txt` |
| 鐙珛楠岃瘉鑴氭湰鏍￠獙 Source/Artifact/Compiler/Host/Provider/Plugin/MockAMF/Owner + SHA256SUMS | **DONE** | `scripts/e2e/lab/verify-provenance.py`锛涜繍琛岃緭鍑?`provenance/verification.txt` |
| 鍥哄畾 Provenance 閲嶈窇鍚屼竴浼氳瘽锛岃瘉鎹搴旀渶缁堝彈娴?Head | **DONE**锛堣杩愯璇佹嵁锛?| `artifacts/acceptance/20261209-sr010-lifecycle-provenance/`锛沗host.head` = 璇ユ杩愯 Head |

## 7. 杈圭晫涓庡凡鐭ラ檺鍒?
- 涓変唤 Skill 鍙湪 **ca-skills PR #105锛圤PEN / Draft锛?*锛屼笉鏄寮?Skill Release锛沗ca-sl-1.6.0` 鏄瑷€ Release锛屼笉鍚湰娆￠噸鍐欑殑鐢熷懡鍛ㄦ湡鍖呫€?- 璇佹嵁鎻愪氦锛坋vidence-only commit锛夊彂鐢熷湪杩愯涔嬪悗锛沗provenance.json#host.head` 鏄?*杩愯 Head**锛岃€?PR 鏈€缁?Head 浼氬涓€涓彧鍚瘉鎹?鏂囨。鐨勬彁浜ゃ€傚鏍告椂浠?`git diff <run_head>..<final_head> -- src/ scripts/` 涓虹┖鏉ヨ瘉鏄?Host 浠ｇ爜鏈彉鍖栥€?- 浜岃繘鍒舵湰韬笉褰掓。锛堜綋绉級锛屼絾璁板綍绮剧‘ SHA-256 + 婧?commit + 鏋勫缓鍛戒护锛涙牎楠岃剼鏈湪鍙敤鏃堕噸鏂板搱甯屾椿浣撲簩杩涘埗銆?- `go version -m` 瀵?Mock AMF 鎶?`vcs.modified=true`锛屽師鍥犳槸 `/mnt/c` drvfs 涓?WSL git 鐨?CRLF 宸紓锛沇indows checkout 鍦ㄥ浐瀹?commit 涓婃槸骞插噣鐨勶紝宸茶褰曡鏄庛€?- provenance 瀹屾暣**涓?*浠ｈ〃浜у搧 CEL銆丏ecode鈫扥wner 鎴栫湡瀹?Modify/Release Plugin ingress 閫氳繃锛涜繖浜涘垎鍒敱 #222 / #223 / #225 杩借釜锛屽苟鍦?`semantics-status.json` 涓嫭绔嬫姤鍛娿€?