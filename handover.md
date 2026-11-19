# Wayfarer project handover

Prepared for the project group • 19 November 2026

This repository contains **three Wayfarer systems**—Agent, Workflow and deterministic Python baseline—stored under two source directories, `Agent-part/` and `Workflow-part/`, plus combined project deliverables. The scope, slides, diagrams and scoping skill are drafts for team review. They are not signed client acceptance.

## Start here

1. Read the [project overview](README.md) for the folder tree and overall boundaries.
2. Review the [project case](scope/project-case.md) and [10-slide narrative](deck/wayfarer-10-slides.md).
3. Check the [study-guide requirements checklist](scope/deliverables-requirements-check.md) for what is complete and what remains.
4. Use the relevant workstream guide below to prepare the demo.

The earlier handover was shared on `main` and `Workflow`. This revision clarifies the three submitted systems; its commit/push status must be checked before teammates pull it. Teammates should refer to **handover.md first** on the agreed shared branch. Check `git status` before updating a checkout that contains local work.

## The four team deliverables

1. **Wayfarer scoping document:** [Word draft](scope/wayfarer-project-case-draft.docx) with the evidence log attached.
2. **PoC and evidence:** S1 Agent, S2 Workflow and S3 Python baseline, with per-system setup/results and a shared comparison; see [system inventory](scope/system-comparison.md).
3. **One 10-slide team presentation:** [PowerPoint draft](deck/wayfarer-10-slides-draft.pptx), to import into Google Slides.
4. **Reusable scoping skill:** [SKILL.md](skill/llm-project-scoping/SKILL.md), templates and a cross-case test. Brightwater belongs only to this test, not the Wayfarer implementation.

## Three systems within deliverable 2

The team is submitting **one Wayfarer project with three systems**, stored in **two source directories**. The three-system comparison is the team's chosen approach to the PoC deliverable; it is not an additional study-guide deliverable.

| System | Contributor, as confirmed by the project owner | Canonical implementation | Role |
| --- | --- | --- | --- |
| S1 — Agent-based system | Agent contributor (friend) | `Agent-part/wayfarer-poc/Wayfarer_llm_comparison/`, `--approach agent` | Model selects permitted evidence tools; Python validates facts and calculates entitlement. |
| S2 — Workflow-based application | Workflow contributor (requesting teammate) | `Workflow-part/` | Programmed intake/extraction/validation flow, Finance review, consent, export and recovery. |
| S3 — Deterministic Python baseline | Baseline contributor (other friend) | `Agent-part/wayfarer-poc/Wayfarer_baseline/` | Document readers and explicit rules calculate without an LLM or agent. |

Contributor names are not recorded here; replace role labels with agreed names before submission. System ownership comes from the project owner's clarification, not inferred Git authorship.

**Naming distinction:** `Wayfarer_llm_comparison --approach workflow` is an additional fixed LLM comparator inside S1's experiment. It is **not S2**, and its 20-case timing/token results must not be attributed to the Workflow contributor's application. S3 is ordinary deterministic software; “no workflow” means no LLM-workflow system, not an absence of programmed steps.

Agent-part's review viewer is supporting tooling, not a fourth submitted system. S1/S3 prepare reviews; the S2 approval/export controls are not automatically available in S1/S3. The three systems are alternatives to compare, not three proven connected production services.

See the [system inventory and comparison](scope/system-comparison.md) for per-system evidence, run references and the remaining fair-comparison work.

## Where everything lives

| Root location | What it contains | Who should start here |
| --- | --- | --- |
| [scope/](scope/README.md) | Project case, discovery evidence, assumptions, requirements and open decisions | Scope / report owner |
| [design/](design/README.md) | Combined architecture diagrams and links to detailed technical designs | Architecture / technical presenter |
| [poc/](poc/README.md) | Links to all three systems through two source directories | Demo / implementation owner |
| [eval/](eval/README.md) | Links to development inputs, evaluators and recorded results | Evaluation / evidence owner |
| [deck/](deck/README.md) | Ten-slide presentation, source content and speaker notes | Presentation owner |
| [skill/](skill/README.md) | Reusable scoping skill and cross-case walkthrough | Skill presenter |
| [scripts/](scripts/) | Script that rebuilds the Word, PowerPoint and diagram artifacts | Deliverable editor |
| [Agent-part/wayfarer-poc/](Agent-part/wayfarer-poc/) | Original Agent code, data and experiment outputs | Agent developer |
| [Workflow-part/](Workflow-part/) | Original application, designs, evaluation, study guide and skill package | Workflow developer |

### Important: shortcuts versus original files

Entries such as `poc/agent`, `poc/workflow`, `scope/workflow` and `skill/llm-project-scoping` are **relative symbolic links**, not copied folders. Editing through the shortcut edits the original file. Keep `Agent-part/` and `Workflow-part/` in place because code, commands and links depend on them.

The combined drafts in `scope/`, `deck/` and `design/diagrams/` are new files. Run application commands from the original workstream directories. If your checkout does not support symlinks, open the canonical paths in the tables below. Older documentation sometimes says `RAG-part`; the current directory is `Workflow-part`.

## 1. Project case and evidence

| File | Purpose / editing guidance |
| --- | --- |
| [project-case.md](scope/project-case.md) | Main editable scope source: problem, users, scope, examples, data, five proposed acceptance criteria, approach, evaluation, risk, cost and roadmap |
| [wayfarer-project-case-draft.docx](scope/wayfarer-project-case-draft.docx) | Word draft for review/submission; includes the evidence log as an appendix |
| [evidence-log.md](scope/evidence-log.md) | Sources E01–E11, draft decisions and unresolved follow-ups; supports claims in the scope and presentation |
| [deliverables-requirements-check.md](scope/deliverables-requirements-check.md) | Published study-guide requirements mapped to artifacts and gaps; not a grading rubric |
| [Discovery transcript](Workflow-part/design/evidence/claim-processing-meeting.pdf) | Original meeting evidence; use the timestamps in the evidence log |
| [Open questions](Workflow-part/scope/person-1-open-questions.md) | Policy, privacy, provider, Accounting, evaluation and operations decisions; contains historical notes and later updates |
| [Harness traceability](Workflow-part/scope/harness-traceability.md) | Financial-control requirements and implementation/test references |

**Team action:** check the scope against discovery, confirm proposed owners and pass marks, and resolve assumptions. This is a retrospective draft; do not present it as the scope approved before the build. Locate the historical pre-build version separately if available.

## 2. Ten-slide presentation

| File | Purpose |
| --- | --- |
| [wayfarer-10-slides-draft.pptx](deck/wayfarer-10-slides-draft.pptx) | Editable PowerPoint with exactly ten slides and speaker notes |
| [wayfarer-10-slides.md](deck/wayfarer-10-slides.md) | Readable slide text and narration for team review |
| [slides.json](deck/slides.json) | Source used to generate the PowerPoint: title, kicker, bullets and notes |

The order follows the guide: value → problem → scope → requirements → approach → architecture → evidence → risks → value/cost → roadmap/recommendation.

**Team action:** import the PowerPoint into **Google Slides**, as requested by the study guide. Check fonts, wrapping and diagram readability after import. Assign speakers and rehearse the proposed timing: 11 minutes of slide narration, 3 minutes of live demo and 1 minute of skill walkthrough. The presentation has a 15-minute hard stop, followed by 5 minutes of questions. Every teammate should be able to explain every slide.

The `deck/workflow/` shortcut points to the original workstream deck directory; the combined draft is directly in `deck/`.

## 3. Architecture diagrams

| Diagram | Editable source | Export for slides |
| --- | --- | --- |
| S2 Workflow context: users and external systems | [context.svg](design/diagrams/context.svg) | [context.png](design/diagrams/context.png) |
| S2 Workflow container view: application, processing, state, provider and Accounting boundary | [container.svg](design/diagrams/container.svg) | [container.png](design/diagrams/container.png) |

Use the [three-system overview](design/diagrams/systems-overview.png) to introduce S1/S2/S3. Show the S2 context diagram before the S2 container diagram on slide 6. S1 and S3 are separate systems, not integrated nodes inside S2. The generation script defines both diagrams, so change the script for durable layout/content edits; regeneration overwrites SVG/PNG files. Review the depicted boundaries against the demo you will actually run.

Detailed implementation context is in [integrated-poc.md](Workflow-part/design/integrated-poc.md), [live-claim-intake.md](Workflow-part/design/live-claim-intake.md) and the remaining [Workflow designs](Workflow-part/design/).

## 4. Agent-part: S1 agent, S3 baseline and experiment tooling

Canonical directory: `Agent-part/wayfarer-poc/`. Root shortcut: `poc/agent/`.

| Directory | What it does |
| --- | --- |
| [Wayfarer_baseline](Agent-part/wayfarer-poc/Wayfarer_baseline/README.md) | Plain-Python document readers and deterministic baseline; no model calls |
| [Wayfarer_shared_components](Agent-part/wayfarer-poc/Wayfarer_shared_components/README.md) | Shared financial rules, calculation and evidence components |
| [Wayfarer_manifest_reader](Agent-part/wayfarer-poc/Wayfarer_manifest_reader/README.md) | Protected reading of permitted manifest fields |
| [Wayfarer_llm_comparison](Agent-part/wayfarer-poc/Wayfarer_llm_comparison/README.md) | S1 agent plus its fixed LLM comparator; comparator is separate from S2 |
| [Wayfarer_review_app](Agent-part/wayfarer-poc/Wayfarer_review_app/README.md) | Agent-side review interface; separate from the integrated Workflow UI |
| [Wayfarer_review_fix](Agent-part/wayfarer-poc/Wayfarer_review_fix/README.md) | Review corrections and development findings |
| [development](Agent-part/wayfarer-poc/development/) | Existing development data pack |
| [outputs](Agent-part/wayfarer-poc/outputs/) | Saved baseline/comparison runs; preserve run IDs and provenance |

For the simplest baseline, install dependencies following its README, then run this block from the repository root:

```bash
cd Agent-part/wayfarer-poc
python Wayfarer_baseline/run_baseline.py
```

Model comparisons need the configured provider and may incur charges; the comparison README explains setup and usage. Existing results can be reviewed without rerunning the model.

## 5. Workflow-part: S2 Workflow application

Canonical working directory: `Workflow-part/`. The `poc/workflow/` shortcut points specifically to `Workflow-part/poc/`, not the entire workstream.

| Directory / guide | What it does |
| --- | --- |
| [Workflow README](Workflow-part/README.md) | Setup overview, earlier workflow commands and historical evidence |
| [poc/wayfarer_poc](Workflow-part/poc/wayfarer_poc/) | Connected local application and account/workspace state |
| [poc/wayfarer_workflow](Workflow-part/poc/wayfarer_workflow/) | Financial workflow, deterministic validation, Finance harness and export controls |
| [poc/wayfarer_intake](Workflow-part/poc/wayfarer_intake/) | Claim intake integration |
| [poc/wayfarer_ai](Workflow-part/poc/wayfarer_ai/) | AI processing components |
| [poc/wayfarer_ui](Workflow-part/poc/wayfarer_ui/) | React/TypeScript interface; `poc/` is the integrated UI, alongside earlier UI/prototype code |
| [poc/prompts](Workflow-part/poc/prompts/) | Versioned prompt material |
| [eval](Workflow-part/eval/) | Evaluators, fixtures, partitions, tests and saved results |
| [study-guide](Workflow-part/study-guide/) | Course requirements and examples |

After completing dependency, account and data setup in the [connected-PoC guide](Workflow-part/design/integrated-poc.md), start the existing local workspace from the repository root:

```bash
cd Workflow-part
npm --prefix poc/wayfarer_ui run poc:build
python -m poc.wayfarer_poc --port 8880
```

For configured Drive/email intake, follow [live intake](Workflow-part/design/live-claim-intake.md) and add `--live-intake` to the Python command. A fresh checkout does not automatically include local databases, credentials, source packs or initialized accounts. The 400-record load fixture is separate from the original 30-claim benchmark.

**Demo action:** prepare a disposable local state with permitted fictional data. Show one normal claim, source evidence, an exception/replacement, revision/revalidation and the human approval boundary. Export does not execute payment. Rehearse the failure path and keep saved evidence available as a clearly labeled fallback.

## 6. Evaluation files and what we can claim

| Evidence | Location | Interpretation |
| --- | --- | --- |
| Agent baseline | [baseline_results.json](Agent-part/wayfarer-poc/outputs/baseline_results.json) | 20 results; 19 ready for review and one replaced; zero model calls. Baseline README reports 20 matched development amounts. |
| Agent comparison | [comparison_latest_review_fixed.json](Agent-part/wayfarer-poc/outputs/comparison_latest_review_fixed.json) | 40 completed runs over 20 claims/two approaches; completion is not a correctness score. |
| Workflow version comparison | [comparison.json](Workflow-part/eval/results/workflow/comparison.json) | Exposed fictional data: baseline 30/30; Azure v1 26/30, v2 28/30, v3 30/30. |
| Later 20/10 evaluation | [claim-split-evaluation.md](Workflow-part/design/claim-split-evaluation.md) | 20/20 training and 10/10 retrospective test; not a genuinely unseen holdout. |
| Application control evidence | [harness-integration.json](Workflow-part/eval/results/harness-integration.json) | Saved integration evidence, not production Accounting/payment qualification. |

Keep the experiments and their denominators distinct. Exact final amounts do not prove every extracted field or citation is correct. The token totals and timings belong to particular runs; do not mix them. Dollar pricing is unverified, and illustrative time savings are not measured business benefit. Historical test counts describe their snapshots, not a suite rerun during deliverable drafting.

## 7. Scoping skill package

The entry point is [SKILL.md](skill/llm-project-scoping/SKILL.md), not a separate `skills.md`. Its canonical location is `Workflow-part/skill/llm-project-scoping/`.

| File | Purpose |
| --- | --- |
| [SKILL.md](skill/llm-project-scoping/SKILL.md) | Ordered process: evidence, discovery, outcome, scope, evaluation, economics and decision |
| [question-bank.md](skill/llm-project-scoping/references/question-bank.md) | Tailored discovery prompts and strong/weak answer examples |
| [red-flags.md](skill/llm-project-scoping/references/red-flags.md) | Warning signs, follow-up safeguards and proposed resolver roles |
| [scoping-document.md](skill/llm-project-scoping/assets/scoping-document.md) | Blank reusable scope template |
| [evidence-log.md](skill/llm-project-scoping/assets/evidence-log.md) | Blank reusable evidence/decision log template |
| [Brightwater walkthrough](skill/validation/brightwater-walkthrough.md) | Cross-case application, self-review, gaps, changes and repeat of affected steps |
| [Brightwater Word report](skill/validation/brightwater-skill-test-draft.docx) | Shareable record of the skill exercise only; Wayfarer remains the project case |

For the presentation, explain the changes prompted by Brightwater: preserve the exact required report sections, and handle urgent issues separately from aggregate report quality. The exercise is explicitly an author-performed self-review, not independent certification. The team should review and, ideally, independently exercise the skill before submission.

## 8. Editing and rebuilding deliverables

Edit the Markdown scope/evidence files and `deck/slides.json` first. Edit [build_deliverable_drafts.py](scripts/build_deliverable_drafts.py) for diagram geometry or Office formatting. From the repository root, using a suitable Python environment:

```bash
python -m pip install python-docx python-pptx cairosvg
python scripts/build_deliverable_drafts.py
```

CairoSVG also needs working Cairo system libraries on your machine. The builder writes the Wayfarer Word draft, Brightwater skill-test Word report, PowerPoint, Markdown narration and SVG/PNG diagrams. It also regenerates `deck/wayfarer-10-slides.md` from `slides.json` to keep the narrative and PowerPoint synchronized. It does not run the PoC or call a model.

Direct edits to the generated Word/PowerPoint/diagrams will be overwritten on rebuild. If editing in Word or Google Slides, agree which copy becomes the team’s source of truth and reconcile those changes before regenerating.

Checks already performed during drafting: ten-slide count, speaker-note presence, slide shape bounds, Office archive integrity, Word evidence appendix, Markdown links, skill structural validation and Git whitespace checks. Diagram export was visually inspected. Full Office rendering, Google Slides import and timed presentation rehearsal remain team checks.

## 9. Remaining group tasks

These are suggested responsibilities, not assigned people.

| Suggested owner | Next task |
| --- | --- |
| Scope owner | Review the Word draft; confirm assumptions, acceptance criteria, owners and historical scope changes. |
| Each S1/S2/S3 contributor | Provide setup, reproducible run, frozen outputs, cost/time evidence and limitations for their system. |
| Evaluation owner | Prepare an agreed three-way comparison; do not substitute the Agent-part fixed comparator for S2. Check each claim against its report; explain exposure limits; identify genuinely unseen qualification evidence if available. |
| Demo owner | Prepare/setup the local workspace; rehearse normal and exception cases, consent and recovery. |
| Presentation owner | Import into Google Slides, check layout, assign speakers and rehearse to 15 minutes. |
| Skill owner | Review the Brightwater exercise and demonstrate the skill’s transferable changes. |
| Repository owner | Verify the shared `main` checkout, clean-clone links and mentor access; coordinate future commits. |
| Whole group | Be ready to defend the baseline choice, rejected alternatives, financial boundary, denominators and remaining gaps. |

The study guide explicitly does not share grading weights or individual scoring rules. Use the [requirements checklist](scope/deliverables-requirements-check.md), rather than an invented rubric, to prepare submission.
