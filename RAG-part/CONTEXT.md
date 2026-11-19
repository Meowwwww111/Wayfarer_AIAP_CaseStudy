# Wayfarer claim review and maintenance

Language for investigating extraction problems and evaluating changes to claim processing.

## Language

**Finance flag**:
A report of a possible problem, tied to a particular claim revision and its evidence. A report is a reason to investigate, rather than an expected answer.

**Source document**:
The admitted evidence supporting a claim. Its original document and extracted text are two views of the same evidence.

**Extraction**:
The field values and supporting citations observed by the processing system before an officer's corrections.

**Checked entitlement**:
An independently reviewed expected final claim amount, expressed in exact cents. It establishes amount correctness rather than correctness of every extracted field.

**Expected fact**:
A reviewed field, value and unit, with the evidence needed to judge an extraction against the source.

**Candidate version**:
A proposed processing configuration being evaluated against another configuration.
_Avoid_: Reprocessing candidate, when referring to a system version.

**Reprocessing candidate**:
A proposed replacement input for an existing claim that Finance may adopt as a new revision.

**Training demo**:
The maintenance demonstration using the existing twenty training claims and explicitly seeded feedback.

**Recorded replay**:
Presentation of retained predictions and measurements from an earlier execution, identified as historical evidence.

**Exposed benchmark**:
Cases already used or examined during development. A changed partition or a repeated run does not make them unseen.
