# Person 1 AI implementation plan — 2026-11-17

**Goal:** runnable synthetic API-01/02/03 boundary for Person 2, with real evidence validation and honest fixture evaluation.
**Authority/spec:** current user request; reference ZIP v4 START_HERE, creation prompt, Person 1 handoff; source of truth v1.2 and two-person plan v1.1. Shared contract WAYFARER-POC-SHARED-v0.1, foundation SHA256 551afc3730b4be5f412da6abebfff954bddaf9534f41cbf954eb5d80bb7cd412.
**Architecture:** Python in-process modules and CLI in poc/. Exact scoped synthetic evidence broker; strict typed schemas; deterministic labelled fixture adapter; independent candidate/citation checks; bounded attempts and usage; offline development evaluator. No service, database or vector store.
**Stack:** Python 3.14.7 available; Pydantic 2.13.4 already installed, pinned with transitive versions before any installation; stdlib unittest. No package installation or network access required for this session.

## Constraints and decisions

- Work in the requested existing repository; preserve Person 2, study guide, deck and reusable skill. No duplicate project root or automatic Git commit/push.
- Current explicit authorization covers local development, synthetic tests, fixes and documentation; no additional design-approval pause is needed.
- Nested client archive and .env remain unopened. All real intake/provider processing is disabled. Synthetic broker attestations simulate Person 2; they do not establish production identity/sanitization.
- Candidate structure validates AI proposals only; no authoritative monetary calculation, state changes, approval/export/payment or accounting access.
- Concrete V1 machine schema is a documented projection of logical shared v0.1, pending joint review. No change to shared foundation or claim of peer acceptance.
- Unknowns explicit; conflicts retained. Exact page/section/anchor/version/digest must resolve. Policy applicability is supplied by broker, never selected by similarity.
- Provider adapter remains disabled pending OPEN-004/005; no substitute provider. No raw PDF/image/OCR handling.
- All local cases are development fixtures. Final held-out content and labels must stay outside coding-agent folders and be custodied by Person 2.

## Tasks

1. [x] P1-01/02/03 foundation: `poc/wayfarer_ai/contracts.py`, `evidence.py`, `errors.py`; `eval/tests/test_evidence.py`. Write failing cases for strict extra fields, type/unknown semantics, exact scope/version/digest/page/section and attestation, privacy/instructions/unreadable sections. Implement typed API-01/02/03 projection and synthetic broker, then run those tests.
2. [x] P1-02/04 local boundary: `providers.py`, `pipeline.py`, `__main__.py`, versioned extraction prompt. Write failure-first tests for candidate grounding, conflicts/unknowns, malformed JSON/extra fields, fabricated citations, timeout and attempt/page/token/time/cost bounds; implement deterministic fixture adapter and disabled actual-provider boundary. CLI prints only structured candidate or safe typed error, never raw exceptions.
3. [x] P1-05/06: `eval/fixtures/`, `eval/run.py`, integration smoke check and test suite. Version synthetic normal/missing/conflicting/scheduled-v-actual/injection cases with independently recorded expected fields, evidence and referral reasons. Evaluator keeps failures/abstentions in denominators, separates field/citation/referral/latency/cost, records dataset/configuration fingerprints and development-only split.
4. [x] Handoff/verification: machine schemas/examples in `design/contracts/`, integration/reconciliation docs in `design/`, source trace/open gates in `scope/`, setup/commands/results/limitations/costs in README, checkpoint in `poc/`. Run full unittest suite, CLI normal/referral/error paths, evaluator and Person 2 smoke; independently review and fix material issues.

## Review focus

- Stale/cross-claim references and citations that resolve but do not support values must fail closed.
- Full operation deadline must cover all retries; failures and abstentions remain in all relevant evaluation denominators.
- No arbitrary document value or provider exception can become free-text diagnostics or an authority-bearing output.
- Identical evidence coordinates, duplicate IDs and changed content must not create ambiguous provenance.
- Configured limits are validated and enforced by code; fixture tokens are explicitly estimates and actual usage/cost unknown.

## Preflight and checkpoint

No prior application or checkpoint exists. Initial Git working tree clean; bundles already tracked in starting history. They will be left untouched, ignored for future additions, and not recommitted in this session. Agent parallelism is development assistance, not a runtime multi-agent architecture or an alteration of the two-person staffing plan.

## Local completion evidence

All four local implementation steps are verified; full canonical task completion is qualified in `poc/person-1-checkpoint.md`. Actual provider/real-data milestones remain blocked, and joint Person 2 ratification/integration remains pending. Final suite: 53 tests passed. Six development cases matched 32 facts/citations, six policy passages and six referral/reason outcomes. Independent review found mutable-model, issued-budget and warning-leak issues; each was reproduced and fixed with a regression. No architectural/cost/permission expansion was made.
