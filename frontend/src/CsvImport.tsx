import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';

type RowResult = {
  record: number; line: number; row: number; status: 'success' | 'failed' | 'unknown' | 'not_processed';
  word_id?: number; error?: {code: string; message: string; fields?: Record<string, string>};
};
type ImportResult = {
  summary: {total: number; succeeded: number; failed: number; unknown: number;
    not_processed: number; skipped_blank_rows: number};
  results: RowResult[];
};
const fieldLabels: Record<string, string> = {term: '日文詞彙', reading: '完整讀音', meaning: '中文意思',
  part_of_speech: '詞性', example: '例句', notes: '個人筆記', tags: '標籤', jlpt_level: 'JLPT', source: '來源'};
const statusLabels = {success: '成功', failed: '失敗', unknown: '結果未知', not_processed: '未處理'};

export default function CsvImport({onClose, onRefresh, onUnauthorized}: {
  onClose: () => void; onRefresh: () => void; onUnauthorized: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const alive = useRef(true);
  const submitting = useRef(false);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [result, setResult] = useState<ImportResult | null>(null);
  const [onlyFailures, setOnlyFailures] = useState(false);

  useEffect(() => {
    alive.current = true;
    const opener = document.activeElement as HTMLElement | null;
    const panel = dialog.current;
    const overflow = document.body.style.overflow;
    panel?.showModal();
    document.body.style.overflow = 'hidden';
    return () => {
      alive.current = false; panel?.close(); document.body.style.overflow = overflow; opener?.focus();
    };
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current) return;
    if (!file) { setMessage('請先選擇 CSV 檔案。'); return; }
    if (file.size > 1024 * 1024) { setMessage('CSV 檔案最多 1 MiB。'); return; }
    submitting.current = true; setBusy(true); setMessage(''); setResult(null);
    let uploaded = false;
    try {
      const token = await fetch('/api/auth/csrf', {credentials: 'same-origin', signal: AbortSignal.timeout(8000)});
      if (!token.ok) throw new Error('目前無法驗證請求，尚未上傳，請稍後再試。');
      const csrf = (await token.json()).csrf_token;
      if (!alive.current) return;
      const data = new FormData(); data.append('file', file);
      uploaded = true;
      const response = await fetch('/api/words/import', {method: 'POST', credentials: 'same-origin',
        headers: {'X-CSRFToken': csrf}, body: data, signal: AbortSignal.timeout(60000)});
      if (!alive.current) return;
      if (response.status === 401) { onUnauthorized(); return; }
      const body = await response.json();
      if (body.summary && Array.isArray(body.results)) {
        setResult(body); setOnlyFailures(false);
        if (body.summary.succeeded > 0 || body.summary.unknown > 0) onRefresh();
      }
      if (!response.ok) setMessage(body.error?.message ?? (response.status === 413
        ? '檔案或請求超過大小限制，請縮小 CSV 後重試。' : '匯入失敗，請檢查檔案。'));
    } catch (error) {
      if (alive.current) {
        setMessage(uploaded ? '連線中斷或逾時；部分資料可能已寫入，請查看列表後再重試。不會自動重送。'
          : error instanceof Error ? error.message : '目前無法連線，尚未上傳。');
        if (uploaded) onRefresh();
      }
    } finally {
      submitting.current = false;
      if (alive.current) setBusy(false);
    }
  }

  return <dialog ref={dialog} className="word-drawer import-drawer" aria-labelledby="import-title"
    onCancel={event => {event.preventDefault(); if (!busy) onClose();}}>
    <header className="drawer-header"><h2 id="import-title">匯入 CSV</h2>
      <button type="button" className="secondary" disabled={busy} onClick={onClose}>關閉</button></header>
    <ul className="import-guidelines">
      <li>檔案格式：僅接受 CSV 檔</li>
      <li>檔案大小：最多 1 MiB</li>
      <li>資料筆數：最多 500 筆單字資料；空白列不計入</li>
      <li>編碼格式：請使用 UTF-8 編碼（可包含 BOM）</li>
    </ul>
    <a href="/words-example.csv" download>下載範例</a>
    <form onSubmit={submit}>
      <label htmlFor="csv-file">檔案上傳</label>
      <input id="csv-file" type="file" accept=".csv,text/csv" disabled={busy} aria-describedby="csv-tags-help"
        onChange={event => {setFile(event.target.files?.[0] ?? null); setResult(null); setMessage('');}} />
      <p id="csv-tags-help">標籤格式：多個標籤請以 <code className="separator-symbol">|</code> 分隔，例如：動詞<code className="separator-symbol">|</code>講義</p>
      <button type="submit" disabled={busy || !file}>{busy ? '匯入中…' : '開始匯入'}</button>
    </form>
    <p className="error" role="alert">{message}</p>
    {result && <div>
      <p role="status">成功 {result.summary.succeeded} 筆，失敗 {result.summary.failed} 筆，
        略過 {result.summary.skipped_blank_rows} 個空白記錄。
        {result.summary.unknown > 0 && ` 結果未知 ${result.summary.unknown} 筆。`}
        {result.summary.not_processed > 0 && ` 未處理 ${result.summary.not_processed} 筆。`}</p>
      <label className="import-filter"><input type="checkbox" checked={onlyFailures}
        onChange={event => setOnlyFailures(event.target.checked)} />只看失敗或未完成</label>
      <ul className="import-results">{result.results.filter(row => !onlyFailures || row.status !== 'success').map(row => <li key={row.row}>
        <strong>第 {row.row} 列 · {statusLabels[row.status]}</strong>
        {row.error && <p className="error">{row.error.message}</p>}
        {row.error?.fields && <ul>{Object.entries(row.error.fields).map(([field, error]) =>
          <li className="error" key={field}>{fieldLabels[field] ?? field}：{error}</li>)}</ul>}
      </li>)}</ul>
      <p>結果只保留在此畫面；合法列會儲存，失敗列不影響其他列，修正失敗列後可重新上傳</p>
    </div>}
  </dialog>;
}
