import { useEffect, useRef, useState } from "react";

type Recall = { recalled: number; total: number; rate: number | null };
type Activity = {
  id: number;
  word_id: number;
  term: string;
  archived: boolean;
  reviewed_at: string;
  meaning_recalled: boolean;
  reading_recalled: boolean | null;
  reading_eligible: boolean | null;
};
type Report = {
  range: string;
  timezone: string;
  from: string | null;
  as_of: string;
  active_words: number;
  due_words: number;
  review_count: number;
  meaning_recall: Recall;
  reading_recall: Recall;
  reading_unknown_count: number;
  recent_reviews: Activity[];
};

export default function Progress({
  onUnauthorized,
}: {
  onUnauthorized: () => void;
}) {
  const [range, setRange] = useState("7d");
  const [revision, setRevision] = useState(0);
  const [data, setData] = useState<Report | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const unauthorized = useRef(onUnauthorized);
  unauthorized.current = onUnauthorized;

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setLoading(true);
    setError("");
    setData(null);
    async function load() {
      try {
        const response = await fetch(`/api/progress?range=${range}`, {
          credentials: "same-origin",
          signal: AbortSignal.any([
            controller.signal,
            AbortSignal.timeout(8000),
          ]),
        });
        if (!active) return;
        if (response.status === 401) {
          unauthorized.current();
          return;
        }
        const body = await response.json();
        if (!response.ok)
          throw new Error(body.error?.message ?? "目前無法讀取學習進度。");
        if (active) setData(body);
      } catch (cause) {
        if (active)
          setError(
            cause instanceof Error && cause.name === "Error"
              ? cause.message
              : "目前無法連線，請重新整理。",
          );
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [range, revision]);

  function displayTime(value: string) {
    return new Intl.DateTimeFormat("zh-TW", {
      timeZone: data!.timezone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(new Date(value));
  }

  return (
    <section className="progress-page" aria-labelledby="progress-title">
      <h2 id="progress-title">學習進度</h2>
      <p className="progress-description">
        依你的自評紀錄計算，並非答題正確率或能力評估。
      </p>
      <div className="progress-controls">
        <label htmlFor="progress-range">複習紀錄期間</label>
        <select
          id="progress-range"
          value={range}
          onChange={(event) => setRange(event.target.value)}
        >
          <option value="7d">最近 7 天</option>
          <option value="30d">最近 30 天</option>
          <option value="all">全部</option>
        </select>
        <button
          className="secondary"
          disabled={loading}
          onClick={() => setRevision((value) => value + 1)}
        >
          重新整理
        </button>
      </div>
      {loading && <p role="status">正在讀取學習進度…</p>}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {data && !loading && (
        <>
          <p className="progress-period">
            含今天，截至目前 · {data.timezone}
            <br />
            {data.from ? displayTime(data.from) : "全部紀錄"} 至{" "}
            {displayTime(data.as_of)}
          </p>
          <h3>目前單字庫</h3>
          <p className="progress-description">目前數量不受複習紀錄期間影響。</p>
          <div className="progress-grid">
            <article className="progress-metric">
              <h4>未封存單字</h4>
              <p className="progress-number">
                {data.active_words}
                <small> 個</small>
              </p>
            </article>
            <article className="progress-metric">
              <h4>目前待複習</h4>
              <p className="progress-number">
                {data.due_words}
                <small> 個</small>
              </p>
            </article>
          </div>
          {data.active_words === 0 && (
            <p>
              目前沒有未封存單字。<a href="#words">前往單字列表新增</a>
              ；已有的複習歷史仍會保留。
            </p>
          )}
          <h3>期間內的回想紀錄</h3>
          <article className="progress-metric progress-completed">
            <h4>完成複習次數</h4>
            <p className="progress-number">
              {data.review_count}
              <small> 次</small>
            </p>
            <p>同一單字每次完成自評各算一次，包含已封存單字的歷史。</p>
          </article>
          <div className="progress-grid">
            {(
              [
                { title: "中文意思 recall", value: data.meaning_recall },
                { title: "完整讀音 recall", value: data.reading_recall },
              ] as const
            ).map(({ title, value }) => (
              <article className="progress-metric" key={title}>
                <h4>{title}</h4>
                <p className="progress-number">
                  {value.rate === null
                    ? "尚無資料"
                    : `${(value.rate * 100).toFixed(1)}%`}
                </p>
                {value.total > 0 && (
                  <p>
                    {value.recalled}／{value.total} 次回想起來
                  </p>
                )}
                {value.total === 0 && (
                  <p>
                    {title === "中文意思 recall"
                      ? "這段期間還沒有複習紀錄。"
                      : "這段期間沒有可計算的讀音自評。"}
                  </p>
                )}
              </article>
            ))}
          </div>
          <p className="progress-description">
            讀音比例只計入作答當時詞彙含漢字的紀錄，意思與讀音的樣本數可能不同。
          </p>
          {data.reading_unknown_count > 0 && (
            <p className="progress-description">
              此期間有 {data.reading_unknown_count}{" "}
              筆舊紀錄未記錄讀音資格，未納入讀音比例；仍計入意思比例與完成次數。
            </p>
          )}
          <h3>最近複習活動</h3>
          <p className="progress-description">
            顯示所選期間最近 10 筆，詞彙為目前版本。
          </p>
          {data.recent_reviews.length === 0 ? (
            <p>這段期間還沒有複習紀錄。</p>
          ) : (
            <table className="progress-activities">
              <caption className="visually-hidden">
                所選期間最近複習活動
              </caption>
              <thead>
                <tr>
                  <th scope="col">時間</th>
                  <th scope="col">日文詞彙</th>
                  <th scope="col">意思回想</th>
                  <th scope="col">讀音回想</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_reviews.map((row) => (
                  <tr key={row.id}>
                    <td data-label="時間">
                      <time dateTime={row.reviewed_at}>
                        {displayTime(row.reviewed_at)}
                      </time>
                    </td>
                    <td data-label="日文詞彙">
                      <span>
                        {row.term}
                        {row.archived && (
                          <span className="progress-archived">已封存</span>
                        )}
                      </span>
                    </td>
                    <td data-label="意思回想">
                      {row.meaning_recalled ? "記得" : "想不起來"}
                    </td>
                    <td data-label="讀音回想">
                      {row.reading_eligible === null
                        ? "資格未記錄"
                        : !row.reading_eligible || row.reading_recalled === null
                          ? "未測讀音"
                          : row.reading_recalled
                            ? "記得"
                            : "想不起來"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </section>
  );
}
