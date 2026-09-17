import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import Words from './Words';
import Reviews from './Reviews';
import Progress from './Progress';

const currentPage = () => window.location.hash === '#progress' ? 'progress'
  : window.location.hash === '#reviews' ? 'reviews' : 'words';

type User = { id: number; email: string; timezone: string };
type Status = 'loading' | 'ok' | 'error';

async function api(path: string, options: RequestInit = {}) {
  const response = await fetch(path, {
    ...options, credentials: 'same-origin', signal: AbortSignal.timeout(8000),
  });
  if (response.status === 204) return { response, body: null };
  const body = await response.json();
  return { response, body };
}

export default function App() {
  const [page, setPage] = useState(currentPage);
  useEffect(() => {
    const navigate = () => { setPage(currentPage()); window.scrollTo(0, 0); };
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);

  const [status, setStatus] = useState<Status>('loading');
  const [attempt, setAttempt] = useState(0);
  const [user, setUser] = useState<User | null>(null);
  const [expiresAt, setExpiresAt] = useState<number | null>(null);
  const [checking, setChecking] = useState(true);
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [passwordConfirmation, setPasswordConfirmation] = useState('');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [messageIsError, setMessageIsError] = useState(false);

  useEffect(() => {
    let active = true;
    setStatus('loading');
    api('/api/health').then(({ response, body }) => {
      if (active) setStatus(response.ok && body.status === 'ok' ? 'ok' : 'error');
    }).catch(() => { if (active) setStatus('error'); });
    return () => { active = false; };
  }, [attempt]);

  useEffect(() => {
    if (busy) return;
    let active = true;
    async function refreshUser() {
      try {
        const { response, body } = await api('/api/me');
        if (!active) return;
        if (response.ok) { setUser(body.user); setExpiresAt(body.expires_at); }
        else if (response.status === 401) { setUser(null); setExpiresAt(null); }
        else throw new Error('unavailable');
      } catch {
        if (active) {
          setUser(null);
          setMessageIsError(true);
          setMessage('目前無法確認登入狀態，仍可瀏覽網站介紹。請稍後重試。');
        }
      } finally {
        if (active) setChecking(false);
      }
    }
    void refreshUser();
    window.addEventListener('focus', refreshUser);
    return () => { active = false; window.removeEventListener('focus', refreshUser); };
  }, [busy]);

  useEffect(() => {
    if (!user || expiresAt === null) return;
    const timeout = window.setTimeout(() => {
      setMessageIsError(true);
      setUser(null); setExpiresAt(null); setMessage('登入已到期，請重新登入。');
    }, Math.max(0, expiresAt * 1000 - Date.now()));
    return () => window.clearTimeout(timeout);
  }, [user, expiresAt]);

  async function submit(action: 'login' | 'register' | 'logout') {
    if (action === 'register' && (!passwordConfirmation || password !== passwordConfirmation)) {
      setMessageIsError(true);
      setMessage('兩次輸入的密碼必須相同，請重新確認。');
      return;
    }
    setBusy(true);
    setMessageIsError(false);
    setMessage('');
    try {
      // Obtain a token per submission, including after login/logout rotate the session.
      const token = await api('/api/auth/csrf');
      if (!token.response.ok) throw new Error('目前無法驗證請求，請稍後重試。');
      const { response, body } = await api(`/api/auth/${action}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token.body.csrf_token },
        body: JSON.stringify(action === 'logout' ? {} : action === 'register'
          ? { email, password, password_confirmation: passwordConfirmation } : { email, password }),
      });
      if (!response.ok) throw new Error(body?.error?.message ?? '操作失敗，請重試。');
      setPassword('');
      setPasswordConfirmation('');
      if (action === 'register') {
        setMode('login');
        setMessage('註冊成功，請登入。');
      } else {
        setUser(action === 'login' ? body.user : null);
        setExpiresAt(action === 'login' ? body.expires_at : null);
        setMessage(action === 'login' ? '' : '已登出。');
      }
    } catch (error) {
      setMessageIsError(true);
      setMessage(error instanceof Error && error.name === 'Error'
        ? error.message : '目前無法連線，請稍後重試。');
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submit(mode);
  }

  function unauthorized() {
    setUser(null); setExpiresAt(null); setMessageIsError(true); setMessage('登入已到期，請重新登入。');
  }

  return (<>
    {user && <header className="app-bar">
      <div className="app-bar-inner">
        <span className="app-brand">Kotoba Review</span>
        <nav aria-label="主要導覽">
          <a href="#words" aria-current={page === 'words' ? 'page' : undefined}>個人單字</a>
          <a href="#reviews" aria-current={page === 'reviews' ? 'page' : undefined}>複習</a>
          <a href="#progress" aria-current={page === 'progress' ? 'page' : undefined}>學習進度</a>
        </nav>
        <div className="bar-account"><span title={user.email}>{user.email}</span>
          <button disabled={busy} onClick={() => void submit('logout')}>登出</button></div>
      </div>
    </header>}
    <main className={user ? 'signed-in' : undefined}>
      {!user && <>
      <p className="eyebrow">日文學習・個人單字整理</p>
      <h1>kotoba-review</h1>
      <p>把遇見的單字留下來，讓每一次複習都有方向。</p>
      <p>登入後可以整理自己的單字、完整讀音與筆記，透過 CSV 批次匯入，並複習已到期的單字。</p>
      </>}
      {!user && <section aria-labelledby="account-title">
        <h2 id="account-title">{mode === 'login' ? '登入' : '註冊'}</h2>
        {checking ? <p>正在確認登入狀態…</p> : <>
          <form onSubmit={onSubmit} noValidate>
            <label htmlFor="email">Email</label>
            <input id="email" name="email" type="email" autoComplete="username"
              value={email} onChange={(event) => setEmail(event.target.value)} disabled={busy} />
            <label htmlFor="password">密碼</label>
            <input id="password" name="password" type="password"
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
              aria-describedby="password-help" value={password}
              onChange={(event) => setPassword(event.target.value)} disabled={busy} />
            <p id="password-help" className="hint">12–32 個字元，只能使用英文字母與 0–9 阿拉伯數字，區分大小寫。</p>
            {mode === 'register' && <>
              <label htmlFor="password-confirmation">再次輸入密碼</label>
              <input id="password-confirmation" name="password_confirmation" type="password"
                autoComplete="new-password" aria-describedby="account-message"
                value={passwordConfirmation} disabled={busy}
                onChange={(event) => setPasswordConfirmation(event.target.value)} />
            </>}
            <button disabled={busy} type="submit">{busy ? '處理中…' : mode === 'login' ? '登入' : '建立帳號'}</button>
          </form>
          <button className="secondary" disabled={busy} onClick={() => {
            setMode(mode === 'login' ? 'register' : 'login'); setPassword('');
            setPasswordConfirmation(''); setMessage(''); setMessageIsError(false);
          }}>{mode === 'login' ? '還沒有帳號？註冊' : '已有帳號？登入'}</button>
        </>}
      </section>}
        <p id="account-message" role="status" aria-live="polite"
          className={messageIsError ? 'error' : undefined}>{message}</p>
      {user && !busy && (page === 'words'
        ? <Words key={user.id} onUnauthorized={unauthorized} />
        : page === 'reviews' ? <Reviews key={user.id} onUnauthorized={unauthorized} />
        : <Progress key={user.id} onUnauthorized={unauthorized} />)}
      {!user && <section aria-labelledby="environment-title">
        <h2 id="environment-title">開發環境</h2>
        <p role="status" aria-live="polite">
          {status === 'loading' && '正在確認後端連線…'}
          {status === 'ok' && '後端連線正常'}
          {status === 'error' && '目前無法連線後端，請確認服務後重試。'}
        </p>
        <button disabled={status === 'loading'} onClick={() => setAttempt((value) => value + 1)}>重新檢查</button>
      </section>}
    </main></>
  );
}
