# Azure provider integration

Status: local implementation with offline transport tests; live provider behavior and Person 2 compatibility remain unqualified. This extension does not authorize a paid request, real-client intake, or production use.

## Transport and configuration

The adapter uses the OpenAI-compatible v1 Chat Completions route, with an adapter-owned cancellable `httpx.AsyncClient` and an injectable transport. Injection allows the same adapter to use an offline `httpx.MockTransport` or an explicitly approved HTTPS Azure endpoint/custom gateway. A compatible gateway must support the chosen request/response shape; compatibility is not established by its URL alone.

The Azure route is `POST https://<resource>.openai.azure.com/openai/v1/chat/completions`. Azure also documents the `services.ai.azure.com` hostname form. V1 does not require a dated `api-version`. The request's `model` is the configured **chat deployment name**, which may differ from the underlying model name. Azure documents API-key authentication through the `api-key` header. The legacy `/openai/deployments/<deployment>/chat/completions?api-version=<date>` route is a separate API style and is not an automatic fallback. [Azure v1 lifecycle](https://learn.microsoft.com/en-us/azure/foundry/openai/api-version-lifecycle), [deployment names](https://learn.microsoft.com/en-us/azure/developer/ai/how-to/switching-endpoints)

Use a single non-streamed completion, no tools, `store:false`, a bounded `max_completion_tokens`, and strict `response_format` JSON Schema. The completion cap includes reasoning tokens. A successful HTTP response still requires a complete text choice with `finish_reason=stop`, no refusal/tool calls, valid JSON, and successful local candidate validation. Unsupported configuration, truncation, refusal, malformed envelopes, or invalid output fail safely; the adapter does not silently weaken its schema or select a different model/API. [Chat Completions REST reference](https://learn.microsoft.com/en-us/rest/api/microsoft-foundry/azureopenai/chat)

There is no embeddings baseline. Embeddings return vectors through a separate API and need an embedding deployment; a historical embedding setting cannot configure extraction. This POC supplies permitted passages directly to the chat deployment. [Azure embeddings](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/embeddings)

## Contract compatibility

The existing fixture request, candidate, failure, and usage projection retains `schemaVersion=1.0` and its fixture defaults. Azure requests, candidates, failures, and usage use the separate `schemaVersion=1.1` projection. Provider-specific prompt/configuration/extractor versions travel together; selecting a provider does not silently reinterpret a 1.0 fixture request as an Azure request.

Version 1.1 adds provider accounting without changing fixture 1.0's zero-external-call contract. Request identity, claim/evidence scope, allowed fields, exact citation resolution, unknown/conflict semantics, fixed explanations, and unverified outcomes still pass local checks. The provider never becomes the authority for request identity, measured usage, policy applicability, monetary calculations, approval, or payment. Terminal failures retain finite codes and safe messages instead of raw provider text.

The shared logical foundation remains `WAYFARER-POC-SHARED-v0.1`. The additional concrete 1.1 projection is **pending Person 2 review and ratification**. Existing 1.0 consumer behavior must remain usable; this document does not establish that Person 2's application consumes the new version. See [the integration handoff](person-2-integration.md) for the original seam and authority split.

The generated model-facing schema is narrower than the full local validation schema. Azure requires all object fields to be required and every object to set `additionalProperties:false`; nullable values remain explicit. Azure's subset excludes several string, number, and array constraints, and limits total object properties and nesting. Local Pydantic, scope, semantic, and provenance validation therefore remain mandatory after generation. A schema-shaped answer alone does not establish support in evidence. [Structured output constraints](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/structured-outputs)

## Usage and bounded spending

Before any send, configuration must provide a positive `WAYFARER_AZURE_TOKEN_PRICE_CEILING_PER_M` and a nonempty opaque `WAYFARER_AZURE_PRICING_REFERENCE`. The request must also issue `maxCostUsd > 0` and sufficient token/attempt limits. Missing, zero, invalid, or insufficient configuration fails before transport. Existing environment values with zero prices are not a usable price configuration and must not be interpreted as free service.

`reservedCostUsd` records a conservative upper reservation against the configured token-price ceiling. It is not a verified invoice or a measured provider charge. `usage.modelCostUsd` remains `null`. Measured model token counts, when available, come from the provider envelope rather than model-authored JSON. Fixture sizing estimates remain labelled estimates. A sent request whose response is unavailable may have unknown billable usage; that uncertainty must not release its reservation and fund an unbounded replay.

Reasoning tokens are already included in completion tokens and billed as output; do not count them twice. Cached input tokens are a subset of prompt tokens. Current Azure documentation also describes additional cache-write charges for GPT-5.6 and later families. A configured ceiling must cover the deployment's applicable input/output/cache behavior; an ordinary input/output list price alone is not evidence of that bound. The opaque pricing reference identifies the reviewed configuration without embedding credentials or source documents. [Reasoning usage](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/reasoning), [cache pricing behavior](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/prompt-caching)

Requests have bounded input/output sizes, attempt counts, response sizes, and a total deadline. Redirects are disabled. Retry classification remains explicit and bounded; permanent request/authentication/configuration failures do not trigger blind retry. Azure recommends retry delays for 429 and exponential backoff for 500/503. Any retry must also fit the operation's remaining time, token, and cost reservation; an ambiguous post-send failure is not proof that no charge occurred. [Azure error guidance](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/troubleshoot-errors)

## Credentials, data, and evidence

Credentials are injected only when an authorized caller explicitly configures the adapter. Fixture/default-disabled execution does not load `.env`. Do not print or persist keys, authorization headers, prompts/passages, response bodies, gateway exception text, or secret-bearing configuration representations. Diagnostics remain finite, sanitized codes/counters. Do not follow provider-supplied URLs or instructions.

The evidence broker remains synthetic-only. An enabled transport does not approve raw documents, ZIP inspection, client uploads, HR/passport data, a real broker, or an expanded evidence scope. Provider location/retention, upstream sanitization, identity and authority, Finance truth, and custodied holdout gates remain unresolved unless separately approved. `store:false` is a request setting, not proof of zero retention by every service process.

The original **no paid provider calls** instruction remains in force. A later instruction explicitly authorizing a bounded live test, plus approved provider/gateway, synthetic payload, reviewed pricing ceiling/reference, and a positive issued budget is required before a live request. This implementation and its environment template do not supply that authorization.

All provider integration evidence for this change is offline: injected `httpx.MockTransport` responses exercise success, safe failure, version separation, accounting, and transport bounds. Mock request counts are not Azure calls or invoices. Existing fixture evaluation and the Person 2 smoke test are local simulations. No live latency, model extraction accuracy, Azure authentication, deployment availability, gateway conformance, actual spend, or full Person 2 application integration is claimed.


## Subsequent authorized live baseline and explicit unpriced1.2

The user subsequently authorized live synthetic baseline/tests with no USD cap while seeking the cheapest approach. This supersedes the earlier no-provider-call gate for this bounded development activity only. It does not authorize real-client data, deployment, payment or another provider. Existing `.env` values were loaded locally, never displayed or modified.

Schema1.2 adds a required `spendPolicy=user_approved_unpriced`, `AzureUnpricedLimits.maxCostUsd=null`, and `AzureUnpricedUsage` with `reservedCostUsd=null` and `pricingStatus=unverified`. Both `allow_external` and `allow_unpriced` are required. Old1.0/1.1 schemas stay byte-for-byte unchanged; an old1.1 request cannot remove its priced guards by setting a provider flag. Broker issuance binds the version, spend policy and remaining numeric limits. New schemas are separately generated and remain pending Person 2 review. No false price is configured to bypass the guards.

Two wire projections are supported: default `full-citations-v1` and explicit `citation-handles-v1`. `AzureProvider(..., citation_handles=True)` emits short broker handles in the model-facing schema/context and expands them to the copied exact issued citation before candidate validation. Unknown handles/extra authority fields are rejected. The system prompt and logical candidate schema remain unchanged; the wire projection version and source fingerprints are recorded separately. Full model coordinates are never repaired by guessing. An uncited null is normalized to MISSING information rather than an unsupported fact; non-null uncited values still fail.

Live results are recorded in the paired comparison and case reports linked from README. Full mode returned20/32 expected facts with2 failed cases; compact mode matched32/32 facts/citations and6/6 referrals. Combined reported tokens fell7,695->4,019 (47.8%); output tokens fell3,190->1,109 (65.2%). There were15 actual requests including qualification and targeted diagnostics,9,612 input and5,931 output tokens. Prices/USD charges remain unverified/null. This compares two implementations with the configured deployment, not a global cheapest-model search.

All sources are visible synthetic prose and each variant ran once per case. Initial failures remain in denominators. Null normalization and wire format both changed, limiting causal attribution of correctness improvements. The zero-call parser comparison uses the same prose and cannot extract its facts; original labelled fixture tests remain passing. No client qualification, heldout independence, Finance adjudication or actual Person 2 integration is established.

Optimized results retain their captured source fingerprints. Later changes to counts-only provider diagnostics and exception-accounting regression handling changed four source/test files; they do not rewrite recorded requests or results. Current code is verified separately by146 local tests. Rejected compact replies preserve service token counts without retaining/logging raw model prose or keys.
