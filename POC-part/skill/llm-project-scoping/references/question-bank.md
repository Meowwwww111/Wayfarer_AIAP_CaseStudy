# Discovery questions by decision

## Outcome and time
- Walk through the last delayed or incorrect case. What event starts the clock and what evidence stops it?
- Which waits are under this team's control? What are current volume, median time and difficult-case time?
- Wayfarer lesson: asking about payment timing exposed the mismatch between a one-week ambition, 30-day submission and payment runs.

## People and authority
- Who reads, corrects, approves and executes the result? Who adjudicates a policy conflict?
- Which action must remain personal, even when every check passes?
- Wayfarer lesson: a useful review is not personal approval; export is not payment release.

## Data and examples
- Show a normal input, a difficult input, the expected output and an output you would never accept.
- Who owns each source and policy version? Which fields may enter a model, where, and under which retention terms?
- What can we do if a source is unavailable? Ask this before designing the integration.
- Which samples and layouts exist now, how representative are they, and when does each source refresh? What is requested but not yet supplied?
- Where does restricted content remain in originals, previews, logs or exports after model-input minimization? Wayfarer's passport restriction applies beyond extracted fields.

## Output contract and urgency
- Which exact sections, order, fields and file format must the output preserve?
- Which cases need action before the ordinary reporting cycle, and who receives them?
- Cross-case lesson: Brightwater requires six report sections; broad sentiment accuracy cannot stand in for urgent-issue handling.

## Quality and error cost
- Is a wrong answer worse than a referral? What is the cost of a miss and of a false alarm?
- What exact field or outcome is scored, over which denominator, with whose labels?
- Which related records must stay together? Has any proposed test case already influenced development?
- Which exact business definitions, timezone boundaries and aggregation rules determine an acceptable answer? Show a boundary example and ask a domain owner to adjudicate it.
- Which user actions and exceptions must work, and which latency, freshness, access, reliability or usability constraints would make an otherwise correct result unusable?
- Are these distinct cases or repeated attempts? Where is the untouched original failed run, and what changed before the recovery run?

## Operations and economics
- Who supports the system, handles incidents and can disable it? What happens after an uncertain external action?
- What is the allowed spend per case and the end-to-end timeout? Are prices verified?
- What human effort remains and how will we measure it against today's process?

## Analytical data questions (when answers depend on tables)
- Which timezone, metric definition, row grain, join cardinality and ratio denominator determine the answer? Confirm aggregation and rounding with the domain owner; never infer them from a column name alone.
- Can evaluation queries share rows, periods, entities or answer logic across a nominal split? State the leakage boundary and what generalization the split can actually test.
- Could a manager's question itself contain private information before the model sees it? Define permitted context/minimization or a no-external-model fallback.
- Mangrove transfer lesson: nightly refresh is not live data; header-to-line joins can inflate totals; an average of averages can differ from a ratio of sums. These are questions/checks for relevant cases, not assumptions about every client's data.

## Strong versus weak answers
Weak: “99% accurate.” Strong: “Finance proposes exact entitlement scoring on all expected claims, counting failures/referrals, with a separate supported-fact check; sample size and target await approval.”
Weak: “It saves weeks.” Strong: “Reported total delay is about four weeks; review time and downstream waits have not yet been measured separately.”
Weak: “The agent completed every case.” Strong: “40 runs completed; monetary correctness, evidence quality and review usefulness require their own scores.”
