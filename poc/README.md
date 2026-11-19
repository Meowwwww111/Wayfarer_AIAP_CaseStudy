# Proofs of concept

| Entry | Contents | Canonical working directory |
| --- | --- | --- |
| [agent](agent) | Baseline, shared components, protected manifest reader, LLM comparison, review application, review fixes, development inputs and outputs | `Agent-part/wayfarer-poc` |
| [workflow](workflow) | Integrated application, AI processing, intake, workflow harness, React UI, prompts and dependency locks | `Workflow-part` |

The `agent` shortcut contains **S1 Agent** and **S3 deterministic baseline**, plus S1's fixed LLM comparator. The `workflow` shortcut contains **S2**, the requesting teammate's application. The fixed comparator is not S2. See [three-system inventory](../scope/system-comparison.md) for ownership, run references and evidence.

These links expose the existing implementations without relocating code or copying environments, credentials or build artifacts. Use the root README and canonical workstream documentation for setup and commands. Agent development inputs and outputs are also indexed under `eval/` for reviewers.
