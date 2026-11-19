# Wayfarer — 10-slide presentation draft

- [Editable PowerPoint](wayfarer-10-slides-draft.pptx): exactly 10 slides with speaker notes.
- [Slide text and narration](wayfarer-10-slides.md): reviewable Markdown.
- [Content source](slides.json): used by the artifact builder.
- [Published-requirements check](../scope/deliverables-requirements-check.md): the guide does not publish its grading rubric.

The deck describes S1 Agent, S2 Workflow and S3 deterministic baseline as the three systems within deliverable 2. The Agent-part fixed LLM comparator is explicitly separate from S2. See [system inventory](../scope/system-comparison.md).

The guide requests Google Slides. Import the PowerPoint there, inspect fonts/diagram sizing and rehearse; this draft is not yet a Google Slides document. Notes allocate 11 minutes narration, 3 minutes live demo and 1 minute skill walkthrough, followed by the separate 5-minute Q&A. Show the [context diagram](../design/diagrams/context.png) before the container diagram on slide 6.

Evidence is fictional/development or retrospective, not independent production acceptance. Criteria and owners are proposed. Use a prepared disposable local state for the demo, showing the source evidence, a normal case, an exception and the approval boundary. Saved reports are fallback evidence, not a substitute for a live demonstration.

Rebuild Word, PowerPoint and diagram exports from the repository root with `python scripts/build_deliverable_drafts.py` in an environment containing `python-docx`, `python-pptx` and `cairosvg`. The existing `workflow/` link preserves the original workstream deck directory.
