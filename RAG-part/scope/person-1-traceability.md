# Person 1 requirements and evidence traceability

Reference review: 17 November 2026. This file records scope and evidence, not client acceptance or runtime results. Test IDs below are the supplied canonical IDs; they are traceability labels, not assertions that all cross-system tests have run.

## Authorization and reference reconciliation

The initial implementation request authorizes local implementation, synthetic-data tests, fixes and documentation. It prohibits external/paid provider calls, deployment, publication, messages and live Accounting access. A later explicit user request authorizes committing and pushing the completed work on a new branch; the remaining boundaries still apply. It supersedes the reference package's historical documentation-only status and restriction on new subfolders. Existing `poc/`, `eval/`, `design/`, `scope/` and root README hold the deliverables; Person 2's `Harness-part/`, the deck, reusable scoping skill and study guide remain separate existing work.

The reference archive is `AI-Processing-part/wayfarer-person-1-ai-bundle-2026-11-17-v4.zip`. All member names below are relative to its `Wayfarer-Person-1-AI/` prefix. References were read selectively; the archive was not extracted wholesale. Its nested `Sources/data-pack-20261117T121914Z-1-001.zip` is restricted real client data and was not opened, extracted, inspected or processed.

| Reference | Supplied current version / role | Reconciliation |
| --- | --- | --- |
| `START_HERE.md`, `POC_CREATION_PROMPT.md` | v4 package instructions | Apply the recipient's current authorization and folder mapping. Historical issue-time status is not current execution status. |
| `docs/claim-processing-source-of-truth.md` | v1.2, review requested | Canonical requirements, source citations, policy unknowns, safety boundaries and OPEN register. SHA-256 `33135e31ad05ed87f66a972f34c17625a0573c6a8fa8a79ebf75585d96712822`. |
| `docs/poc-two-person-implementation-plan.md` | v1.1, review requested | Canonical role assignments, logical APIs and milestone conditions. SHA-256 `780d0c5c4c34b67b52b7071e60883b4220e39faad3ce5077f7ec8166aa8484fc`. |
| `handoffs/wayfarer-person-1-ai-handoff.md` | Pack v1.0 with v4 additions | Its optional-reference paragraph names historical canonical v1.1 / plan v1.0 and their historical fingerprints. Use the actual supplied canonical v1.2 / plan v1.1 above for current evidence and planning; do not silently treat the old references as current. |
| Shared foundation in the handoff | `WAYFARER-POC-SHARED-v0.1` | Matching foundation text is proposed logical contract material, not an implemented or jointly frozen machine API. Person 2 retains schema/integration custody; concrete schema representation and compatibility decisions require an explicit versioned reconciliation and Person 2 review. |
| `docs/poc-assignment-methods.md` | Person 1 method guide | Supplies extraction, retrieval, evaluation and reliability methods. Course data, learner answers, thresholds and saved outputs do not supply client policy or measured POC results. |

At initial inspection the actual repository had no application implementation, dependency manifest, executable shared schema or checkpoint in `poc/`, `eval/`, `design/` or `scope/`; those folders were empty. `README.md` was a GitLab template. The reference ZIP is a source of requirements, not another project root.

## Evidence precedence and citations

S4 means `Sources/Claim Processing Project Requirements Meeting.pdf` within the reference package. Page numbers are physical PDF pages starting at 1; times are printed transcript timestamps. The citations below are the supplied canonical source mappings; this implementation does not reinterpret speaker labels as verified identities. S3 rough notes are checked against clear S4 statements. S1 questionnaire examples and S2 fictional exhibits remain illustrative. Owner constraints govern current processing without rewriting the historical meeting.

| Required behavior or boundary | Source evidence and classification | Person 1 consequence | Trace |
| --- | --- | --- | --- |
| Use scheduled departure; scheduled 23:55 / actual 00:40 does not qualify for the discussed midnight extra. | Confirmed example: S4 p. 17, 25:50–27:22; RULE-001. | Preserve separate scheduled and actual facts, including evidenced date/timezone uncertainty. Do not infer the complete qualifying window, flight leg, rate or production eligibility from the example. Person 2 calculates. | REQ-006; TEST-004/005; P1-02/05 |
| Manifest, rooming list, boarding passes and permitted HR monthly-export fields support checking; Finance resolves disagreements and Operations changes are not categorically invalid. | Confirmed workflow: S4 pp. 14–16, 19:25–24:57; RULE-003. | Preserve exact source/version/page/section and distinct conflicting candidates. Missing or unreadable evidence is an explicit gap. No broad HR export or assumed amendment authority. | REQ-005/007; TEST-003/006/007; P1-01/02/03 |
| Every payment requires the Finance officer's personal approval; relevant claims can be presented in a batch. | S4 pp. 13–14, 18:00–18:26; p. 16, 23:08–24:34; RULE-002. Immutable snapshots are proposed enforcement controls. | Return unverified candidates only. Candidate schema has no approval, payment, payable-total or state-update capability. Person 2 owns all financial state and officer actions. | REQ-009/010/024; TEST-012/013/017; API-02/05 |
| Accounting receives approved-amount spreadsheets and releases payment through existing controls. | S4 pp. 10–12, 12:49–16:03. No Accounting API was described. | Supply facts and safe evidence for Person 2. Do not execute payments, connect to Accounting, export authoritative spreadsheets, or equate export with payment. | REQ-004/011/012; TEST-014/020; API-04/05 |
| Passport numbers must not be extracted, displayed or saved by the application/interfaces. | Current owner constraint; S4 pp. 18–19, 28:35–29:17 records historical extracted-field/show/save restrictions and limited named-endpoint permission. | No raw OCR-then-mask path, raw-document cache, passport fields, raw diagnostic text, prompt/response logging or raw archive processing. Historical verbal permission does not authorize current provider use or retention. | REQ-013–016; TEST-010/011/021; P1-01/04 |
| Policy artifacts, rates, full allowance rules, effective dates, rounding and expected outcomes remain unvalidated. | Material promise: S4 p. 15, 22:07–22:36; p. 18, 28:04–28:20; pp. 19–20, 30:16–30:44. RULE-005 and OPEN-002/003/006. | Retrieve permitted policy passages, preserving version and approval metadata; retrieval relevance is not authority/applicability selection. Missing material policy produces a gap/referral, never a guessed rate or zero entitlement. | REQ-008/018/025; TEST-008/009/022; P1-03/05 |
| Correct payment within one week of trip end is the goal; about four weeks is a reported baseline. Submission can be within 30 days, creating a timing tension. | S4 pp. 3–8, 02:23–10:02; submission S4 pp. 5–7, 05:43–08:55. | Do not turn AI latency into a payment-SLA or savings claim. Person 1 can measure its local processing interval only. | REQ-001–003; TEST-001/002 |
| Finance wants an attention list, claimed/documentary facts, exact document/page and applicable rule. | S4 pp. 10–11, 13:39–14:15; p. 16, 24:23–24:57. | Provide evidence-linked candidates, discrepancies, missing information and bounded safe explanations for Person 2's review UI. | REQ-022; TEST-003/012; API-02/04 |
| Accuracy, costs and effort must be reported without invented thresholds or salaries. | No agreed 99% threshold: S4 p. 4, 03:56. Reporting and salary limitations: S4 pp. 20–21, 31:08–32:12; p. 24, 36:20–37:31. | Separate fixture/model/real-data results, counts, latency and unknown prices. Do not invent salary ROI, model accuracy or client acceptance. | REQ-019–021; TEST-023–025; P1-05/06 |

## Person 1 task and contract map

| Task | Concrete boundary and tests | Completion qualification |
| --- | --- | --- |
| SH-01 | API-01 request, API-02 unverified candidate, API-03 broker reads, API-06 read-only observation; explicit versions/unknowns/decimals/citations and synthetic fixtures. | Local concrete contracts are reviewable; joint ratification and Person 2 custody must not be asserted without evidence. |
| P1-01 | Permitted evidence structure, identities, versions, digests, exact pages/sections and explicit unreadable/missing gaps; TEST-003/007/010/021. | Synthetic structure checks do not validate upstream real-data sanitization. |
| P1-02 | Strict candidate shape and semantics, allowlisted facts, exact evidence and uncertainty; TEST-003/011/017. | Fixture extraction is explicitly mocked and must not be reported as measured model extraction. |
| P1-03 | Claim-scoped allowed evidence/policy retrieval and citation resolution; TEST-008/011/017. | Person 2 selects authoritative applicable policy and validates business facts. |
| P1-04 | Provider adapter boundary and bounded attempt/time/token/cost behavior; TEST-018/019/021/025. | Actual endpoint integration is blocked by OPEN-005 and current prohibition on provider calls, even with synthetic input. |
| P1-05 | Versioned synthetic corpus, expected facts/referrals, evaluator and failure-inclusive denominators; TEST-022–024. | Real-data evaluation remains required and blocked by OPEN-004/005/006/010. Synthetic truth is developer-authored, not Finance adjudication. |
| P1-06 | Malformed JSON/schema, wrong-claim/stale/fabricated citations, untrusted instructions, safe errors, timeouts and bounded failures; TEST-010/011/017–019/022/023/025. | Fixture regression can be executed; the whole task remains partial while actual-provider evaluation is blocked. |
| SH-02–04 | Actual seam into Person 2's validation/review, integrated security/E2E and demonstration. | A Person 1 contract smoke check alone does not establish M2, M3, M4 or complete shared work. Person 2's approval/export implementation remains outside this workstream. |

## Result labels and later evaluation

Runtime evidence belongs with the implementation checkpoint and measured `eval/` artifacts. This document supplies requirements and does not invent test outcomes.

- **Implemented:** code exists; this label alone says nothing about execution, provider qualification or client acceptance.
- **Tested with synthetic fixtures:** an actual local run exercises the documented fixture/contract/security boundary. State exact counts, failures, configuration, versions and latency. The fixture adapter is mocked.
- **Actual-provider evaluation:** incomplete while provider access/configuration/permission/budget are unresolved or provider calls are prohibited. No substitute provider is authorized.
- **Real-client-data evaluation:** required later; blocked by OPEN-004, OPEN-005, OPEN-006 and OPEN-010 until specific processing location/provider, retention, client permission, upstream passport boundary, validated policies and Finance-confirmed labels are resolved. The restricted archive stays unopened meanwhile.

Evaluate extraction correctness, citation correctness, discrepancy/referral behavior, retrieval coverage, latency and cost separately. Required-field opportunities, material assertions and claims needing referral keep failures and abstentions in their denominators. Report unknown prices as unknown; zero external calls in fixture mode is not a verified model price. Statistical pass criteria remain OPEN-010. Related tour/revision families stay together in splits. Person 2 keeps final held-out cases/labels outside coding-agent working folders and executes the final run once after all relevant versions are frozen; fixes after exposure require fresh cases or an explicit limitation.


## Subsequent measured synthetic provider work

The later user answer authorizes live synthetic baseline/tests with no USD cap. Azure settings were loaded locally without being displayed or modified. The actual configured chat endpoint now has measured synthetic development results: the compact projection matched32 facts/citations and6 referral outcomes across six cases. Fifteen development requests including the preserved earlier failures are documented in the call ledger. No embeddings or automatic retries were used. Explicit1.2 unpriced schemas retain missing prices as null;1.0/1.1 stay unchanged. Provider wire formats are separately recorded and full citations still reach Person 2.

This updates the synthetic portion of P1-04/05/06; earlier no-provider-call/incomplete-adapter statements describe the initial stage. Real-data/privacy/policy/Finance/holdout gates and shared integration remain. No new client answer, policy, acceptance threshold or actual real-claim result is inferred from these tests.
