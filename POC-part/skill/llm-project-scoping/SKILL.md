---
name: llm-project-scoping
description: Scope an LLM client project from a brief, prepare discovery, or review a scope against evidence. Produce ranked questions, a stakeholder map, an evidence log, testable requirements and a phase-gated recommendation. Use for scoping and feasibility, not as authorization to deploy or process new client data.
---

# LLM project scoping

Work from the business outcome to the smallest experiment that can change a decision. Carry existing user authorization forward; drafting a scope does not authorize new external calls or operational actions.

## 1. Establish evidence
Read the brief, relevant discovery notes and existing measurements. Use [the evidence-log template](assets/evidence-log.md). Label every material claim as reported fact, measured result, interpretation, assumption or open question. Give material unanswered decisions separate IDs and resolver roles rather than bundling unrelated unknowns. Reconcile dates and conflicting versions; preserve unresolved contradictions.

Done when each proposed outcome, constraint and baseline has a source or an explicit unknown. Reported stakeholder numbers are not measured baselines.

## 2. Prepare discovery
Map sponsor, daily user, affected person, data/policy owner, decision approver and operator. Rank questions by whether the answer changes feasibility or scope. Consult [question-bank.md](references/question-bank.md) for relevant branches; tailor it instead of sending the whole list. Ask for a difficult example, desired output, cost of a miss versus a false alarm, data access and error adjudicator. Fit single questions to the available meeting time, reserve read-back time, and move lower-priority follow-ups to an evidence request. Identify the first feasibility-changing question and explain its priority. Record proposed role owners separately from confirmed people.

Done when the biggest uncertainty has a specific question, proposed respondent and decision it affects. Ask only for information absent from available evidence.

## 3. State the controllable outcome
Map the current workflow with start/end events and the system's authority. Separate the sponsor's full business outcome from what this system can change. For Wayfarer, trip-end-to-payment includes submission and Accounting delays; model latency measures neither. Surface contradictory timing or authority assumptions before promising an SLA.

Check data feasibility before committing to a design. For each required source record its owner, sample availability, coverage/layouts, quality, update frequency, access mechanism and permitted uses. Distinguish available from requested data, and access from permission. Trace restricted content through ingestion, originals, model inputs, logs, storage, UI and exports; removing a model field does not remove it from the application. Record a permitted fallback and the decision blocked by missing access.

Done when a reader can identify what the system proposes, what code validates, what a human approves, what an external system executes and what data is permitted.

## 4. Choose scope and alternatives
Draft in/out/later boundaries and a whole-project scope statement using [scoping-document.md](assets/scoping-document.md). Choose the simplest sufficient approach per requirement: process change, plain software, one model call, retrieval, fixed workflow, bounded agent. Put the rejected alternative beside the choice. Keep exact policy arithmetic and permissions in code. Only add autonomy for a measured need.

Preserve any required output template, section order and format as an explicit acceptance contract. Where delayed handling could cause material harm, separate urgent escalation from the normal report or decision cycle; ask for the responsible owner and agreed timing rather than inventing either.

Write functional requirements as observable user/system behavior, including exceptions. Write non-functional requirements separately for relevant quality, privacy/access, response time/freshness, reliability, usability and operating-cost constraints. For each give an ID, priority, source, test, denominator, proposed/confirmed threshold, owner and failure response. Unknown targets remain discovery questions, not invented service commitments. Translate the client's business terms, time boundaries and aggregation rules into examples before selecting a model.

Done when each feature serves an outcome or is explicitly optional, and the riskiest feasibility assumption is named. Record draft choices as proposals until the authorized stakeholder confirms them.

## 5. Define evidence before building
For each requirement specify test, denominator, threshold, owner and failure response. Distinguish functional behavior from non-functional constraints. Mark proposed pass marks. Obtain permitted inputs and independent labels; record sample coverage, evidence sufficiency and limits rather than equating a small perfect score with future reliability. Group related entities/revisions before development/holdout splitting; explain the domain-specific leakage boundary, including overlapping source data when relevant. A set used in tuning remains exposed even after it is renamed test. Freeze versions before a final held-out run. Count parse errors, missing outputs, referrals and failures explicitly.

Measure fields/citations separately from end-result correctness; completion is not correctness. Review [red-flags.md](references/red-flags.md) for data, authority, evaluation and operating risks.

Preserve the original frozen run, including failures. A repair followed by rerunning exposed cases is a recovery experiment, not a replacement holdout. Compare the same cases and scoring rules, while disclosing differences in timing boundaries, model/configuration, preparation, retries and caching. Repeated attempts on ten distinct cases do not create forty independent cases.

Done when baseline and candidate can be compared fairly and no current measurement is represented as future acceptance.

## 6. Price and plan the decision
Report usage, latency, human-review burden and known cost components, including deployment, hosting, maintenance, retries and failure handling. Attribute provider/model/version, price source/date and data terms only when verified; an infrastructure restriction is not evidence of comparative quality. Unknown prices stay unknown. Report capacity released in hours when salary information is unavailable; do not equate it with cash savings. Label illustrative value inputs and show how changing the dominant assumption changes the decision. If inputs are unknown, use symbolic scenarios or a break-even condition rather than invented numbers. Separate PoC, project, pilot and full-use gates; assign proposed owners to unresolved decisions and failure/rollback paths. Narrow scope when time or access shrinks while preserving the riskiest test.

Done when the sponsor can choose proceed, narrow, investigate or stop with the supporting evidence and remaining gaps visible.

## 7. Deliver and check transfer
Produce the scope, attached evidence log, architecture boundaries and source links; use any requested format and presentation outline. Preserve historical scope versions instead of inventing pre-build approval. Check every numerical claim against its source and every external action against current authorization.

For a reusable skill review, apply this process to a different brief, save the resulting scope/questions, identify omissions, revise the skill and repeat the affected steps. Label self-review separately from an independent test and client acceptance.
