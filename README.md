# Wayfarer — project scope and deliverables

A combined entry point for the **Agent** experiments and the **Workflow** application, organized using the [study guide’s suggested repository layout](Workflow-part/study-guide/content/section0.html#s0-deliverables).

New to the project? Start with the [group handover](handover.md) for file locations, editing guidance and remaining team tasks.

## Folder tree

```text
project-scoping-demo/
├── README.md
├── scope/                         Scope, requirements and discovery evidence
│   ├── workflow/                  Requirement traceability and open questions
│   ├── client-evidence/           Meeting evidence and client policy
│   ├── agent-development-policy   Agent development allowance policy
│   └── agent-finance-rules        Agent development Finance rules
├── design/                        Architecture and design decisions
│   ├── workflow/                  Application designs, contracts and evidence
│   ├── agent-comparison.md        Baseline vs fixed workflow vs agent design
│   └── agent-review-notes.md       Development review findings
├── poc/                           Implementation, configuration and prompts
│   ├── agent/                     Complete Agent PoC workstream
│   └── workflow/                  Workflow backend, intake, AI and React UI
├── eval/                          Evaluation code, development data and results
│   ├── agent-development/
│   ├── agent-results/
│   ├── agent-evaluator.py
│   └── workflow/
├── deck/                          10-slide draft, sources and speaker notes
│   └── workflow/                  Original workstream deck directory
├── skill/
│   └── llm-project-scoping/        Team scoping skill package
├── Agent-part/wayfarer-poc/        Canonical Agent files
└── Workflow-part/                 Canonical Workflow files and study guide
```

Each category has a README. Its labeled entries are **relative symbolic links** to the original files, not duplicate copies. Changes through either path affect the same source. Keep the two canonical directories: existing imports, commands, document links and data paths depend on them. The links work after cloning with symlink support; canonical paths remain available otherwise.

## Workstreams and running the PoCs

**Agent** compares a plain-Python baseline, a fixed LLM workflow and a tool-using agent. Start with the [baseline guide](Agent-part/wayfarer-poc/Wayfarer_baseline/README.md), [comparison setup](Agent-part/wayfarer-poc/Wayfarer_llm_comparison/README.md) and [review application](Agent-part/wayfarer-poc/Wayfarer_review_app/README.md). After installing the baseline requirements, run from the repository root:

```bash
cd Agent-part/wayfarer-poc
python Wayfarer_baseline/run_baseline.py
```

**Workflow** connects intake, extraction, financial validation, Finance review and export. Follow the [setup guide](Workflow-part/README.md) and [live-intake configuration](Workflow-part/design/live-claim-intake.md). With dependencies and configuration installed, run from the repository root:

```bash
cd Workflow-part
npm --prefix poc/wayfarer_ui run poc:build
python -m poc.wayfarer_poc --live-intake --port 8880
```

These are independent command blocks. Run from the canonical directories, especially for Python evaluation commands and relative data paths. Some older source documentation names `RAG-part`; its current location is `Workflow-part`.

## Results, limits and cost

The Agent baseline guide reports matching 20 development amounts; the Workflow guide reports 30/30 checked amounts for its deterministic and Azure v3 development runs. These are separately documented development datasets, not one combined benchmark or held-out acceptance evidence. See [Agent results](eval/agent-results) and [Workflow results](eval/workflow/results) for saved reports. This reorganization did not rerun evaluation or provider calls.

The Python baseline makes zero model calls (model cost $0); infrastructure and officer time are additional. Model-backed costs depend on usage and verified provider pricing; unknown costs must remain unknown. See the [comparison cost notes](design/agent-comparison.md) and individual Workflow evaluation reports. Human Finance approval is still required; review/export does not itself execute payment.

## Deliverable readiness

| Study-guide deliverable | Current location and gap |
| --- | --- |
| Scoping document and evidence log | Draft Word scope and attached evidence log in `scope/`; stakeholder review pending. |
| PoC and evaluation evidence | Both workstreams are indexed in `poc/` and `eval/`. |
| Architecture diagrams | Context/container SVG and PNG drafts in `design/diagrams/`; team review pending. |
| 10-slide deck | Editable 10-slide PowerPoint and notes in `deck/`; Google Slides import and rehearsal pending. |
| Scoping skill | Completed draft package in `skill/llm-project-scoping/`; Brightwater self-review in `skill/validation/`. |

Keep held-out cases outside development working folders until the authorized final evaluation, as directed by the study guide. No held-out dataset has been copied into this structure.

Draft artifacts and remaining submission gaps are mapped in [the study-guide requirements check](scope/deliverables-requirements-check.md). The guide explicitly does not disclose its grading rubric.
