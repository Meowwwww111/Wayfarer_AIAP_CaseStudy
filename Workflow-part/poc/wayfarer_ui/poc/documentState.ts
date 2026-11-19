import type { DocumentPosition, DocumentWorkspaceState } from './contracts';

export const DOCUMENT_CACHE_BYTE_BUDGET = 10_000;
export const DOCUMENT_CACHE_ENTRY_LIMIT = 20;
const record = (value: unknown): Record<string, unknown> => value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};
const identifier = (value: unknown) => typeof value === 'string' && value.length <= 256 ? value : undefined;

function readingState(value: unknown): DocumentWorkspaceState {
  const source = record(value);
  const selectedId = identifier(source.selectedId);
  const compareId = identifier(source.compareId);
  const positions = Object.entries(record(source.documents)).filter(([key]) => key.length <= 256);
  // Keep the selected sources even if a future manifest contains many files.
  const preferred = positions.filter(([key]) => selectedId && key.startsWith(`${selectedId}:`) || compareId && key.startsWith(`${compareId}:`));
  const retained = [...positions.filter(([key]) => !preferred.some(([preferredKey]) => preferredKey === key)).slice(-22), ...preferred].slice(-24);
  const documents: Record<string, DocumentPosition> = {};
  for (const [key, raw] of retained) {
    const position = record(raw);
    if (typeof position.zoom !== 'number' || !Number.isFinite(position.zoom) || typeof position.scrollTop !== 'number' || !Number.isFinite(position.scrollTop)) continue;
    documents[key] = { zoom: position.zoom, scrollTop: Math.max(0, position.scrollTop), ...(typeof position.scrollLeft === 'number' && Number.isFinite(position.scrollLeft) ? { scrollLeft: Math.max(0, position.scrollLeft) } : {}), ...(typeof position.fit === 'boolean' ? { fit: position.fit } : {}) };
  }
  return { ...(selectedId !== undefined ? { selectedId } : {}), ...(compareId !== undefined ? { compareId } : {}), ...(typeof source.comparison === 'boolean' ? { comparison: source.comparison } : {}), ...(Object.keys(documents).length ? { documents } : {}) };
}

/** Oldest-first pruning leaves room inside the server's 16 KiB preference limit. */
export function trimDocumentCache(cache: unknown, currentKey: string, currentState: DocumentWorkspaceState): Record<string, DocumentWorkspaceState> {
  const entries: [string, DocumentWorkspaceState][] = Object.entries(record(cache))
    .filter(([key]) => key !== currentKey && key.length <= 256)
    .map(([key, value]) => [key, readingState(value)]);
  entries.push([currentKey, readingState(currentState)]);
  const encoder = new TextEncoder();
  while (entries.length > 1 && (entries.length > DOCUMENT_CACHE_ENTRY_LIMIT || encoder.encode(JSON.stringify(Object.fromEntries(entries))).byteLength > DOCUMENT_CACHE_BYTE_BUDGET)) entries.shift();
  return Object.fromEntries(entries);
}
