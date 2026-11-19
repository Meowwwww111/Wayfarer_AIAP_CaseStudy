import { useState } from 'react';
import { ArrowRight, BriefcaseBusiness, LockKeyhole, Wrench } from 'lucide-react';
import { api, safeError, setCsrf, type Session } from './api';
export function Auth({ session, setupToken, onAuthenticated }: { session: Session; setupToken: string; onAuthenticated: () => Promise<void> }) {
  const [username, setUsername] = useState(''); const [password, setPassword] = useState('');
  const [token, setToken] = useState(setupToken); const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  const [demoRole, setDemoRole] = useState<'finance' | 'engineer' | null>(null);
  const [accounts, setAccounts] = useState({ finance: { username: '', display_name: '', password: '' }, engineer: { username: '', display_name: '', password: '' } });
  const quickDemo = session.demo_login_available && !session.setup_required;
  async function quickSignIn(role: 'finance' | 'engineer') {
    if (busy) return;
    setBusy(true); setDemoRole(role); setError('');
    try {
      const result = await api.post<Session>('demo-login', { role });
      setCsrf(result.csrf_token); setPassword(''); await onAuthenticated();
    } catch (failure) { setError(safeError(failure)); }
    finally { setBusy(false); setDemoRole(null); }
  }
  async function submit(event: React.FormEvent) {
    event.preventDefault(); if (busy) return; setBusy(true); setError('');
    try {
      const result = await api.post<Partial<Session>>(session.setup_required ? 'setup' : 'login', session.setup_required ? { setup_token: token, finance: accounts.finance, engineer: accounts.engineer } : { username, password });
      if (result.csrf_token) setCsrf(result.csrf_token); setPassword(''); setToken(''); setAccounts(current => ({ finance: { ...current.finance, password: '' }, engineer: { ...current.engineer, password: '' } })); await onAuthenticated();
    } catch (failure) { setError(safeError(failure)); } finally { setBusy(false); }
  }
  return <main className="auth-view"><div className={`auth-card${session.setup_required ? ' auth-setup' : ''}`}><div className="auth-brand">wayfarer.</div><div className="auth-kicker"><LockKeyhole size={14} />{quickDemo ? 'Local demonstration' : 'Private local workspace'}</div><h1>{session.setup_required ? 'Set up your two accounts' : 'Sign in'}</h1><p className="muted">{session.setup_required ? 'Create one Finance officer account and one AI Engineer account using the protected one-time setup capability.' : quickDemo ? 'Choose a workspace for a quick demonstration.' : 'Use your assigned account. Finance decisions and engineering tools follow your server-owned role.'}</p>
    {quickDemo && <><div className="auth-demo-options" role="group" aria-label="Quick demonstration sign-in">
      <button className="button auth-demo-button" type="button" disabled={busy} onClick={() => quickSignIn('finance')}><BriefcaseBusiness size={20} aria-hidden="true" /><span><strong>{demoRole === 'finance' ? 'Opening…' : 'FO'}</strong><small>Finance officer</small></span><ArrowRight size={14} aria-hidden="true" /></button>
      <button className="button auth-demo-button" type="button" disabled={busy} onClick={() => quickSignIn('engineer')}><Wrench size={20} aria-hidden="true" /><span><strong>{demoRole === 'engineer' ? 'Opening…' : 'Engineer'}</strong><small>AI workspace</small></span><ArrowRight size={14} aria-hidden="true" /></button>
    </div><div className="auth-demo-divider"><span>or use your account</span></div></>}
    {error && <div className="poc-error" role="alert">{error}</div>}<form onSubmit={submit}>
    {session.setup_required ? <><label className="poc-field">Setup capability<input type="password" aria-label="Setup capability" autoComplete="off" value={token} onChange={event => setToken(event.target.value)} required disabled={busy} /></label><div className="setup-accounts">{(['finance', 'engineer'] as const).map(role => <fieldset key={role}><legend>{role === 'finance' ? 'Finance officer' : 'AI Engineer'}</legend>{(['username', 'display_name', 'password'] as const).map(field => <label className="poc-field" key={field}>{field === 'display_name' ? 'Display name' : field === 'username' ? 'Username' : 'Password'}<input aria-label={`${role === 'finance' ? 'Finance' : 'Engineer'} ${field.replace('_', ' ')}`} type={field === 'password' ? 'password' : 'text'} autoComplete={field === 'password' ? 'new-password' : 'off'} minLength={field === 'password' ? 12 : undefined} maxLength={field === 'password' ? 256 : 80} value={accounts[role][field]} onChange={event => setAccounts(current => ({ ...current, [role]: { ...current[role], [field]: event.target.value } }))} required disabled={busy} /></label>)}</fieldset>)}</div><p className="form-hint">Use distinct passwords of at least twelve characters.</p></> : <><label className="poc-field">Username<input aria-label="Username" autoComplete="username" value={username} onChange={event => setUsername(event.target.value)} required disabled={busy} /></label><label className="poc-field">Password<input aria-label="Password" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} required disabled={busy} /></label></>}
    <button className="button primary auth-submit" type="submit" disabled={busy}>{busy && !demoRole ? 'Connecting…' : session.setup_required ? 'Create accounts' : 'Sign in'}<ArrowRight size={15} /></button></form><p className="auth-footnote">{quickDemo ? 'Demo access · No payment execution' : 'Local accounts · No payment execution'}</p></div></main>;
}
