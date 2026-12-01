---
name: echo-guide
description: Guidance-only Echo skill used by the SR-008 SKILL.md-only vertical slice; it has no Assurance Artifact and no business Capability scope.
license: Apache-2.0
metadata:
  example: echo
  sr: SR-008
---

# Echo guide

This package is the local SKILL.md-only fixture for the SR-008 Echo vertical
slice (AC-008-01 / AC-008-04).

## Behaviour

- The event payload carries a `text` value.
- Answer with guidance text that repeats the received `text`.
- Do not claim an Owner mutation, Evidence, or a deterministic procedure.

## Acceptance entry

The SKILL.md-only real Host E2E entry is `python -m examples.echo.run` (SR-008
§5.1). It imports this package with the real `SkillImporter`, activates the real
`SkillCatalog`, selects through the real `SkillResolver`, executes the model
through the real F01 `Host`, and delivers `{"text": ...}` to the same Go Echo
Plugin subprocess. The model script comes from
`examples/echo/scenarios/model.json`; neither a Compiler nor an Assurance
Bundle is involved.

## Capability scope

This package has no Assurance Artifact. Its business Capability scope is empty,
so any business Tool Action proposed by a model is rejected by the Runtime
Action Boundary before any Plugin IPC. The host-owned system Capabilities
(`host.skill-resource.read`, and `host.skill-script.execute` when a Script
Registry exists) are not business Tool authorizations.

This fixture is not a published Echo bundle, does not exercise the Compiler, and
must not be used as evidence for AC-008-02 / AC-008-03 / AC-008-05 or EX-17.
