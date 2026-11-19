# Wayfarer: fixed LLM workflow and one agent

This package adds two model-backed approaches to the working Python baseline. Both use the same protected readers, evidence validator, Finance rules and decimal calculator.

| Approach | Who chooses the checks? | What the model does |
| --- | --- | --- |
| Plain Python baseline | Python | No model calls |
| Fixed LLM workflow | Python, in a preset order | Extract candidate facts from the permitted evidence and submit them for checking |
| One agent | The model selects permitted tools | Gather the required evidence and references, then submit candidate facts for checking |

The Python baseline already matched all 20 development amounts. This comparison asks whether the model adds a useful benefit. It does not assume that an agent is the best solution.

## 1. Install in your existing Coder project

Download `Wayfarer_llm_comparison.zip` into `wayfarer-poc`, where `development/` and `outputs/` already exist. With your `.venv` active:

```bash
python -m zipfile -e Wayfarer_llm_comparison.zip .
python -m pip install -r Wayfarer_llm_comparison/requirements.txt
```

The new package contains its own copy of the shared code. You do not need to replace the previous working baseline folder or its results.

## 2. Set the course deployment

Use the same three settings that work in your course notebooks:

```text
AZURE_OPENAI_ENDPOINT
AZURE_OPENAI_API_KEY
AZURE_OPENAI_MODEL
```

The code looks for `.env` in the current folder and then parent folders, following the course convention. Existing process environment variables take precedence. If you already have the correct `.env`, reuse it. You can choose an exact file with `--env-file PATH`.

If you need a new `.env`, use this command. It creates the file only when one does not already exist:

```bash
python - <<'PY'
from pathlib import Path
target = Path('.env')
if target.exists():
    print('Existing .env kept. Open it to check the three course settings.')
else:
    target.write_text(Path('Wayfarer_llm_comparison/.env.example').read_text())
    print('Created .env. Fill in the three course settings in VS Code.')
PY
```

Open `.env` in VS Code and enter those values. `AZURE_OPENAI_ENDPOINT` is the course's OpenAI-compatible **base URL**, including its API path. Use the exact value from a working notebook; do not guess a deployment URL. No model name is hardcoded. The initial reasoning setting is `low`, matching the course practice. A deployment that rejects a setting needs a deliberate configuration change and another connection test.

Keep `.env` out of Git. If you do not already have an ignore rule, add these lines to the repository's existing `.gitignore`:

```gitignore
.env
.env.*
!.env.example
.venv/
__pycache__/
```

Do not paste an API key into chat or commit it. You can share terminal output from the commands below; these commands do not print credentials.

## 3. Check the connection without sending claims

```bash
python Wayfarer_llm_comparison/check_model_setup.py
```

This sends a synthetic request that asks the deployment to return the number 17 through a function call. It checks the actual request settings and function-call response, and saves non-secret settings and usage to `outputs/model_setup_check.json`.

Expected first line:

```text
Synthetic model connection and function-call check passed.
```

If it fails, resolve that first. The error code distinguishes missing configuration, deployment rejection and processing limits. The connection check does not open the claims folder.

## 4. Start with two development claims

```bash
python Wayfarer_llm_comparison/run_comparison.py --claims C-0901 C-0917
```

This processes each claim once with the workflow and once with the agent. C-0901 is a routine example; C-0917 has an Ops status amendment and incorrect requested extras. The supported amounts remain S$350 and S$950. Live-model success and the number of calls must be measured; they are not guaranteed by the offline tests.

Each terminal line shows the approach, repeat, claim, supported amount if completed, run status and number of model requests. The agent prints a line after finishing each claim, so it can take longer to show its first result. It is bounded by two minutes per claim by default.

Open `outputs/comparison_latest.json`. A unique `comparison_<batch ID>.json` and a per-claim `.jsonl` preserve each run. The JSONL is written and flushed after each claim, so completed work remains available if the batch later stops.

The record includes the checked amount, claimed amount, difference, line items, Ops flags, replacement links, citations, next action, tool decisions, run status, calls, tokens, elapsed time, prompt/configuration/code versions and document hashes. Provider replies, raw tool arguments and claim bodies are not copied into run logs.

`provenance_screen_pass` means the submitted facts matched the independently registered reader findings and required checks were performed. It is **not** an independent judgement of document truth. `complete_review_pass` stays `null` until a person checks the evidence, required flags and usefulness of the next action.

## 5. Development comparison and scoring

After the two-claim run works, use all development claims:

```bash
python Wayfarer_llm_comparison/run_comparison.py --all-development
```

You can choose `--approach workflow` or `--approach agent`, and use `--repeats 2` for fresh development repeats. Repeats create new model requests and session state. Shared parsed documents are read-only and identical for both approaches. The runner records common document preparation separately from per-claim model processing. It does not measure human input preparation or checking time.

Score saved predictions using the separate scoring ZIP, if it is available alongside your other project files:

```bash
python Wayfarer_llm_comparison/evaluate_development.py --scoring-zip Wayfarer_scoring_only.zip
```

The evaluator reads only `development/checked_claims.csv` from that ZIP. It never calls the model. It supports the two-claim trial as well as the full development run. It writes amount scores, incomplete/failed runs, over/underpayment counts, runtime, calls and usage. A blank CSV checklist is provided for human review; existing checklist work is preserved if scoring is repeated.

Check the sources against the original permitted document evidence, every required Ops/replacement flag, how missing or conflicting evidence was handled, and whether the next action helps Finance. Record the human checking time separately. Treat this as a trial, since you already know some development cases.

The development runner refuses reserved claim IDs. The planned 10-claim, four-repeat final experiment needs the frozen final runner after development is complete. Keep the reserved inputs and final key closed. No final-test files or labels were opened while building this package. The prior planning review's answer-key exposure must still be disclosed for the overall project.

## Boundaries and stopping rules

- The model receives flight-header fields only from recognised manifests. The passenger table and passport values are excluded. The known pack's passport pattern is also screened at model input, output and saved-result boundaries.
- Claim text is treated as untrusted evidence. The tool harness, rather than the prompt alone, restricts actions. It exposes no payment, email, network-fetch, shell or arbitrary-file tool.
- Document IDs come from the active claim. Other claims become readable only after a same-tour lookup authorises their claim document. Passing a guessed path or another tour's document ID is denied.
- Python requires rules, tour/HR, duplicate checks and all available supporting roles before accepting a candidate. Valid schema alone does not establish source support.
- One targeted correction of a rejected calculation is allowed. Known missing files remain missing and produce a pending review; they are not filled through a retry.
- SDK retries are disabled. The application allows one explicit retry for a transient request failure, with both attempts counted. Authentication and invalid-deployment requests stop the batch.
- Each claim starts with a 12-request limit, a two-minute deadline, a per-request timeout, an input-token engineering bound, a total-token bound and an output-token limit. A timed-out call cannot later turn a run into a success.
- Token guards use a deliberately conservative UTF-8 byte bound plus framing headroom for this text-only byte-BPE deployment. This is not measured tokenisation. Actual provider usage is recorded separately. Calibrate limits on development inputs before freezing.
- Optional verified input/output prices and a spending cap can be configured in `.env`. With no verified prices, cost is `null`. Known-usage prices are upper estimates at the full input rate; cache discounts are not applied. Unreported usage from a failed request keeps total cost unknown and conservatively reserves its possible usage.
- Run exits are separate from officer statuses: `completed`, `budget_exhausted`, `stalled`, `refused` or `error`. An incomplete model run retains supported components and has no final payable amount. There is no silent fallback that disguises a failed agent as a successful Python baseline.
- Every result remains a proposed Finance review. No payment is approved or released.

## What this first comparison can establish

The shared readers already identify typed facts from the known development layouts. The model extracts candidates from permitted claim text and supporting extracts; Python checks them against those reader findings. The agent selects the next permitted check and can inspect related corrections or respond to feedback.

This version tests bounded tool selection and review assembly. It does not demonstrate that an LLM can recover a document layout that the shared reader cannot register. An unrecognised or unsafe document is referred before model processing. The same limitation applies to both approaches.

Boarding passes are checked for presence only. Finance must inspect identity, dates and the outbound and return legs. The supplied hotel list is treated as the first hotel's record under the data-pack convention. The detector is not a universal PII detector, and document authenticity is not established.

If the simpler Python baseline provides equally useful reviews at lower cost and effort, recommend it. The agent remains a measured experiment, with its extra calls and failure modes reported. A second agent is still optional and should address a demonstrated development problem.

## Local verification completed before delivery

The package passed the calculator, document-reader and model-runtime tests. The runtime tests use synthetic responses; one test exercises the real OpenAI SDK through a mocked HTTP transport. An additional offline integration processed all 20 development claims through both approaches with scripted tool calls, including Ops amendments and the corrected submission. These tests establish wiring and harness behaviour, not live-model accuracy, latency, cost or resistance to a document attack by an actual model.

No course credentials were available in the build environment. The connection test and live two-claim trial above are the next checks.

Run the tests in Coder with:

```bash
cd Wayfarer_llm_comparison
python -m unittest discover -s tests -v
python -m unittest discover -s . -p 'test_manifest_reader.py' -v
cd ..
```

The new runtime is in `wayfarer_llm/`. `run_comparison.py` handles development runs, `check_model_setup.py` checks the connection, and `evaluate_development.py` scores saved results. The earlier plain-Python runner is also included for reproducibility. A browser queue, automatic stale-result display, frozen final-evaluation runner and presentation materials remain later steps.

Implementation references: [official function-calling guide](https://developers.openai.com/api/docs/guides/function-calling), [official Python SDK reference](https://developers.openai.com/api/reference/python), and the supplied course notebooks. The harness matches each tool result to its request ID and configures SDK retries explicitly.
