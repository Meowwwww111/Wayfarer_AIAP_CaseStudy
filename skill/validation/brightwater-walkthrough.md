# Cross-case skill walkthrough — Brightwater Beverages
19 November 2026. Author-performed application and review of the draft skill, not an independent agent evaluation or client interview. The source is the different assigned-case brief in `Workflow-part/study-guide/content/day1-usecases.html#s1-uc3`; no external data or provider calls were used.

## First application
Reported facts: four analysts, eight to ten product launches/year, a report four weeks after launch, 1,500–6,000 English feedback items per launch, and about two weeks of analyst time to prepare the report. The sponsor asks for a first draft within two days, in the existing Word template, and requests agentic GraphRAG/self-improvement. These are brief statements, not measured baseline or agreed technical choices.

Stakeholders: Head of Consumer Insights (sponsor), Insights Analyst (daily user), brand managers/leadership (decision users), data/privacy owner and product-safety owner (proposed roles to confirm).

Ranked discovery questions:
1. Which missed reaction causes the most harm, who receives urgent concerns, and what false-alarm burden is acceptable?
2. What marks the start/end of the two-day target, and how much current work is reading, classification, drafting and review?
3. May hotline/email feedback and personal information enter the proposed provider? Who approves processing terms?
4. Show an accepted report, a poor report and the underlying comments; who adjudicates theme/sentiment labels?
5. How are duplicate/cross-posted comments and past-launch comparisons handled? Who controls taxonomy changes?

Proposed scope: a fixed workflow for one authorized launch, with code for deduplication/counts, a model for candidate themes/sentiment and cited draft synthesis, followed by analyst review. GraphRAG, autonomous publication and automatic learning from corrections are deferred pending evidence of benefit. Analyst-approved corrections form versioned evaluation material; they do not silently update the live system.

Riskiest assumption: the workflow can preserve decision-relevant and urgent reactions without producing misleading aggregate summaries. Baseline: analyst process or deterministic keyword/count summary. Qualify against independently labeled feedback; group duplicates and launches before splitting; keep a launch unseen. Measure important-theme recall, false alarms, citation support, reviewer effort and urgent-issue misses separately. Numeric targets remain proposed/unagreed; do not import Wayfarer's amount-accuracy metric.

Value formula: launches/year × analyst hours saved/report × loaded hourly cost minus review/model/operating/error costs. Two calendar weeks are not automatically 80 hours of effort for every analyst. Prices, workload allocation and the main time-saving assumption need measurement.

Recommendation: investigate a bounded report-drafting workflow before choosing graph infrastructure. Gate real-data work on access/retention approval; gate pilot on labels, urgent-issue handling, reviewed draft quality and measured effort reduction.

## Review and identified gaps
The first application asked about urgent errors and specified a cited draft, but did not explicitly preserve all six mandatory template headings or define the urgent-routing decision outside the report schedule. The source includes an illness allegation; that is a reason to ask about routing, not evidence of product causality or a medical conclusion. A broad sentiment score could hide such a miss.

## Revision made
Added a Step 4 requirement in SKILL.md to preserve exact output contracts and separate time-critical escalation from aggregate quality. Added corresponding discovery questions. This is a transferable requirement, not a Brightwater-only rule.

## Repeat of affected steps
The draft must retain, in this order: (1) Launch at a glance: feedback volume by channel, overall sentiment; (2) What consumers like: top themes, with example comments; (3) What consumers dislike: top themes, with example comments; (4) Reactions to watch: issues that need action now; (5) Compared with past launches; (6) Recommended next steps.

Expected outputs: a cited six-section Word draft; deterministic channel counts with explicit deduplication rules; an analyst review queue. Safety-related allegations should be flagged to the client-designated owner through a separately agreed process rather than waiting for the four-week report; no route, SLA or contact is assumed confirmed. Missing past-launch comparability is disclosed in section 5 rather than invented.

Proposed checks: all six sections present in order; every material claim grounded in permitted comments; urgent labeled cases evaluated separately with owner-approved recall/false-alarm thresholds; no autonomous product decision or publication. After a scenario review, these additions address the identified omissions. Execution on actual Brightwater documents, independent review and client acceptance remain pending.
