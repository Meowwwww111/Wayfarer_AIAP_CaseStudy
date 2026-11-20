# Mangrove independent skill test and finalization

20 November 2026, Singapore time. Contribution prepared on `akbar/finalize-scoping-skill`, based on shared main `3a4fb329f7153dba47b180e46e46d7b4e5827087`. Changes are confined to the skill package, its shortcut/index and validation records. No application code, client data or slides were changed.

## Inputs and procedure

- Official [Mangrove Café Group brief, case 4](../../../POC-part/study-guide/content/day1-usecases.html#s1-uc4), including its warehouse extract, four example questions and common meeting instructions.
- Pre-revision skill: the package at base main, byte-identical to the earlier `6af215f` package apart from the folder rename. The first test used the previous read-only snapshot's identical package.
- A separate agent received only that package, the official brief and a request to produce a scoped data assistant with discovery, evidence, requirements, evaluation, safety, cost and gates. It was instructed not to read prior walkthroughs/implementation or invent client replies/results. No parent conclusions, suspected defects or desired answers were supplied for this first pass.
- Its actual [first scope](before.md) and [assessment](review.md) were retained. The agent assessed its own output: independence is relative to the original skill author/parent context, not a second independent evaluator of that output. The parent also reviewed the artifacts against the raw brief.
- The parent revised the skill using demonstrated omissions, alongside the user's explicit completeness requirements and verified Wayfarer lessons. The same agent then read the revised package and produced [replacement sections](after.md) and a [retest assessment](retest.md). This second pass is feedback-informed, not blind; unchanged sections remain in the first scope.

These are actual agent-produced scoping artifacts. There were no warehouse queries, provider calls, numerical benchmarks, client interviews or operating-system changes in this test. Source-link portability was normalized when copying the four files into this directory; substantive output was not rewritten. [Hashes](artifact-hashes.json) retain both raw-agent and repository-copy digests. References to temporary source links inside the original assessments describe the original generation context.

## Demonstrated deficiencies, changes and retest

1. The first scope bundled too many discovery questions. Step 2 now calls for a time budget and first feasibility-changing question. The retest provides six primary questions plus a three-minute read-back in a proposed 30-minute agenda, with separate evidence requests. It has not been timed with real stakeholders.
2. The first scope had combined requirement categories and broad open-question entries. The package now explicitly separates functional and non-functional requirements, data availability/access and individually tracked decisions. The retest contains F01–F05, N01–N06 and O01–O11. Some same-topic subdecisions still need child records; unknown thresholds are not complete acceptance contracts.
3. Generic grouped splitting did not resolve analytical overlap. Conditional analytical questions and Step 5 now require a domain-specific leakage/sufficiency rationale. The retest treats shared source rows and overlapping periods as connected groups, discloses shared answer logic and blocks a holdout claim if adequate groups do not exist.
4. Privacy emphasis did not fully cover sensitive user questions and retained originals. Step 3 and references now inventory ingestion, originals, model input, logs, storage, UI and exports. The retest includes free-text minimization and a deterministic no-external-model fallback. These are proposals, not verified controls or processing permission.
5. The first cost section only described varying assumptions. Step 6 now requires actual sensitivity or a symbolic break-even condition. The retest derives `H = Nq(m-a)/60 - S` and `q > 60S/[N(m-a)]` when `m>a`, explaining how residual work or low eligible share can remove the benefit. No numeric inputs or prices were fabricated.

The baseline already preserved Finance's net-sales formula, separate delivery subtotals, Singapore versus UTC timing, nightly freshness and a narrow alternative to unrestricted multi-agent queries. The revision retains those strengths. It does not turn Mangrove-specific SQL checks into universal requirements for unrelated projects.

## Wayfarer lessons retained or added

- Trip-end-to-payment is not model latency; submission and Accounting waits may prevent the broader target.
- Personal Finance approval and Accounting execution remain distinct from extraction, calculation and export.
- A restriction on passport numbers must be checked across application storage/display paths, not only model payloads. This skill change does not repair or certify the existing PoC.
- Preserve frozen failures, then label repaired reruns separately; exposed cases cannot become an unseen holdout by renaming them. Ten cases repeated four times are ten distinct cases and forty attempts.
- Compare amount correctness, supported facts, human usefulness, runtime and usage separately. Unknown prices remain unknown; hours released are not cash saved.
- Preserve Brightwater's exact output-template and urgent-escalation improvements from its earlier self-review.

## Module 6 and assignment coverage

The official guide's [skill instructions](../../../POC-part/study-guide/content/day2-delivery.html) require an ordered reusable package, `name` matching its folder, a description of when it activates, reference questions/red flags, reusable templates, testing on a different official brief, improvements and a repeat. They do not require a second application PoC or client certification.

- Frontmatter and activation: `SKILL.md` header; retained discriminating scoping description.
- Business discovery, stakeholder map, ranked questions and facts/assumptions/unknowns: Steps 1–3; evidence template and question bank.
- Evidence logging: source/status/limitation/owner/follow-up fields plus independently closable open decisions.
- Testable functional and non-functional requirements: Step 4, scope template and corresponding tests in Step 5.
- Data feasibility/access: Step 3 and data/template/reference branches; availability is distinct from permission.
- Technical selection: Step 4's simplest sufficient alternative, rejected choices, deterministic rules and bounded authority.
- Evaluation: Step 5's labels, coverage, exposure, grouping, freeze, failures, metrics and measurement boundaries.
- Human approval/safety: Steps 3–5 plus warning signs and operation boundaries; drafting does not authorize actions.
- Cost/operations, scope and gates: Steps 4/6/7 and templates; verified prices, symbolic sensitivity, support, incident/rollback and PoC/project/pilot/full-use gates.
- Supporting resources and reuse: two references, two templates, prior Brightwater record and this independently generated Mangrove pass with feedback-informed retest.

## Checks and limits

The completed package passes the standard `quick_validate.py` skill structural check (PyYAML 6.0.3 in an isolated temporary validation environment). Package frontmatter, description/folder limits, under-500-line entry point, resource links, resolving root symlink, committed artifact hashes and Git whitespace are also checked before commit. These checks establish package integrity, not behavior quality; the actual transfer artifacts provide the behavioral evidence.

No statistical reliability, independent human review, real-data qualification or client acceptance is established. The separate agent used the same available model family; this is not a cross-model experiment. The retest is not blinded or experimentally isolated from feedback. Data, labels, owners, operating targets, prices and permission remain absent for Mangrove. No new-case claim-processing run was performed for Wayfarer.

## Integration checklist

1. Review and merge this dedicated skill branch into current main through the team's normal process; do not replace teammates' application or deck changes.
2. Open `skill/llm-project-scoping/SKILL.md` after merge: it must resolve to `POC-part/skill/llm-project-scoping/SKILL.md`. No duplicate package or `skills.md` is needed.
3. Presenter may now describe the additional independent agent transfer and its limitations. Older handover/slide notes still describe only Brightwater self-review; reconcile the spoken account without presenting it as independent human/client validation.
4. The latest base renamed `Workflow-part` to `POC-part` and `Agent-part` to `Comparison-part`. Other root shortcuts and historical documents still reference old names. They are outside this skill contribution; the integration/demo owner should inspect them before using those paths.
