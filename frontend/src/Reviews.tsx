import { useEffect, useRef, useState } from 'react';

type Card = {id: number; term: string; reading: string | null; meaning: string; reading_eligible: boolean; review_token: string};
const ratings = [
  {label: '都想不起來', meaning: false, reading: false},
  {label: '只記得意思', meaning: true, reading: false},
  {label: '只記得讀音', meaning: false, reading: true},
  {label: '意思和讀音都記得', meaning: true, reading: true},
  {label: '想不起意思', meaning: false, reading: null},
  {label: '記得意思', meaning: true, reading: null},
] as const;

export default function Reviews({onUnauthorized}: {onUnauthorized: () => void}) {
  const [started, setStarted] = useState(false);
  const [cards, setCards] = useState<Card[]>([]);
  const [index, setIndex] = useState(0);
  const [revealed, setRevealed] = useState(false);
  const [counts, setCounts] = useState<number[]>(ratings.map(() => 0));
  const [remaining, setRemaining] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const [error, setError] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const submitting = useRef(false);
  const alive = useRef(true);
  const unauthorized = useRef(onUnauthorized);
  unauthorized.current = onUnauthorized;
  const card = cards[index];
  const completed = counts.reduce((sum, count) => sum + count, 0);

  useEffect(() => {
    alive.current = true;
    void load(false);
    return () => {
      alive.current = false;
    };
  }, []);

  useEffect(() => { if (!loading) heading.current?.focus(); }, [index, revealed, loading]);

  async function request(path: string, options: RequestInit = {}) {
    const response = await fetch(path, {...options, credentials: 'same-origin', signal: AbortSignal.timeout(8000)});
    if (!alive.current) throw new Error('請求已取消。');
    if (response.status === 401) unauthorized.current();
    const body = await response.json();
    if (!response.ok) throw Object.assign(new Error(body.error?.message ?? '操作失敗，請重新載入。'), {code: body.error?.code});
    return body;
  }

  async function load(start = true) {
    setLoading(true); setError('');
    try {
      const body = await request('/api/reviews/due');
      if (!alive.current) return;
      setStarted(start); setCards(start ? body.words : []); setIndex(0); setRemaining(body.total_due);
      setCounts(ratings.map(() => 0)); setRevealed(false); setBlocked(false);
    } catch (cause) {
      if (alive.current) { setBlocked(true); setError(cause instanceof Error ? cause.message : '連線失敗。'); }
    } finally { if (alive.current) setLoading(false); }
  }

  async function refreshRemaining() {
    setRemaining(null);
    try {
      const body = await request('/api/reviews/due');
      if (alive.current) setRemaining(body.total_due);
    } catch {
      if (alive.current) setError('本輪已儲存，目前無法取得剩餘數量，請重新查詢。');
    }
  }

  async function submit(ratingIndex: number) {
    if (!card || !revealed || blocked || submitting.current) return;
    submitting.current = true; setBusy(true); setError('');
    try {
      const token = await request('/api/auth/csrf');
      const rating = ratings[ratingIndex];
      await request(`/api/reviews/${card.id}`, {method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-CSRFToken': token.csrf_token},
        body: JSON.stringify({review_token: card.review_token,
          meaning_recalled: rating.meaning, reading_recalled: rating.reading})});
      if (!alive.current) return;
      setCounts(previous => previous.map((count, i) => count + Number(i === ratingIndex)));
      setRevealed(false); setIndex(index + 1);
      if (index + 1 === cards.length) await refreshRemaining();
    } catch (cause) {
      if (alive.current) {
        setBlocked(true);
        setError(cause instanceof Error && 'code' in cause && cause.code === 'review_stale'
          ? '這張卡片已更新或不再待複習，請重新載入待複習單字。'
          : `${cause instanceof Error ? cause.message : '連線失敗。'} 請重新載入開始新一輪；已儲存的結果會保留。若連線中斷，最後一次自評可能已儲存。`);
      }
    } finally { submitting.current = false; if (alive.current) setBusy(false); }
  }

  return <section className="review-page" aria-label="單字複習">
    {!started && <header className="page-intro">
      <h2>先回想，再看答案</h2>
      <p>每張單字卡只會顯示日文詞彙。請先在心中回想完整讀音與中文意思，再翻面確認。</p>
      <ol className="intro-items review-steps">{['看日文詞彙', '回想讀音與意思', '翻面後自評'].map((step, i) =>
        <li key={step}><span aria-hidden="true">{i + 1}</span>{step}</li>)}</ol>
    </header>}
    {started && <header className="review-toolbar">
      <div className="review-progress">
        <span aria-label={`目前第 ${Math.min(index + 1, cards.length)} 筆，共 ${cards.length} 筆`}>{Math.min(index + 1, cards.length)} / {cards.length}</span>
        <progress value={completed} max={cards.length || 1} aria-label="本輪已完成進度" />
      </div>
      <button className="secondary" disabled={busy || loading} onClick={() => void load(false)}>結束複習</button>
    </header>}
    <p className="error" role="alert">{error}</p>
    {loading ? <p role="status">載入中…</p> : !started ? <div className="review-start">
      <h3>今日待複習</h3>
      <p className="review-due-count" role="status">{remaining === null ? '暫時無法取得待複習數量。' : <><strong>{remaining}</strong> 個單字</>}</p>
      {remaining === 0 ? <p>目前沒有待複習單字。新增單字後即可開始複習。</p>
        : remaining !== null && <p>本輪最多複習 20 筆</p>}
      <div className="review-start-actions">
        {remaining !== null && remaining > 0 && <button disabled={blocked} onClick={() => void load()}>開始複習</button>}
        <button className="secondary" onClick={() => void load(false)}>重新整理</button>
      </div>
    </div> : card ? <>
      <div className="review-perspective">
        <div key={card.review_token} className={`review-card${revealed ? ' is-revealed' : ''}`}>
          <div className="review-face review-front" aria-hidden={revealed}>
            {!revealed && <>
              <div className="review-content">
                <h3 ref={heading} tabIndex={-1}>{card.term}</h3>
              </div>
              <footer className="review-footer"><button disabled={blocked} onClick={() => setRevealed(true)}>顯示答案 →</button></footer>
            </>}
          </div>
          <div className="review-face review-back" aria-hidden={!revealed}>
            {revealed && <>
              <div className="review-content">
              <h3 ref={heading} tabIndex={-1}>{card.term}</h3>
              <dl className="review-answer">
                {card.reading && <><dt>完整讀音</dt><dd>{card.reading}</dd></>}
                <dt>中文意思</dt><dd>{card.meaning}</dd>
              </dl>
              </div>
              <footer className="review-footer"><div className="review-ratings" aria-label="選擇這次的回想情況">{ratings.map((rating, i) =>
                (card.reading_eligible ? rating.reading !== null : rating.reading === null) &&
                <button className="secondary" key={rating.label} disabled={busy || blocked} onClick={() => void submit(i)}>{rating.label}</button>)}</div></footer>
            </>}
          </div>
        </div>
      </div>
    </> : !blocked && <>
      <h3 ref={heading} tabIndex={-1}>{completed ? '本輪複習完成' : '目前沒有待複習單字'}</h3>
      <p role="status">本輪完成 {completed} 筆。</p>
      {completed > 0 && <ul>{ratings.map((rating, i) => <li key={rating.label}>{rating.label}：{counts[i]} 筆</li>)}</ul>}
      {remaining === null ? <button disabled={busy} onClick={() => {setError(''); void refreshRemaining();}}>重新查詢剩餘數量</button>
        : <><p>剩餘 {remaining} 筆待複習單字。</p>{remaining > 0 && <button disabled={busy} onClick={() => void load()}>繼續複習</button>}</>}
    </>}
    {blocked && !loading && started && <div className="review-recovery"><button disabled={busy} onClick={() => void load(started)}>重新載入待複習單字</button></div>}
  </section>;
}
