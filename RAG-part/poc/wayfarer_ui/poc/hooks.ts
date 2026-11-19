import { useCallback, useEffect, useRef, useState } from 'react';
import { aborted, api, ApiError, object, operationKey, safeError, type AppUser, type JsonObject } from './api';

export function authFailure(error: unknown) { if (error instanceof ApiError && error.status === 401) window.dispatchEvent(new Event('poc-session-expired')); }
export function useResource<T>(route: string, args: Record<string, string | number | boolean | null | undefined>, enabled = true, refresh = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const key = JSON.stringify(args);
  const previous = useRef('');
  useEffect(() => {
    if (!enabled) { setData(null); setError(''); setLoading(false); return; }
    const controller = new AbortController(); if (previous.current !== route + key) setData(null); previous.current = route + key; setLoading(true); setError('');
    api.get<T>(route, JSON.parse(key), controller.signal).then(result => { if (!controller.signal.aborted) setData(result); }).catch(failure => { if (!controller.signal.aborted && !aborted(failure)) { setError(safeError(failure)); authFailure(failure); } }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [route, key, enabled, refresh]);
  return { data, error, loading, setData };
}
export interface Preferences { version: number; value: JsonObject }
export function usePreferences(user: AppUser) {
  const [value, setValue] = useState<JsonObject>({});
  const [loaded, setLoaded] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const valueRef = useRef<JsonObject>({});
  const versionRef = useRef(1);
  const dirty = useRef(false);
  const active = useRef(true);
  const inFlight = useRef<Promise<boolean> | null>(null);
  const retry = useRef<{ body: JsonObject; snapshot: JsonObject } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    active.current = true; const controller = new AbortController();
    api.get<Preferences>('preferences', {}, controller.signal).then(result => { if (controller.signal.aborted) return; valueRef.current = object(result.value); versionRef.current = result.version; setValue(valueRef.current); setLoaded(true); }).catch(failure => { if (!controller.signal.aborted) { setError(safeError(failure)); authFailure(failure); } });
    return () => { active.current = false; controller.abort(); if (timer.current) clearTimeout(timer.current); };
  }, [user.actor_id]);
  const save = useCallback(async (): Promise<boolean> => {
    if (timer.current) { clearTimeout(timer.current); timer.current = null; }
    if (inFlight.current) { const success = await inFlight.current; return success ? save() : false; }
    if (!dirty.current) return true;
    const snapshot = retry.current?.snapshot || valueRef.current; const body = retry.current?.body || { expected_version: versionRef.current, value: snapshot, operation_key: operationKey() }; const recovering = !!retry.current; dirty.current = false; setSaving(true); setError('');
    const promise = (async () => {
      if (recovering) {
        try { const receipt = await api.get<JsonObject>('operation', { operation_key: String(body.operation_key) }); if (receipt.status === 'Complete') return object(receipt.result) as unknown as Preferences; if (receipt.status !== 'Failed') throw new ApiError('OUTCOME_UNKNOWN'); throw new ApiError('REQUEST_REJECTED'); }
        catch (failure) { if (!(failure instanceof ApiError && failure.code === 'OPERATION_NOT_FOUND')) throw failure; }
      }
      return api.post<Preferences>('preferences', body);
    })().then(result => { versionRef.current = result.version; retry.current = null; if (valueRef.current !== snapshot) dirty.current = true; return true; }).catch(failure => { dirty.current = true; if (failure instanceof ApiError && (failure.uncertain || failure.code === 'OUTCOME_UNKNOWN')) retry.current = { body, snapshot }; else retry.current = null; if (active.current) { setError(safeError(failure)); authFailure(failure); } return false; });
    inFlight.current = promise; const success = await promise; if (inFlight.current === promise) inFlight.current = null; if (active.current) setSaving(false); return success && dirty.current ? save() : success;
  }, []);
  const replace = useCallback((next: JsonObject) => { valueRef.current = next; setValue(next); dirty.current = true; if (timer.current) clearTimeout(timer.current); timer.current = setTimeout(() => { void save(); }, 800); }, [save]);
  const update = useCallback((key: string, next: unknown) => replace({ ...valueRef.current, [key]: next }), [replace]);
  const merge = useCallback((key: string, patch: JsonObject) => update(key, { ...object(valueRef.current[key]), ...patch }), [update]);
  const commit = useCallback(async (key: string, patch: JsonObject) => { merge(key, patch); return save(); }, [merge, save]);
  const reload = useCallback(async () => { try { const response = await api.get<Preferences>('preferences'); versionRef.current = response.version; valueRef.current = object(response.value); dirty.current = false; retry.current = null; setValue(valueRef.current); setError(''); } catch (failure) { setError(safeError(failure)); authFailure(failure); } }, []);
  return { value, valueRef, loaded, saving, error, update, merge, commit, save, reload };
}
export type PreferencesController = ReturnType<typeof usePreferences>;
interface DraftResponse { version: number; value: JsonObject; revision_token?: string | null }
export function useDraft(kind: 'flag' | 'resolution' | 'review_note', scope: string, revisionToken?: string, enabled = true) {
  const [value, setValue] = useState<JsonObject>({});
  const [version, setVersion] = useState(1);
  const [status, setStatus] = useState<'loading' | 'saved' | 'unsaved' | 'saving' | 'error'>('loading');
  const [error, setError] = useState('');
  const [savedConflict, setSavedConflict] = useState<JsonObject | null>(null);
  const latest = useRef<JsonObject>({}); const versionRef = useRef(1); const dirty = useRef(false); const busy = useRef(false); const generation = useRef(0); const ready = useRef(false);
  const retry = useRef<{ body: JsonObject; snapshot: JsonObject } | null>(null);
  const identity = `${kind}:${scope}:${revisionToken || ''}:${enabled}`;
  useEffect(() => {
    const controller = new AbortController(); generation.current += 1; retry.current = null; ready.current = false; dirty.current = false; latest.current = {}; versionRef.current = 1; setValue({}); setVersion(1); setStatus('loading'); setError(''); setSavedConflict(null);
    if (!enabled) return () => controller.abort();
    api.get<DraftResponse>('draft', { kind, scope }, controller.signal).then(result => { if (controller.signal.aborted) return; if (!dirty.current) latest.current = object(result.value); ready.current = true; versionRef.current = result.version; setValue(latest.current); setVersion(result.version); setStatus(dirty.current ? 'unsaved' : 'saved'); if (result.revision_token && revisionToken && result.revision_token !== revisionToken) setError('This saved note refers to an earlier revision. Review it against the current sources.'); }).catch(failure => { if (!controller.signal.aborted) { setStatus('error'); setError(safeError(failure)); authFailure(failure); } });
    return () => controller.abort();
  }, [identity]);
  const update = (patch: JsonObject) => { latest.current = { ...latest.current, ...patch }; setValue(latest.current); dirty.current = true; setStatus('unsaved'); };
  const save = useCallback(async () => {
    if (busy.current || !dirty.current) return !dirty.current;
    if (!ready.current) return false;
    const currentGeneration = generation.current;
    busy.current = true; setStatus('saving'); const snapshot = retry.current?.snapshot || latest.current; const body = retry.current?.body || { kind, scope, expected_version: versionRef.current, value: snapshot, ...(revisionToken ? { revision_token: revisionToken } : {}), operation_key: operationKey() }; const recovering = !!retry.current; setError('');
    try { let result: DraftResponse | null = null; if (recovering) { try { const receipt = await api.get<JsonObject>('operation', { operation_key: String(body.operation_key) }); if (receipt.status === 'Complete') result = object(receipt.result) as unknown as DraftResponse; else throw new ApiError('OUTCOME_UNKNOWN'); } catch (failure) { if (!(failure instanceof ApiError && failure.code === 'OPERATION_NOT_FOUND')) throw failure; } } if (!result) result = await api.post<DraftResponse>('draft', body); if (generation.current !== currentGeneration) return true; retry.current = null; versionRef.current = result.version; setVersion(result.version); dirty.current = latest.current !== snapshot; setStatus(dirty.current ? 'unsaved' : 'saved'); return true; }
    catch (failure) { if (generation.current === currentGeneration) { if (failure instanceof ApiError && (failure.uncertain || failure.code === 'OUTCOME_UNKNOWN')) retry.current = { body, snapshot }; else retry.current = null; setStatus('error'); setError(safeError(failure)); authFailure(failure); } return false; }
    finally { busy.current = false; }
  }, [identity]);
  useEffect(() => { if (status !== 'unsaved') return; const timer = setTimeout(() => { void save(); }, 900); return () => clearTimeout(timer); }, [value, status, save]);
  const inspectSaved = async () => { try { const response = await api.get<DraftResponse>('draft', { kind, scope }); setSavedConflict(object(response.value)); } catch (failure) { setError(safeError(failure)); } };
  const useSaved = async () => { try { const response = await api.get<DraftResponse>('draft', { kind, scope }); latest.current = object(response.value); versionRef.current = response.version; dirty.current = false; retry.current = null; setValue(latest.current); setVersion(response.version); setSavedConflict(null); setError(''); setStatus('saved'); } catch (failure) { setError(safeError(failure)); } };
  const replaceSaved = async () => { try { const response = await api.get<DraftResponse>('draft', { kind, scope }); versionRef.current = response.version; retry.current = null; dirty.current = true; setSavedConflict(null); return await save(); } catch (failure) { setError(safeError(failure)); return false; } };
  return { value, version, status, error, update, save, savedConflict, inspectSaved, useSaved, replaceSaved };
}
export type Command = <T = JsonObject>(route: string, body: JsonObject) => Promise<T>;
