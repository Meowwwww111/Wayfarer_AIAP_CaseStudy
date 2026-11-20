# Frozen final evaluation

Install alongside Wayfarer_llm_comparison and Wayfarer_baseline. No changes to their processing logic. Run from wayfarer-poc with its virtual environment active.

1. Extract this ZIP. Move the downloaded ZIP outside the repository if untracked.
2. Commit Wayfarer_final_evaluation before running. git status must be clean.
3. Extract Wayfarer_final_test_inputs.zip into final_test (outside model/code preparation until now). No scoring labels in that folder.
4. Run:

    python Wayfarer_final_evaluation/run_final.py

Default: one Python baseline run and four fresh repeats each of workflow and agent: 10 baseline + 80 model-approach claim runs. Calls can substantially exceed 80 because the agent makes multiple calls. Existing configured limits apply per claim. No payment actions.

Outputs are exclusively created in outputs/final_evaluation. It refuses to overwrite a previous run. Preserve partial runs and their failure information. Do not automatically rerun a failed batch; first record the reason. Authentication/setup failures may stop model processing with partial JSONL retained. A completed.json marker is required for scoring.

5. After completion:

    python Wayfarer_final_evaluation/score_final.py --labels Wayfarer_scoring_only.zip

Predictions and freeze are written before any label read. Scoring reads only the final_test member of the scoring ZIP. Baseline uses the same imported shared core as the model approaches; its saved baseline-only code list is supplemented by the full freeze manifest. Input/source references are hashed by existing components. Model claim times exclude shared evidence preparation, reported separately; baseline row times include per-claim reading. Do not compare those timings as identical end-to-end latency. Use batch timings and disclose their boundaries.

Limitations: earlier planning review saw the answer key. The teammate's system also used these cases previously. Do not describe the team evaluation as entirely unseen. Four repeats do not turn ten distinct claims into forty independent examples. Exact-amount matches do not certify complete evidence/flag/next-action accuracy. This package has been checked offline; fresh model execution must be performed in your configured Coder environment.
