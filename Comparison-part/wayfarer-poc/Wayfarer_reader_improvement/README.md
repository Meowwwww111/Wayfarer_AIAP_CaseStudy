# Post-evaluation reader improvement

This patch follows the original frozen run at commit 3bd9f33c51473ffc30aaf0f6de1f23684770b224, where all ten final amounts were withheld. Keep outputs/final_evaluation unchanged. These cases are now exposed; any improved run is diagnostic, not an unseen holdout.

Changes: broader content-based claim/hotel recognition, explicit prose amounts across wrapped rows, printed PAX/ROOMS and Total pax totals. An unreadable requested amount becomes an explicit missing fact instead of preventing all document registration. The LLM must still agree with independently supported facts; it cannot override an unresolved amount. Manifest isolation, reference joins, source validation, money calculation, payment approval boundary and conservative unidentified-claim batch check remain. Our existing claim tool already supplied claim text: this patch does not introduce a new text-extraction architecture or a new model.

The teammate's strengths informed recognition and failure-handling choices. No answer key values or claim-ID-specific payable amounts were added. No teammate source dependency is required. Unknown layouts, ambiguity and source conflicts still need review. Genuine unresolved document classification can still block a claim. Further model-assisted recovery would require explicit source-bound validation and separate testing.

Validation: 57 existing/new synthetic tests passed, 20 development amounts unchanged, ten post-evaluation input cases registered and produced baseline amounts. The ten produced amounts were not scored against reserved labels during patch development. No fresh API calls were made locally. This is a reader-recovery check, not proof of model performance or independent generalisation.

Install: extract Wayfarer_reader_improvement.zip from wayfarer-poc. It replaces two evidence.py files and the two evaluation scripts, and adds one test and this note. Commit the changes before running. Move the downloaded ZIP outside the repository if untracked.

Run AFTER COMMIT and clean git status:

    python Wayfarer_final_evaluation/run_final.py --post-evaluation --data ~/wayfarer-evaluation-files/wayfarer-final-inputs/data-pack

Four repeats by default, same as the original experiment. Results go to a NEW outputs/post_evaluation_reader_v2 folder. Preserve all attempts. Do not overwrite or erase the original run.

Score the original run first, then the diagnostic run, with the scoring archive (update path if needed):

    python Wayfarer_final_evaluation/score_final.py --run-dir outputs/final_evaluation --labels /path/to/Wayfarer_scoring_only.zip
    python Wayfarer_final_evaluation/score_final.py --run-dir outputs/post_evaluation_reader_v2 --labels /path/to/Wayfarer_scoring_only.zip

Do not run a score command twice into the same scores.json; it deliberately refuses to overwrite.
