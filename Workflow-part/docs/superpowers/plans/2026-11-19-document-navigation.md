# Document navigation and compact maintenance

**Goal:** Make Finance and Maintenance documents zoomable and draggable, and keep the desktop Maintenance workflow within one viewport.

**Architecture:** A shared pointer-pan hook preserves native touch/trackpad scrolling. Finance retains its source workspace; Maintenance gets a focused source viewer with independent reading state. Desktop stage content uses bounded flex/grid panels; source and field lists scroll internally. Small screens retain a readable stacked layout.

**Scope:** Existing React/TypeScript/CSS only. No backend, model, financial workflow or evaluation changes.

- [x] Shared mouse drag/pointer capture with grab/grabbing affordances; extracted text remains selectable when Hand is off.
- [x] Both viewers support 50–300% zoom, fit width, reset and independent document positions.
- [x] Finance comparison panes preserve independent zoom and horizontal/vertical reading positions.
- [x] Maintenance source viewer supports page citations, original/text switching, zoom and drag while preserving source identity.
- [x] At 1440×900 and 1366×768, Maintenance has no outer page scroll; stage controls, primary actions and key metrics stay visible, with only document/detail panels scrolling.
- [x] Investigation notes, optional instructions, provenance and history remain accessible through disclosures instead of filling the initial screen.
- [x] Existing complete demo, Finance review and accessibility checks pass; browser tests verify actual pointer drag, zoom, fit/reset and layout boundaries.

Implementation uses the current working branch and preserves user state. Base commit: `7f773f9`.

Validation: build/typecheck passed; all24 browser scenarios passed, including real mouse dragging, per-document xy/zoom restoration, desktop1440×900 and1366×768 populatedstage boundaries, mobile accessibility and existingFinance flows. Independent source review found no material issues; root-cause classification remains visible in the compact report header.
