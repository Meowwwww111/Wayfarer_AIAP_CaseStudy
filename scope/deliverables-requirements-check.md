# Study-guide requirements check
Draft review • 19 November 2026

## Assessment boundary
The guide says: “The rubric, and how individual answers count, are not shared.” Source: `Workflow-part/study-guide/content/section0.html#s0-assessment`. This checklist maps published requirements; it is not an official rubric, mark allocation or predicted grade. The guide values decisions fitted to constraints, rejected alternatives, honest limits and real evidence.

## The four Wayfarer deliverables

1. One Word scoping document with marked assumptions and attached evidence log.
2. Three team-built systems: S1 Agent (friend), S2 Workflow application (requesting teammate), S3 deterministic baseline (other friend), each with runnable code/evidence, plus a shared comparison. The guide requires a PoC and evidence; three systems are the team’s implementation choice.
3. One 10-slide team deck in the prescribed order, to import into Google Slides.
4. One reusable scoping skill package, tested on a different case. Brightwater is validation for this skill, not a fourth system or another project PoC.

See [system inventory](system-comparison.md) for precise paths and the extra fixed comparator inside Agent-part. Names are pending; no per-person submission requirement is inferred.

## Deliverables
| Published requirement | Draft artifact / evidence | Status and remaining work |
| --- | --- | --- |
| Word scope answers every scoping group and states whole-project scope | `scope/wayfarer-project-case-draft.docx`, editable `scope/project-case.md` | Draft covers why, who/what, data/integration, evaluation/risk, methods/stack and scope statement. Team/sponsor confirmation pending. |
| Assumptions marked; evidence log attached; discovery reflected | Scope sections 1, 4, 13 and attached evidence log | Draft complete; stakeholder approval not inferred. |
| Preserve scope as it stood before build and explain changes | Scope section 14 and evidence decisions | Retrospective draft only. Original pre-build version must be identified from history, not invented. |
| PoC tests riskiest assumption and runs end to end | Root README and `scope/system-comparison.md`: S1/S2/S3 implementations | All three indexed with contributor roles. Each contributor must verify setup/evidence and rehearse; matched three-way evaluation remains pending. No fresh run performed during drafting. |
| Baseline, development/held-out split, counts against pass marks | Scope sections 7–9, slide 7, saved reports | Counts sourced; draft pass marks labeled. Genuine unseen held-out evidence remains missing. The later 10-case test is retrospective. |
| README covers run steps, results, limits and cost/item | Root README and scope section 11 | Present. Actual provider prices and full operating cost remain unknown. |
| Exactly 10 slides in prescribed order, built in Google Slides | `deck/wayfarer-10-slides-draft.pptx`, `deck/wayfarer-10-slides.md` | 10-slide editable draft with notes. Import into Google Slides and check layout before presentation. No Google Slides file created. |
| 3–5 requirements, each test + threshold + owner | Five requirements on slide 4 and scope section 7 | Present as proposals; names and acceptance not confirmed. |
| Approach rung and rejected alternatives | Slide 5; scope section 8 | Present; autonomous payment rejected as default, agent benefit unproven. |
| Context then container diagram; boundary, people, stores, labeled flows | `design/diagrams/context.svg`, `container.svg` and PNG exports; slide 6 | Three-system overview plus S2-specific architecture sources/exports present; show S2 context before slide 6. S1/S3 are separate implementations. Confirm runtime boundaries and target region with team. |
| Risks with responses and owners | Slide 8; scope section 10 | Present with proposed role owners. |
| Value/cost estimate, assumptions and main sensitivity | Slide 9; scope section 11 | Uses reported volume; time/wage assumptions explicit; no fabricated dollar billing. |
| Recommendation and project/pilot/full-use gates | Slide 10; scope section 12 | Narrow validation recommended; schedule/budget uncommitted. |
| Skill package with ordered steps, references, examples and templates | `skill/llm-project-scoping/SKILL.md` and linked package | Placeholder replaced; structural validator passed. |
| Test skill on another use-case brief, improve and retry | `skill/validation/brightwater-walkthrough.md` | Author-performed application/review and affected-step repeat recorded; independent review remains advisable. |
| Shared GitLab with mentors added | Repository exists | Earlier drafts shared on `main`/`Workflow`; current three-system revision needs commit/push. Mentor access not checked. |

## Presentation requirements
15 minutes hard stop, followed by 5 minutes questions. Within the 15 minutes, cover the ten slides, live end-to-end demo including failures, and skill walkthrough including what changed after the cross-case test. Any team member may be asked to explain any decision or code behavior.

The draft notes allocate 11 minutes to slide narration, 3 minutes to a demo after slide 7 and 1 minute to the skill on slide 10. This is a proposed rehearsal plan, not a measured runtime. Use a disposable prepared demo state; production-like financial actions are not needed for the presentation.

## Sources
- `Workflow-part/study-guide/content/section0.html#s0-deliverables` and `#s0-assessment`
- `Workflow-part/study-guide/content/day1-scoping.html#s1-scope`
- `Workflow-part/study-guide/content/day2-delivery.html#s2-delivery` and `#s2-build`
- `Workflow-part/study-guide/content/day2-diagrams.html#s2-diagrams`

No unpublished scoring criteria or weighting has been assumed.
