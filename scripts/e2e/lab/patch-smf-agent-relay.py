#!/usr/bin/env python3
"""Enable the Owner MAS orchestration API and agent_step plan provider.

Lab *deployment configuration* only (the rendered smf.yaml). This is the same
shape the predecessor M2 lab used; the only difference here is ``namf_peer``:
``amf`` keeps the Owner sending Namf N1N2 to the REAL lab AMF instead of a
test relay. Line-based because the rendered YAML is the runtime input.
"""
import os
import sys

path = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 else "amf"
token = os.environ.get("OPENAMSM_ORCH_TOKEN", "change-me")
relay = os.environ.get("OPENAMSM_AGENT_RELAY", "http://127.0.0.1:18091")
public = os.environ.get("OPENAMSM_SBI_PUBLIC", "http://10.30.20.4:7777")

with open(path, "r", encoding="utf-8") as fh:
    lines = fh.read().splitlines()

try:
    start = next(i for i, l in enumerate(lines) if l.rstrip() == "  mas:")
except StopIteration:
    sys.exit("smf.mas block not found")

end = len(lines)
for j in range(start + 1, len(lines)):
    if lines[j].strip() and not lines[j].startswith("   "):
        end = j
        break

groups = []
for line in lines[start + 1:end]:
    if line.startswith("    ") and not line.startswith("     "):
        groups.append((line.strip().split(":", 1)[0], [line]))
    elif groups:
        groups[-1][1].append(line)
    else:
        groups.append(("", [line]))

out = []
for key, body in groups:
    if key in ("mas_orchestration", "orchestration"):
        continue
    if key == "plan_provider":
        out.append("    plan_provider: agent_step")
        out.extend([
            "    mas_orchestration:",
            "      enabled: true",
            "      allow_tokens:",
            f"      - {token}",
            f"      agent_relay_url: {relay}",
            f"      namf_peer: {mode}",
            f"      sbi_public_base: {public}",
        ])
        continue
    out.extend(body)

new_lines = lines[:start + 1] + out + lines[end:]
with open(path, "w", encoding="utf-8") as fh:
    fh.write("\n".join(new_lines) + "\n")

text = "\n".join(new_lines)
assert text.count("    plan_provider: agent_step") == 1
assert text.count("    mas_orchestration:") == 1
assert f"      namf_peer: {mode}" in text
print(f"patched {path}: plan_provider=agent_step namf_peer={mode} relay={relay}")
