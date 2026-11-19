# Wayfarer — 10-slide draft

19 November 2026. Three submitted systems; import the PowerPoint into Google Slides.

## 1. Wayfarer — Evidence before approval

- Help Finance review claims with the right evidence, calculation and control.
- One project • Three systems: S1 Agent / S2 Workflow / S3 Python baseline
- Draft recommendation: narrow to representative validation before a pilot.

**Speaker notes:** 45 seconds. Introduce the Finance officer as the primary user and the Finance Director as sponsor. Value is a proposed improvement to review, not a promise of autonomous payment. This draft was prepared on 19 November 2026. E01, E06, E09. Ownership: S1 by the Agent contributor (friend), S2 by the requesting teammate, S3 by the baseline contributor (other friend); names to be filled in. Two source folders do not mean two systems. E11.

---

## 2. The problem discovery revealed

- Brief: ~300 claims/month; ~450 at peak; three Finance officers.
- Reported payment cycle: ~4 weeks. Ambition: correct payment within 1 week.
- 30-day submission and payment-run timing constrain the end-to-end goal.
- The officer needs a clear queue and document/page evidence—not just extraction.

**Speaker notes:** 60 seconds. Contrast the original zero-touch multi-agent request with discovery. About four weeks is reported, not independently timed. The meeting described Accounting payment runs as possibly twice monthly. The controllable outcome is less avoidable waiting/search after receipt. E01 at 02:23–09:50 and 13:39–14:06; E09.

---

## 3. Scope the review, preserve authority

- IN • Three claim-review systems; S2 adds personal approval, export and recovery.
- OUT • Autonomous approval/payment, production certification and guaranteed 99% reliability.
- LATER • Approved real-data pilot, organizational identity and Accounting qualification.
- ASSUMPTION • Fictional development performance supports investigation, not acceptance.

**Speaker notes:** 60 seconds. Explain the scope change: the system helps Finance decide; it does not replace the officer’s approval or Accounting’s release. Show design/diagrams/context.svg before the container diagram on slide 6. Scope draft sections 3–4; E01–E06. S1 and S3 produce proposed reviews; S2-only financial controls are not implied for them.

---

## 4. Five requirements with explicit gates

- R1 • Exact amounts: proposed 100% on agreed qualification set; Finance policy owner.
- R2 • Evidence sample: 100% supported material facts; unsupported → refer; Finance officer.
- R3 • Role/consent/staleness tests: zero unauthorized exports; Finance + Engineering.
- R4 • Workbook/recovery tests: exact agreement, no replay duplication; Accounting + Engineering.
- R5 • Matched task timing: proposed ≥20% median review-time reduction; Sponsor + Finance.

**Speaker notes:** 75 seconds. These thresholds and owners are proposals awaiting agreement. R1 is not a statistical claim of 100% reliability. Explain denominator, negative cases and failure response using scope section 7. R5 requires a measured baseline before scoring. E02, E06. R1/R2 apply to the shared three-system task; R3/R4 are S2-specific. Compare R5 using matched review tasks.

---

## 5. Three systems, distinct responsibilities

- S1 AGENT • Friend: model selects permitted tools; Python validates and calculates.
- S2 WORKFLOW • You: programmed processing + Finance review, consent and export.
- S3 BASELINE • Other friend: deterministic readers/rules; zero model calls.
- Extra comparator in Agent-part: fixed LLM workflow. This is not S2.
- Rejected default: autonomous payment. Added autonomy must earn its cost.

**Speaker notes:** 60 seconds. Replace contributor roles with agreed names before presenting. S1 and S3 live under Agent-part; S2 lives under Workflow-part. S3 is plain software, with programmed steps but no model workflow. The Agent-part fixed comparator is an experimental control, not a fourth submitted system or the requesting teammate’s application. Keep money calculation deterministic. E03, E04, E06, E10, E11.

---

## 6. S2 Workflow • container boundaries

- Diagram inserted by the build script.

**Speaker notes:** 75 seconds. Show the S2 context first. This diagram describes S2 only: Finance browser, Python application, validation/consent, state, processing and provider boundary; Accounting release stays external. S1 is a separate tool-selecting experiment, S3 a separate deterministic runner; neither is shown as an integrated S2 service. Their inputs, authority and results are described in scope/system-comparison.md. Use the optional systems overview to orient reviewers. Real-data provider terms remain unqualified. E06, E11.

---

## 7. Useful evidence. Limited claims.

- S1 AGENT • Review report: 20/20 development amounts; 182 request attempts.
- S2 WORKFLOW • Azure v1 26/30 → v2 28/30 → v3 30/30; own baseline 30/30.
- S3 PYTHON • README: 20/20 development amounts; zero model calls.
- S2 later replay: 20/20 + 10/10 retrospective—not an unseen holdout.
- Not a matched three-way benchmark. Agree common cases, scoring and limits.

**Speaker notes:** 60 seconds narration, then 180 seconds demo. Each contributor prepares reproducible evidence and a short run path. Suggested rehearsal: 30s baseline output/evidence, 45s agent tool trace and a limitation, 105s S2 normal/exception review and explicit consent/export boundary. Only call a rerun live if actually executed; saved results/trace are labeled recorded evidence. Use disposable local state, preserve failures and respect provider permissions. Agent-part’s extra fixed comparator achieved 20/20 in its review report with 20 attempts; it is not S2. Amount correctness does not prove every field/citation or human-review usefulness. No controlled three-way winner can be claimed. E03–E07, E10, E11.

---

## 8. Risks need owners and stop paths

- Wrong amount / stale rules → versioned calculation + adjudication • Finance policy owner.
- Injection / unsupported facts → bounded tools + schema/citation checks • AI Engineer.
- Personal data / provider terms → minimize and authorize before real use • IT/privacy.
- Unauthorized action / uncertain retry → consent + reconciliation • Finance / Accounting.
- False confidence / spend → unseen qualification + usage limits • Custodian / sponsor.

**Speaker notes:** 60 seconds. Explain one failure path: unsupported material evidence leads to referral, never guessed money. Unknown external import is reconciled before resend. Add an incident/disable owner before a pilot. These are draft assignments. E02, E06; scope section 10.

---

## 9. Value is a hypothesis to measure

- Illustration: 300 claims × 5 min ÷ 60 × SGD30/hour = SGD750/month gross.
- At 2–10 minutes saved: SGD300–1,500/month. Minutes and hourly rate are assumptions.
- Subtract review, model, hosting, support and expected error costs.
- S2 split run: 25,436 input + 5,758 output tokens; 94.946s inference loop.
- Verified prices unavailable. Model cost is unknown; payment time is not API time.

**Speaker notes:** 60 seconds. Volume comes from the fictional brief; saved minutes and wage are illustrative. The dominant assumption is actual review effort saved. At peak volume 450 and 5 minutes saved, gross is SGD1,125/month. Formula per claim: (25436*input price + 5758*output price)/1e6/30, with prices per million tokens. Baseline zero model calls does not mean zero total cost. E03, E07, E09. These usage figures are S2 only. S1 has separate reported usage; S3 has zero model calls. Compare total cost and review effort on matched cases before ranking.

---

## 10. Proceed narrowly, with evidence gates

- NOW • Verify all three systems; align comparison cases, criteria and contributor names.
- PROJECT • Qualify unseen cases, policy, identity and Accounting; acceptance + handover gate.
- PILOT • Small authorized Finance group; measured benefit + controls + fallback gate.
- FULL USE • Monitoring, support, recovery and budget; sponsor go-live gate.
- Reusable skill • Evidence → discovery → scope → evaluation → decision; cross-case review recorded.

**Speaker notes:** 45 seconds roadmap plus 60 seconds skill walkthrough. Show SKILL.md and the Brightwater self-review. Explain the improvement: preserve exact requested output sections and treat urgent harm signals separately from broad summary accuracy. This is a documented self-review, not an independent certification. Presentation totals 15 minutes including demo and skill; then 5 minutes questions. Any team member should explain a rejected alternative, test denominator and approval boundary. E08.
