import { useEffect, useState } from 'react';

type Status = 'loading' | 'ok' | 'error';

export default function App() {
  const [status, setStatus] = useState<Status>('loading');
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 5000);
    setStatus('loading');

    async function checkHealth() {
      try {
        const response = await fetch('/api/health', { signal: controller.signal });
        if (!response.ok) throw new Error('Health check failed');
        const body: unknown = await response.json();
        if (typeof body !== 'object' || body === null || !('status' in body) || body.status !== 'ok') {
          throw new Error('Unexpected health response');
        }
        if (active) setStatus('ok');
      } catch {
        if (active) setStatus('error');
      } finally {
        window.clearTimeout(timeout);
      }
    }

    void checkHealth();
    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timeout);
    };
  }, [attempt]);

  return (
    <main>
      <p className="eyebrow">日文學習・個人單字整理</p>
      <h1>kotoba-review</h1>
      <p>把遇見的單字留下來，讓每一次複習都有方向。</p>
      <section aria-labelledby="environment-title">
        <h2 id="environment-title">開發環境</h2>
        <p role="status" aria-live="polite">
          {status === 'loading' && '正在確認後端連線…'}
          {status === 'ok' && '後端連線正常'}
          {status === 'error' && '目前無法連線後端，請確認服務後重試。'}
        </p>
        <button disabled={status === 'loading'} onClick={() => setAttempt((value) => value + 1)}>
          重新檢查
        </button>
      </section>
    </main>
  );
}
