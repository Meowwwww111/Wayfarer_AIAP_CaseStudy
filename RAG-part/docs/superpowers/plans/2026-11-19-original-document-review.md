# Original document review

The claim workspace and comparison panes should default to the admitted original
PDFs so Finance can inspect their layout and complete contents inside the app.
Keep extracted passages available for citations and for sources without originals.

- Store original PDF bytes separately from model evidence, associated with the
  exact admitted source. Preserve existing financial revisions and decisions.
- Serve files through authenticated opaque document IDs, checking the current
  revision, projection digest and original checksum. Backfill the matching local
  demonstration archive; preserve arriving originals through intake recovery.
- Render PDF pages locally using PDF.js, with each pane retaining independent
  zoom and scroll. Label extracted text and missing/failed original previews.
- Verify real PDF rendering in both panes, position restoration, text fallback,
  authorization, stale documents, integrity, and intake recovery. Build the
  frontend, run the relevant Python/browser suites, and inspect the comparison.

Native browser PDF frames were considered; local PDF.js keeps the existing
independent reading controls and makes page rendering testable across browsers.
No provider call is needed to restore or display original documents.

Verification includes a pixel-level CCITT scan regression and local image-decoder
assets, so a successfully loaded PDF cannot hide a missing fax image decoder.
