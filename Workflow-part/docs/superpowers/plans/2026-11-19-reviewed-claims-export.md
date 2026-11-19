# Reviewed claims export implementation plan

**Goal:** Export selected approved claims as one workbook.
**Architecture:** Authenticated read-only POST accepts exact claim/batch references. Verify existing artifacts in one transaction and build a combined report from approved snapshots. React owns selection only.
**Tech stack:** Existing Python XML/ZIP XLSX writer, React/TypeScript and Playwright.
**Spec:** ../specs/2026-11-19-reviewed-claims-export.md

## Constraints and review focus
No benchmark amounts, new dependencies or payment transitions. Test cross-batch totals, exact membership, duplicate/stale selections, artifact tampering, role rejection and selection across filters.

- [x] Add application tests for combined exports, subset membership and rejection cases; observe missing implementation failures.
- [x] Add workbook builder and validated export-selection endpoint, retaining existing individual downloads.
- [x] Add accessible Reviewed-list selection and download controls with count, busy/error states and select-all matching behavior.
- [x] Run export/review/HTTP regression tests, TypeScript build and browser coverage for combined download and selection.

## Verification

46 Python review/export/HTTP tests passed. TypeScript/Vite PoC build passed. Two browser tests passed, including 24-claim selection across pages and filters, retry after rejection, returned-claim exclusion and individual-download regression. Local app restarted on port 8880 with existing state and configuration.
