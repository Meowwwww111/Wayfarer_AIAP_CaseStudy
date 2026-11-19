# Wayfarer — 10-slide draft

19 November 2026. Import the PowerPoint into Google Slides for the guide’s requested presentation format.

## 1. Wayfarer — Evidence before approval

- Help Finance review claims with the right evidence, calculation and control.
- One project • Agent experiments + Workflow application
- Draft recommendation: narrow to representative validation before a pilot.

**Speaker notes:** 45 seconds. Introduce the Finance officer as the primary user and the Finance Director as sponsor. Value is a proposed improvement to review, not a promise of autonomous payment. This draft was prepared on 19 November 2026. E01, E06, E09.

---

## 2. The problem discovery revealed

- Brief: ~300 claims/month; ~450 at peak; three Finance officers.
- Reported payment cycle: ~4 weeks. Ambition: correct payment within 1 week.
- 30-day submission and payment-run timing constrain the end-to-end goal.
- The officer needs a clear queue and document/page evidence—not just extraction.

**Speaker notes:** 60 seconds. Contrast the original zero-touch multi-agent request with discovery. About four weeks is reported, not independently timed. The meeting described Accounting payment runs as possibly twice monthly. The controllable outcome is less avoidable waiting/search after receipt. E01 at 02:23–09:50 and 13:39–14:06; E09.

---

## 3. Scope the review, preserve authority

- IN • Permitted intake, candidate facts, exact calculation, cited review and approved export.
- OUT • Autonomous approval/payment, production certification and guaranteed 99% reliability.
- LATER • Approved real-data pilot, organizational identity and Accounting qualification.
- ASSUMPTION • Fictional development performance supports investigation, not acceptance.

**Speaker notes:** 60 seconds. Explain the scope change: the system helps Finance decide; it does not replace the officer’s approval or Accounting’s release. Show design/diagrams/context.svg before the container diagram on slide 6. Scope draft sections 3–4; E01–E06.

---

## 4. Five requirements with explicit gates

- R1 • Exact amounts: proposed 100% on agreed qualification set; Finance policy owner.
- R2 • Evidence sample: 100% supported material facts; unsupported → refer; Finance officer.
- R3 • Role/consent/staleness tests: zero unauthorized exports; Finance + Engineering.
- R4 • Workbook/recovery tests: exact agreement, no replay duplication; Accounting + Engineering.
- R5 • Matched task timing: proposed ≥20% median review-time reduction; Sponsor + Finance.

**Speaker notes:** 75 seconds. These thresholds and owners are proposals awaiting agreement. R1 is not a statistical claim of 100% reliability. Explain denominator, negative cases and failure response using scope section 7. R5 requires a measured baseline before scoring. E02, E06.

---

## 5. Choose the simplest sufficient method

- Plain software → policy arithmetic, identity, consent, replay control and export validation.
- Fixed LLM workflow → candidate extraction from varied permitted evidence.
- Bounded agent → experimental tool selection, using the same readers and validators.
- Rejected default → autonomous payment; no measured benefit justifies that authority.
- No fine-tuning: the recorded 20/10 run used the existing extraction pipeline.

**Speaker notes:** 60 seconds. The ladder is per requirement, not one technology for the whole project. The baseline already handles the supplied layouts well. Model flexibility must earn its added latency and cost. Completion does not show superiority. E03, E04, E07.

---

## 6. Wayfarer • container boundaries

- Diagram inserted by the build script.

**Speaker notes:** 75 seconds. Read the numbered flow: Finance uses React; Python authorizes requests; intake/evidence worker reads approved sources and invokes configured Azure only for permitted passages. Candidates return to deterministic validation; SQLite persists revisions/audit. Human consent gates workbook export; Accounting import/release is external. Offline evaluation reads frozen predictions separately. Agent experiments are a separate CLI runtime sharing the conceptual reader/calculator boundary, not a second approval service. Provider processing region/retention need real-data approval. E06; design/diagrams/container.svg.

---

## 7. Useful evidence. Limited claims.

- 30-claim exposed development: baseline 30/30; Azure v1 26/30 → v2 28/30 → v3 30/30.
- Abstentions: 4 → 2 → 0. Keep them in the denominator.
- Later replay: 20/20 training + 10/10 retrospective test—not an unseen holdout.
- Agent track: 20 baseline cases; 40 model runs completed ≠ 40 correct reviews.
- Next proof: untouched cases, independent labels and separate citation/field quality.

**Speaker notes:** 60 seconds narration, then 180-second live demo: open a ready case, inspect original evidence and exact amount; open a replacement or exception; show revision/revalidation and explicit approval boundary; demonstrate export only in a disposable prepared demo state with permitted data. If a model-backed path fails, show the recorded failure/referral and fallback honestly. Saved results are backup, not a live run. Earlier variants abstained; investigate their reports rather than asserting a causal fix from counts alone. E03–E07.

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
- Later split run: 25,436 input + 5,758 output tokens; 94.946s inference loop.
- Verified prices unavailable. Model cost is unknown; payment time is not API time.

**Speaker notes:** 60 seconds. Volume comes from the fictional brief; saved minutes and wage are illustrative. The dominant assumption is actual review effort saved. At peak volume 450 and 5 minutes saved, gross is SGD1,125/month. Formula per claim: (25436*input price + 5758*output price)/1e6/30, with prices per million tokens. Baseline zero model calls does not mean zero total cost. E03, E07, E09.

---

## 10. Proceed narrowly, with evidence gates

- NOW • Review scope, rehearse failure handling, resolve owner and data decisions.
- PROJECT • Qualify unseen cases, policy, identity and Accounting; acceptance + handover gate.
- PILOT • Small authorized Finance group; measured benefit + controls + fallback gate.
- FULL USE • Monitoring, support, recovery and budget; sponsor go-live gate.
- Reusable skill • Evidence → discovery → scope → evaluation → decision; cross-case review recorded.

**Speaker notes:** 45 seconds roadmap plus 60 seconds skill walkthrough. Show SKILL.md and the Brightwater self-review. Explain the improvement: preserve exact requested output sections and treat urgent harm signals separately from broad summary accuracy. This is a documented self-review, not an independent certification. Presentation totals 15 minutes including demo and skill; then 5 minutes questions. Any team member should explain a rejected alternative, test denominator and approval boundary. E08.
