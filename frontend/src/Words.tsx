import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import CsvImport from './CsvImport';

type Draft = { term: string; reading: string; meaning: string; part_of_speech: string;
  example: string; notes: string; source: string; jlpt_level: string; tags: string[] };
type Word = Omit<Draft, 'reading' | 'part_of_speech' | 'example' | 'notes' | 'source' | 'jlpt_level'> & {
  id: number; reading: string | null; part_of_speech: string | null; example: string | null;
  notes: string | null; source: string | null; jlpt_level: string | null;
  created_at: string; updated_at: string; archived_at: string | null };
const empty: Draft = {term: '', reading: '', meaning: '', part_of_speech: '', example: '',
  notes: '', source: '', jlpt_level: '', tags: []};
const labels = {term: '日文詞彙', reading: '完整讀音', meaning: '中文意思',
  part_of_speech: '詞性', example: '例句', notes: '個人筆記', source: '來源'};

export default function Words({onUnauthorized}: {onUnauthorized: () => void}) {
  const [rows, setRows] = useState<Word[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [archived, setArchived] = useState(false);
  const [search, setSearch] = useState('');
  const [q, setQ] = useState('');
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [fields, setFields] = useState<Record<string, string>>({});
  const [selected, setSelected] = useState<Word | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Draft>(empty);
  const [tags, setTags] = useState<string[]>([]);
  const [newTag, setNewTag] = useState('');
  const [tagFocused, setTagFocused] = useState(false);
  const [success, setSuccess] = useState('');
  const [importOpen, setImportOpen] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const editorOpener = useRef<HTMLElement | null>(null);
  const initialDraft = useRef('');
  const tagInput = useRef<HTMLInputElement>(null);
  const drawerOpen = editing || selected !== null;
  useEffect(() => {
    if (!drawerOpen) return;
    const previousFocus = editorOpener.current;
    const panel = dialog.current;
    panel?.showModal();
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      panel?.close();
      document.body.style.overflow = overflow;
      previousFocus?.focus();
    };
  }, [drawerOpen]);
  const alive = useRef(true);
  const unauthorized = useRef(onUnauthorized);
  unauthorized.current = onUnauthorized;
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  async function request(path: string, method = 'GET', data?: unknown) {
    const headers: Record<string, string> = {};
    if (method !== 'GET') {
      const tokenResponse = await fetch('/api/auth/csrf', {credentials: 'same-origin', signal: AbortSignal.timeout(8000)});
      if (!tokenResponse.ok) throw new Error('無法取得驗證碼，請重試。');
      headers['X-CSRFToken'] = (await tokenResponse.json()).csrf_token;
      headers['Content-Type'] = 'application/json';
    }
    const response = await fetch(path, {method, headers, credentials: 'same-origin',
      body: data === undefined ? undefined : JSON.stringify(data), signal: AbortSignal.timeout(8000)});
    if (!alive.current) throw new Error('請求已取消。');
    if (response.status === 401) unauthorized.current();
    const body = await response.json();
    if (!response.ok) {
      if (alive.current && method !== 'GET') setFields(body.error?.fields ?? {});
      throw new Error(response.status === 413 ? '內容超過 16 KiB，請縮短輸入。' : body.error?.message ?? '操作失敗。');
    }
    return body;
  }

  useEffect(() => {
    let active = true;
    setLoading(true); setMessage(''); setRows([]);
    const query = new URLSearchParams({q, page: String(page), archived: String(archived)});
    Promise.all([request(`/api/words?${query}`), request('/api/words/tags')]).then(([list, existing]) => {
      if (active) { setRows(list.words); setTotal(list.total); setTags(existing.tags); }
    }).catch((error: Error) => { if (active) setMessage(error.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [q, page, archived, revision]);

  async function show(id: number) {
    editorOpener.current = document.activeElement as HTMLElement | null;
    setBusy(true); setMessage(''); setFields({});
    try { const body = await request(`/api/words/${id}`); setSelected(body.word); setEditing(false); }
    catch (error) { setMessage(error instanceof Error ? error.message : '連線失敗。'); }
    finally { setBusy(false); }
  }

  function startEdit(word: Word | null) {
    if (!drawerOpen) editorOpener.current = document.activeElement as HTMLElement | null;
    setSelected(word); setEditing(true); setFields({}); setMessage(''); setNewTag(''); setSuccess(''); setTagFocused(false);
    const next = word ? {...empty, ...word, reading: word.reading ?? '', part_of_speech: word.part_of_speech ?? '',
      example: word.example ?? '', notes: word.notes ?? '', source: word.source ?? '', jlpt_level: word.jlpt_level ?? ''} : {...empty, tags: []};
    setDraft(next); initialDraft.current = JSON.stringify(next);
  }

  function closeEditor() {
    if (busy) return false;
    if (editing && (JSON.stringify(draft) !== initialDraft.current || newTag.length > 0)
      && !window.confirm('有尚未儲存的內容，確定放棄並關閉？')) return false;
    setEditing(false); setMessage(''); setFields({});
    return true;
  }

  function closeDrawer() {
    if (editing && !closeEditor()) return;
    if (!busy) { setSelected(null); setMessage(''); }
  }

  function addTag(value: string) {
    const tag = value.trim().normalize('NFC');
    if (tag.includes('|')) { setFields({...fields, tags: '單一標籤不可包含 |。'}); return false; }
    if (!tag || Array.from(tag).length > 20 || /[\p{C}\r\n\u2028\u2029]/u.test(tag)) {
      setFields({...fields, tags: '標籤需為 1–20 字元，不可包含換行或控制字元。'}); return false;
    }
    if (!draft.tags.includes(tag) && draft.tags.length >= 10) { setFields({...fields, tags: '最多 10 個標籤。'}); return false; }
    setDraft({...draft, tags: [...new Set([...draft.tags, tag])]}); setNewTag(''); setFields({...fields, tags: ''});
    tagInput.current?.focus(); return true;
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (newTag.trim()) { setFields({...fields, tags: '請按 Enter 或逗號確認標籤，再儲存。'}); return; }
    setBusy(true); setMessage(''); setFields({});
    // Send only editable fields, never the selected resource's metadata.
    const body = Object.fromEntries(Object.keys(empty).map(key => [key, draft[key as keyof Draft]]));
    try {
      const result = await request(selected ? `/api/words/${selected.id}` : '/api/words', selected ? 'PATCH' : 'POST', body);
      const creating = selected === null;
      setSelected(creating ? null : result.word); setEditing(false); setPage(1);
      if (creating) { setArchived(false); setSearch(''); setQ(''); }
      setSuccess(creating ? '單字已新增。' : '單字已更新。'); setRevision(value => value + 1);
    } catch (error) { setMessage(error instanceof Error ? error.message : '連線失敗。'); }
    finally { setBusy(false); }
  }

  async function archive() {
    if (!selected || !window.confirm('確定封存這筆單字？資料會保留，本階段不提供還原。')) return;
    setBusy(true); setMessage('');
    try {
      const result = await request(`/api/words/${selected.id}/archive`, 'POST', {});
      setSelected(result.word); setPage(1); setRevision(value => value + 1);
    } catch (error) { setMessage(error instanceof Error ? error.message : '連線失敗。'); }
    finally { setBusy(false); }
  }

  return <section className="words-workspace" aria-labelledby="words-title">
    <header className="page-intro">
      <h2 id="words-title">把遇到的單字集中整理</h2>
      <p>記錄散落在講義、考題與日常中的詞彙，透過讀音、意思與標籤快速查找，並安排複習。</p>
      <ol className="intro-items review-steps">{['記錄詞彙', '快速查找', '安排複習'].map((item, index) =>
        <li key={item}><span aria-hidden="true">{index + 1}</span>{item}</li>)}</ol>
    </header>
    <div className="words-panel">
    <div className="words-primary-actions">
    <button disabled={busy} onClick={() => startEdit(null)}>新增單字</button>
    <button className="secondary import-button" disabled={busy} onClick={() => setImportOpen(true)}>匯入 CSV</button>
    </div>
    {importOpen && <CsvImport onClose={() => setImportOpen(false)} onUnauthorized={() => unauthorized.current()}
      onRefresh={() => {
        setRows([]); setLoading(true); setArchived(false); setSearch(''); setQ(''); setPage(1); setSelected(null);
        setRevision(value => value + 1);
      }} />}
    <form className="word-toolbar" onSubmit={event => {event.preventDefault(); setSuccess(''); setPage(1); setQ(search); setRevision(value => value + 1);}}>
      <div className="word-search-field"><label htmlFor="word-search">搜尋詞彙、讀音或中文意思</label>
      <input id="word-search" value={search} onChange={event => setSearch(event.target.value)} /></div>
      <button disabled={busy} type="submit">搜尋</button>
      <button type="button" className="secondary" disabled={busy} onClick={() => {
        setRows([]); setLoading(true); setArchived(!archived); setPage(1); setSelected(null); setSuccess('');
      }}>{archived ? '返回單字列表' : '查看已封存單字'}</button>
    </form>
    <p role="status">{success}</p>
    {loading ? <p>載入中…</p> : <>
      <p>{archived && '已封存單字 · '}共 {total} 筆 · 第 {page} 頁</p>
      {rows.length === 0 ? <p>沒有符合條件的單字。</p> : <ul className="word-list">{rows.map(word => <li key={word.id}>
        <button className="secondary" disabled={busy} onClick={() => void show(word.id)}>{word.term}</button>
        {word.reading && <p>讀音：{word.reading}</p>}<p>{word.meaning}</p>
        {word.tags.length > 0 && <div className="card-tags">{word.tags.map(tag => <span key={tag}>{tag}</span>)}</div>}
      </li>)}</ul>}
      <div className="actions"><button disabled={busy || page === 1} onClick={() => setPage(page - 1)}>上一頁</button>
        <button disabled={busy || page * 20 >= total} onClick={() => setPage(page + 1)}>下一頁</button></div>
    </>}
    {!drawerOpen && <p className="error" role="status">{message}</p>}
    </div>
    {drawerOpen && <dialog ref={dialog} className={`word-drawer${editing ? '' : ' details-drawer'}`} aria-labelledby="drawer-title"
      onCancel={event => {event.preventDefault(); closeDrawer();}}>
      <header className="drawer-header"><h2 id="drawer-title">{editing ? selected ? '編輯單字' : '新增單字' : '單字詳情'}</h2>
        {editing ? <button type="button" className="secondary" aria-label="關閉單字面板" disabled={busy} onClick={closeDrawer}>關閉</button>
          : <button type="button" className="details-close" aria-label="關閉單字詳情" disabled={busy} onClick={closeDrawer}>
            <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="m6 6 12 12M18 6 6 18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" /></svg>
          </button>}</header>
      {editing ? <form onSubmit={save} noValidate>
      <p className="error" role="status">{message}</p>
      {Object.entries(labels).map(([key, label]) => <div key={key}>
        <label htmlFor={`word-${key}`}>{label}{(key === 'term' || key === 'meaning') && <span className="required-label"> *必填</span>}</label>
        {key === 'example' || key === 'notes'
          ? <textarea id={`word-${key}`} aria-invalid={!!fields[key]} aria-describedby={`error-${key}`} disabled={busy} value={draft[key]} onChange={event => setDraft({...draft, [key]: event.target.value})} />
          : <input id={`word-${key}`} autoFocus={key === 'term'} placeholder={key === 'reading' ? '含漢字的詞彙必填' : undefined}
              aria-invalid={!!fields[key]} aria-describedby={`error-${key}`} disabled={busy} value={draft[key as keyof typeof labels]} onChange={event => setDraft({...draft, [key]: event.target.value})} />}
        {fields[key] && <p id={`error-${key}`} className="error">{fields[key]}</p>}
      </div>)}
      <label htmlFor="jlpt">預估 JLPT 等級</label>
      <select id="jlpt" disabled={busy} value={draft.jlpt_level} onChange={event => setDraft({...draft, jlpt_level: event.target.value})}>
        <option value="">未填</option>{['N1', 'N2', 'N3', 'N4', 'N5'].map(level => <option key={level}>{level}</option>)}
      </select>
      {fields.jlpt_level && <p className="error">{fields.jlpt_level}</p>}
      <label htmlFor="new-tag">標籤</label>
      <div className="tag-control" onFocus={() => setTagFocused(true)} onBlur={event => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setTagFocused(false);
      }}>
        <div className="tag-input">{draft.tags.map(tag => <span className="tag-chip" key={tag}>{tag}
          <button type="button" disabled={busy} aria-label={`移除標籤 ${tag}`}
            onClick={() => setDraft({...draft, tags: draft.tags.filter(value => value !== tag)})}>×</button></span>)}
          <input ref={tagInput} id="new-tag" disabled={busy} value={newTag} autoComplete="off"
            aria-describedby="tag-error" aria-expanded={tagFocused} aria-controls="tag-suggestions"
            placeholder="輸入標籤，按 Enter 確認" onChange={event => setNewTag(event.target.value)}
            onKeyDown={event => {
              if (event.nativeEvent.isComposing || event.keyCode === 229) return;
              if (event.key === 'Enter' || event.key === ',') {
                event.preventDefault(); if (newTag.trim()) addTag(newTag);
              }
              if (event.key === 'Escape' && tagFocused) { event.preventDefault(); event.stopPropagation(); setTagFocused(false); }
            }} />
        </div>
        {tagFocused && <ul id="tag-suggestions" className="tag-suggestions" aria-label="標籤建議">
          {tags.filter(tag => !draft.tags.includes(tag) && tag.includes(newTag.trim().normalize('NFC'))).map(tag => <li key={tag}>
            <button type="button" disabled={busy} onClick={() => addTag(tag)}>{tag}</button></li>)}
          {tags.filter(tag => !draft.tags.includes(tag) && tag.includes(newTag.trim().normalize('NFC'))).length === 0
            && <li className="no-suggestions">沒有符合的既有標籤</li>}
        </ul>}
      </div>
      {fields.tags && <p id="tag-error" className="error">{fields.tags}</p>}
      <div className="actions"><button type="submit" disabled={busy}>{busy ? '儲存中…' : '儲存'}</button>
        <button type="button" className="secondary" disabled={busy} onClick={closeEditor}>取消</button></div>
    </form> : selected && <><article className="word-details" tabIndex={0} aria-label="單字詳情內容">
      <p className="error" role="status">{message}</p>
      <div className="details-summary">
        {selected.archived_at && <p className="details-archive-status">已封存</p>}
        <h3>{selected.term}</h3>
        {selected.reading && <p className="details-reading" aria-label="完整讀音">{selected.reading}</p>}
        <dl className="details-meaning"><dt>中文意思</dt><dd>{selected.meaning}</dd></dl>
      </div>
      {(selected.part_of_speech || selected.jlpt_level || selected.source || selected.example || selected.notes || selected.tags.length > 0) &&
        <div className="details-extra">
          <h4>補充資訊</h4>
            {(selected.part_of_speech || selected.jlpt_level) && <dl className="details-short-fields">
              {selected.part_of_speech && <div><dt>詞性</dt><dd>{selected.part_of_speech}</dd></div>}
              {selected.jlpt_level && <div><dt>預估 JLPT 等級</dt><dd>{selected.jlpt_level}</dd></div>}
            </dl>}
          <dl>
            {selected.source && <div className="details-field"><dt>來源</dt><dd>{selected.source}</dd></div>}
            {(['example', 'notes'] as const).map(key => selected[key] && <div className="details-field" key={key}>
              <dt>{labels[key]}</dt><dd>{selected[key]}</dd>
            </div>)}
            {selected.tags.length > 0 && <div className="details-field"><dt>標籤</dt>
              <dd className="card-tags">{selected.tags.map(tag => <span key={tag}>{tag}</span>)}</dd>
            </div>}
          </dl>
        </div>}
    </article>
      {!selected.archived_at && <footer className="details-footer"><button disabled={busy} onClick={() => startEdit(selected)}>編輯</button>
        <button className="secondary" disabled={busy} onClick={() => void archive()}>封存</button></footer>}
    </>}
    </dialog>}
  </section>;
}
