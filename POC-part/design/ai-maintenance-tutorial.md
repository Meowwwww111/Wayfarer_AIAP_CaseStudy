# AI maintenance tutorial

## What changes from old to new?

Historical v1 is the saved baseline. Prepared v3 is an improved extraction workflow with retained results. These are workflow versions, not newly trained model weights. This screen lets engineers append instructions to the prepared prompt and evaluate a candidate. It does not offer a foundation-model selector or weight training.

The AI extracts facts; application rules calculate claim amounts. Investigate whether an incorrect amount comes from a missing fact, an extraction error, or application logic before choosing a fix.

## Walkthrough A: rehearse the prepared fix

1. Open http://localhost:8891 and sign in as Engineer.
2. In Flags, select **Seed 3 demo reports** if the list is empty.
3. Select C-0911. Compare the outbound manifest departure with the historical extraction and reviewed reference. Inspect the source quote for the midnight departure.
4. Write an **Investigation note**, select **Start investigating**, then **Mark fix in progress**.
5. Continue to Improve. Keep the prepared candidate and leave **Additional extraction instructions** empty. Prepared v3 already includes rules for compact midnight times and Ops amendments.
6. Record the hypothesis in **Change note**, then **Publish candidate**. A change note documents the experiment; it does not change the AI prompt. Publishing saves a version without activating it.
7. In Evaluate, select **Recorded replay**, then **Run recorded replay**. This displays retained results without new model requests.
8. Compare historical v1's 17/20 correct amounts with recorded v3's 20/20. Inspect individual fields and citations, including the flagged cases.
9. Select **Review release**, then **Activate in demo** after reviewing the passing result.
10. Return to Flags, record the confirming evidence, and **Mark report verified** for each applicable report in the Fixing state.

This demonstrates a known improvement. Replay does not test a new instruction you wrote.

## Walkthrough B: test your own prompt change

1. Identify a repeatable error from the documents. Write down the observed mistake and intended behavior.
2. In Improve, enter a distinct candidate label such as “Departure clarification experiment 1”.
3. Write a change note explaining the hypothesis.
4. Put the actual rule in **Additional extraction instructions**, for example:

   > When extracting scheduled_departure, use the scheduled outbound manifest departure. Interpret STD 0000 as 00:00. Cite the exact supporting source passage. If the departure is unsupported, return null rather than guessing.

   Prepared v3 already covers this example; it illustrates the process rather than promising another improvement. Write general rules, not a particular claim's expected answer.

5. **Publish candidate**. The effective prompt is the prepared base prompt plus your added instruction.
6. Choose **Live evaluation** and **Run live evaluation**. This runs the configured model on all 20 training sources. Reviewed answers are used for scoring, not supplied to the model.
7. Inspect the flagged errors and previously correct cases. Check amount accuracy, precision (correct emitted facts), recall (expected facts found), and source citations.
8. If it fails, return to Improve, revise the instruction, publish another candidate and evaluate again. A small change makes the effect easier to understand.
9. If it passes, review the release, activate it in the demo, and verify the relevant flags.

The activation gate requires at least 99% amount accuracy, field precision and recall, no failed cases, and matching evaluation identities. For 20 amounts this means 20/20. Training results do not establish performance on unseen claims.

## Live evaluation availability

The current preview was started without live evaluation enabled. Custom instructions can be saved but cannot be tested through recorded replay.

The host operator must restart the preview with its existing state, accounts, web-root and Azure configuration preserved, adding `--maintenance-live`. Enabling this flag does not call the provider; pressing **Run live evaluation** starts the requests. Preserve the current database and avoid starting a second server on the same port.

## Replacing the underlying AI model

This is a separate configuration and deployment task, outside the current screen:

1. Retain the old provider deployment/configuration and baseline results.
2. Configure the intended new deployment outside this UI.
3. Run fresh evaluations on the same sources with the same scorer. Replay cannot measure the new model.
4. Compare errors, regressions, latency and measured usage; check separate held-out examples before a production decision.
5. Deploy through the actual runtime configuration with a rollback path.

The UI does not manage side-by-side provider deployments or production promotion. **Activate in demo** selects evaluated results for isolated maintenance inspection. It does not deploy a model, change Finance processing, or train weights.

## Implementation references

- Candidate publication and release: `../poc/wayfarer_poc/maintenance.py`
- Live source-only execution: `../poc/wayfarer_poc/maintenance_execution.py`
- Prepared prompt and appended instructions: `../poc/wayfarer_workflow/azure.py`
- Live-evaluation host option: `../poc/wayfarer_poc/__main__.py`
