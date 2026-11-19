# Choose how the engineer publishes and runs a candidate

Parent: [AI engineer maintenance demonstration](../map.md)
Type: grilling
Labels: wayfinder:grilling
Status: resolved
Blocked by: 01, 02

## Question

What should the engineer actually change, publish and execute during the presentation?

## Recommendation

Use a prepared version of the improved extraction pipeline, with a visible change summary and source/configuration identity. **Publish candidate** makes that version available to the demo evaluator. **Run evaluation** runs the genuine live extractor on the twenty training cases and retains the actual predictions before scoring.

This keeps a real system change visible without requiring a code editor or a model-training platform inside the dashboard. An in-app prompt/configuration editor is a larger alternative: effective prompt changes must be passed to the live extractor, versioned and measured rather than merely displayed.

A clearly labeled replay of retained measured results is a useful presentation alternative. It shows the original execution timestamp and never masquerades as a new provider execution. Do not switch from live execution to replay silently after a failure.

## Confirmed extension points

Current [engineering evaluation](../../../poc/wayfarer_poc/engineering.py) invokes registered offline executors. [Azure extraction](../../../poc/wayfarer_workflow/azure.py) is a separate live path with a code-embedded system prompt. A new live engineering executor is required; changing only the existing prompt text file does not change this live workflow.

Live calls should execute through durable evaluation attempts outside long-running database transactions. Evaluation IDs must be independent of financial run IDs; both versions use the same frozen source population without admitting evaluation outputs into Finance state.

## Implementation ruling

Under the user's build authorization, implement prepared v3 registration and optional additional extraction instructions. Published versions are immutable; effective prompt/code identities are checked before use. A fixed prepared-template compatibility pin limits historical replay to its approved adapter. Additional instructions require a genuine live evaluation. The host explicitly enables live execution; no provider calls occur on page load or publication.
