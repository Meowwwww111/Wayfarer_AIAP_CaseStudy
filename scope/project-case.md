# Wayfarer — project case and scoping document
Draft v0.2 • 19 November 2026 • For team and sponsor review

This is a retrospective draft based on repository evidence, not a signed agreement or a reconstructed pre-build approval. Proposed thresholds and role owners below need confirmation. Evidence IDs refer to the attached evidence log.

## 1. Problem and business outcome
The brief describes about 300 claims/month (450 in peak months), three Finance officers and approximately 3,000 tours/year. These are reported planning figures, not independently measured workload. [E09]

Finance checks tour-leader claims against supporting documents, policy and reference records, then sends approved amounts to Accounting. Discovery reported approximately four weeks from trip end to payment release; the desired outcome is correct payment within one week. Officers spend substantial effort locating the right evidence. The project should reduce avoidable waiting and document-search effort after receipt, while keeping Finance accountable for approval. [E01]

The one-week ambition conflicts with a submission window of up to 30 days and payments described as possibly twice monthly. Software cannot guarantee that outcome without an agreed timing boundary and process decisions. No measured operational baseline or financial ROI has been established. The vendor-associated 99% figure is not evidence of achieved general reliability. [E01, E02]

## 2. Users, accountability and current workflow
- Finance officer: inspect sources, resolve discrepancies, approve personally, return/reject claims and export approved selections.
- Finance policy owner: approve rules, expected outcomes and acceptance criteria; proposed adjudicator.
- Tour leader: submits claims and evidence; affected by delay and incorrect payment.
- Operations and HR: clarify amendments, assignments and applicable status/rates.
- Accounting: confirms its import template and records import/release evidence; payment remains outside the AI.
- AI Engineer: maintains extraction and evaluation, investigates issues and proposes revisions; does not inherit Finance approval authority.
- Sponsor and IT/privacy owner: decide scope, data access, hosting, budget and pilot readiness. Named owners remain unconfirmed.

Current flow: trip ends → email submission → Finance logging/claim ID → manual document checks → Finance decision → Accounting entry → payment run. The shared drive and tracker support this process. [E01]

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

## 3. Scope statement
Deliver a local, evidence-backed claim-review PoC for Finance, combining permitted document intake, candidate extraction, deterministic entitlement calculation, source-linked review, explicit approval and validated spreadsheet export. The team submission contains S1 Agent (friend), S2 Workflow application (requesting teammate) and S3 deterministic Python baseline (other friend). Compare their common claim-entitlement/evidence task under an agreed evaluation protocol. Agent-part additionally includes a fixed LLM comparator; its paired comparison with S1 does not replace evaluation of S2. Use the results to decide the simplest defensible next implementation. Production use depends on representative unseen evaluation, approved client-data handling, Accounting qualification and operational ownership. [E03–E07]

In scope now: fictional supplied packs; development benchmarks; local accounts and role separation; original-document review; revisions and revalidation; approval snapshots; audit/recovery controls; bounded model experiments; documented results and limits.

Out of scope now: autonomous approval/payment; changing submission deadlines or payment-run schedules; production identity certification; direct Accounting payment execution; claims of general 99% reliability; unrestricted passenger/passport processing; model fine-tuning; production deployment.

Later, subject to gates: approved real-client inputs, organizational identity, verified Accounting format/import, prospective pilot, support/monitoring and measured business benefit.

## 4. What discovery changed
The brief asks for zero-touch agentic payment; discovery and the implemented control boundary instead support personal Finance review. The sponsor's desired outcome is correct, timely payment, not simply fewer PDF clicks. The officer's request for a morning queue and document/page evidence motivates the review UI. The timing contradiction narrows the controllable PoC outcome to processing and review after receipt. Human approval and separate Accounting release remain explicit boundaries. The baseline's strength means an agent is an experiment to justify, not the default architecture. These are the draft author's interpretations of evidence, not a newly confirmed sponsor agreement. [E01–E05]

## 5. Application, examples and UX
For S2, essential application features are: queue with status/search/filter; claimed versus calculated amounts; cited document/page/rule evidence; missing/conflicting evidence referrals; immutable revisions; explicit selected-batch approval; validated export; distinct import/release records and recovery views. Preference/theme controls are supporting features, not acceptance evidence. [E06]

Example from the Agent baseline documentation: C-0901 produces SGD350.00 ready for Finance review. C-0905 is replaced and has a SGD0.00 payable result; C-0907 is the replacement at SGD480.00. These are fictional development examples, not universal rules or per-claim production overrides. A missing or unsupported fact should produce a referral rather than invented entitlement. [E03]

The UI should let Finance find the original evidence before deciding, preserve visible status labels beyond color alone, and clearly distinguish unverified candidates from reviewed decisions. Keyboard focus, readable text, contrast and error recovery need review on the target office environment. Local interface behavior does not establish organizational accessibility acceptance.

## 6. Data, access and integrations
Agent workstream: 20 development claims, baseline outputs, fixed-workflow/agent comparison and review tooling. Workflow workstream: 30 fictional records across 29 tour families; later replayed as 20 training and 10 retrospective test claims. The experiments overlap in domain/data lineage and must not be summed into an independent sample. [E03–E05, E07]

Sources include claims, permitted document evidence, assignment/reference data, HR facts and versioned policy. Shared readers and deterministic validation protect the financial boundary. Runtime input excludes scoring answers. Data custody, permission, processing region, retention and handling of real personal information remain client decisions. Secrets stay outside Git and browser bundles. [E02, E06]

Existing implementation includes local SQLite state, React UI, Python processing, configurable Azure extraction, and Drive/email intake configuration. Intake access and provider credentials require environment-specific setup. Spreadsheet export uses a local validated contract; compatibility with the client's Accounting template is unverified. [E06]

## 7. Requirements and proposed acceptance criteria
These are draft gates, not agreed client pass marks. Proposed owners are roles.

| ID | Requirement and test | Draft threshold | Proposed owner |
| --- | --- | --- | --- |
| R1 | Recalculate entitlement against Finance-adjudicated expected amounts; count every expected case, including failures/referrals | 100% exact amounts on the agreed small qualification set, with zero silent overpayments; sample size and broader target to be agreed | Finance policy owner |
| R2 | Sample every material output fact for document/page/version support and exercise missing/conflicting evidence | 100% supported material facts in the qualification sample; all unsupported material facts referred | Finance officer |
| R3 | Attempt export without consent, with wrong role or stale revision; replay operations | Zero unauthorized/stale exports across the defined negative-test suite | Finance approver and engineering owner |
| R4 | Compare claim members, currency, values and totals with exported workbook; exercise restart and unknown-import recovery | Exact workbook agreement; no duplicate export/release caused by retries in the tested scenarios | Accounting and engineering owner |
| R5 | Time end-to-end review tasks on matched cases and reconcile receipt-to-release stages | Proposed ≥20% median active-review-time reduction with no increase in critical errors; collect baseline first | Sponsor and Finance officer |

A passed finite test suite is evidence about those scenarios, not a proof that all errors are impossible. Pilot error severity, dataset size and stop conditions need sponsor approval. [E02]

R1/R2 cover the shared entitlement/evidence task across S1/S2/S3. R3/R4 cover S2’s application authority and handoff controls; do not imply S1/S3 implement approval/export. R5 requires separately timed comparable review tasks.

## 8. Approach, alternatives and technology
Use plain software for policy arithmetic, version checks, identity, consent, replay control and workbook validation. Compare deterministic reading with a fixed model extraction workflow for varied documents. Restrict the agent to bounded permitted evidence/tool choices; its candidates pass through the same independent validators. Prefer the lower-complexity approach until a measured benefit justifies more autonomy. [E03–E06]

Rejected as the current default: an autonomous end-to-end payment agent (authority and error risk); model-generated arithmetic (exact rules already exist); a general chatbot/vector platform (not required to prove this workflow); fine-tuning (the recorded work tunes prompts/pipeline, not weights). The experiment does not establish that the agent outperforms the baseline.

Stack: Python readers/calculation/evaluation, React/TypeScript frontend, SQLite local application state, PDF viewing, XLSX export and configurable Azure API integration. These are existing choices, not a newly approved production stack. See the three-system overview and S2-specific context/container diagrams in design/diagrams. The S2 diagram does not imply that S1/S3 are integrated into its application.

## 9. Evaluation and measured evidence
Riskiest assumption: permitted evidence can support the right entitlement and a useful Finance review without hiding errors or transferring approval authority to the model.

Agent baseline records 20 results: 19 ready for review and one replaced, with zero model calls. Its README reports 20 development amounts matched. The corrected model comparison records 40 completed runs across 20 claims and two approaches; completion alone is not a correctness or human-review-quality score. The development review separately reports 20/20 payable amounts for S1 and 20/20 for its fixed comparator. S1 used 182 request attempts and had a 17.13s median versus 20 attempts and 2.56s for the fixed comparator. These are paired Agent-part measurements, not S2 measurements. Complete-review human judgment and verified dollar cost remain unavailable. [E03, E04, E10]

Workflow exposed-development comparison: deterministic baseline 30/30, Azure v1 26/30 with four abstentions, v2 28/30 with two abstentions, v3 30/30 with none. Keep failed/referral cases in the denominator. These version-level results show improved coverage, but do not alone establish the causal effect of each code change. [E05]

Later execution: 20/20 training and 10/10 retrospective test exact amounts. The original claims had already influenced development, so the 10 are not an unseen holdout. Matching final money does not validate every fact, citation, user action or policy edge case. [E07]

No matched three-system evaluation is established by the existing reports. S2’s 30-case deterministic variant is not automatically the separately implemented S3. See scope/system-comparison.md for the planned comparison.

Next evaluation: obtain authorized representative inputs and Finance labels; group revisions/tour families before splitting; keep held-out inputs and labels with a custodian; freeze code, prompt, model, policy, source and evaluator versions; run once; report counts, referrals, failures, error severity, field/citation quality, latency and costs. Keep this draft's proposed gates separate from approved acceptance.

## 10. Risks, safeguards and ownership
| Risk | Response and evidence needed | Proposed owner |
| --- | --- | --- |
| Wrong entitlement or stale policy | Versioned deterministic rules; independently adjudicated labels; refer missing/conflicting material evidence | Finance policy owner |
| Prompt injection or unsafe output | Treat document content as evidence; bounded tools; schema/citation validation; adversarial cases | AI Engineer |
| Personal-data disclosure | Approved upstream minimization and admission; restricted original access; confirmed provider region/retention | IT/privacy owner |
| Unauthorized approval or duplicate handoff | Server-side role/consent checks, immutable snapshots, operation keys, unknown-outcome reconciliation | Finance and engineering owner |
| False confidence from exposed tests | Separate development and prospective holdout; publish all denominators and provenance | Evaluation custodian |
| Unbounded spend or stalled calls | Call/step/time limits, usage records, verified prices and budget before a production trial | Engineering owner and sponsor |
| Business SLA unaffected | Measure receipt, review, approval, import and release separately; confirm process dependencies | Sponsor and Accounting |

## 11. Value, cost and sensitivity
Potential value is less officer search/rekey time and fewer avoidable corrections, not proven replacement of staff. Monthly gross time value = claims/month × minutes saved/claim ÷ 60 × loaded hourly cost. Net value subtracts model, hosting, support, review and expected error costs.

Illustrative estimate using the brief’s reported volume: 300 claims/month × an assumed 5 minutes saved ÷ 60 × an assumed SGD30/hour = SGD750/month gross time value. At 2–10 minutes saved, the range is SGD300–1,500/month with other assumptions fixed. At the reported 450-claim peak and 5 minutes saved, it is SGD1,125/month. The most important unmeasured input is actual officer time saved; reported volume needs validation, and wage and error costs are unconfirmed.

Baseline model spend is zero, not total operating cost. The later 30-claim split run reports 25,436 input tokens, 5,758 output tokens and 94.946 seconds inference-loop time. With prices P_in and P_out per million tokens, model cost/claim = (25436 × P_in + 5758 × P_out) / 1,000,000 / 30. Prices and dollar spend are unavailable. The earlier v3 report has different output-token totals: do not combine the two runs. API timing is not Finance review time or payment SLA. [E03, E05, E07]

## 12. Roadmap and decision gates
Recommendation: proceed with a narrowed validation phase; do not claim production readiness.

- Scoping/PoC: team reviews this draft and the saved evidence; demonstrates correct and exception cases; confirms owner roles and open decisions.
- Project: sponsor approves scope and access; team qualifies representative unseen inputs, authoritative policy, identity and Accounting interface. Gate: agreed acceptance tests pass and a handover owner accepts the system. Dates and funding uncommitted.
- Pilot: sponsor deploys to a small authorized Finance group with manual fallback. Gate: measured benefit, acceptable error/referral burden, access controls and recovery work in practice.
- Full use: named support/incident owners, monitoring, budget, backup/restore, retention and rollback/disable process approved. Gate: sponsor go-live decision based on pilot evidence.

## 13. Open decisions and assumptions
OPEN-001: payment clock and baseline; OPEN-002/003: authoritative policy/HR/amendment rules; OPEN-004/005: real-data and provider terms; OPEN-006/010: representative data, labels and acceptance; OPEN-007/008: Accounting format and correction/recovery; OPEN-009: organizational roles; OPEN-011: hosting and operations. See E02 for the original register, including historical notes superseded by later local work.

A1: the fictional PoC demonstrates feasibility only. A2: current rules are pack-specific until policy qualification. A3: proposed owners will be nominated by the sponsor. A4: illustrative economics are not client estimates. Follow-up deadlines are not agreed; resolve affected items before their phase gate.

## 14. Handover and sign-off

The four team deliverables remain: (1) one Wayfarer Word scope and evidence log, (2) the three PoC systems with per-system evidence and a fair comparison, (3) one 10-slide team deck, and (4) one reusable scoping skill tested on another brief. Brightwater is only that skill-test case. Three systems are the team’s chosen design, not a guide requirement for three separate projects. [E08, E11]
Draft outputs: this Word/Markdown scope, evidence log, context/container diagrams, editable 10-slide deck with speaker notes, working repository entry points and reusable SKILL.md package. Existing run instructions are in the root README. No provider calls or evaluation reruns were performed while drafting.

Required review: sponsor confirms outcome and scope; Finance confirms criteria and policy; Accounting confirms interface; IT/privacy confirms data and operating boundary. Names, dates and acceptance are pending. Preserve the original pre-build scope from repository history if available; do not present this retrospective draft as that historical artifact.
