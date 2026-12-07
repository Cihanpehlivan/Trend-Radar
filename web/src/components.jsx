import { Component } from "react";
import { CATEGORY, TIER, ageLabel, heat, num, times } from "./format.js";

// Veri beklenmedik biçimdeyse bütün sayfa beyaza düşmesin: o bölümde hata mesajı göster.
export class ErrorBoundary extends Component {
  state = { error: null };
  static getDerivedStateFromError(error) {
    return { error };
  }
  render() {
    if (this.state.error)
      return (
        <div className="error">
          Bu bölüm gösterilemedi: veri dosyası beklenen biçimde değil ({String(this.state.error.message || this.state.error)}).
          Analizi yeniden çalıştırmak genelde çözer: <code>.venv/bin/python -m collector analyze</code> ve <code>topics</code>.
        </div>
      );
    return this.props.children;
  }
}

export function Segmented({ options, value, onChange }) {
  return (
    <div className="segmented" role="radiogroup">
      {options.map(([v, label]) => (
        <button key={v} role="radio" aria-checked={value === v} className={value === v ? "on" : ""} onClick={() => onChange(v)}>
          {label}
        </button>
      ))}
    </div>
  );
}

export function Chips({ options, selected, onToggle }) {
  return (
    <div className="chips">
      {options.map(([v, label]) => (
        <button key={v} className={"chip" + (selected.has(v) ? " on" : "")} aria-pressed={selected.has(v)} onClick={() => onToggle(v)}>
          {label}
        </button>
      ))}
    </div>
  );
}

export function Sparkline({ points }) {
  if (!points || points.length < 2) return <span className="spark-empty">ölçülüyor</span>;
  const W = 96, H = 26;
  const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]);
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)];
  const [y0, y1] = [Math.min(...ys), Math.max(...ys)];
  const sx = (x) => ((x - x0) / (x1 - x0 || 1)) * W;
  const sy = (y) => H - 2 - ((y - y0) / (y1 - y0 || 1)) * (H - 4);
  const d = points.map((p, i) => `${i ? "L" : "M"}${sx(p[0]).toFixed(1)},${sy(p[1]).toFixed(1)}`).join(" ");
  return (
    <svg className="spark" width={W} height={H} viewBox={`0 0 ${W} ${H}`} aria-label="İzlenme eğrisi">
      <path d={d} fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}

export function VideoCard({ v }) {
  return (
    <a className={"card" + (v.sponsored ? " sponsored" : "")} href={v.url} target="_blank" rel="noreferrer">
      <div className="thumb">
        {v.thumbnail && <img src={v.thumbnail} alt="" loading="lazy" />}
        <span className={"outlier " + heat(v.outlier)} title={`Bu kanalın aynı yaştaki videolarının ortalamasının ${times(v.outlier)} katı`}>
          {times(v.outlier)}
        </span>
        <span className="badges">
          {v.is_short && <span className="badge">Shorts</span>}
          {v.sponsored && <span className="badge warn">Sponsorlu</span>}
          {v.channel_rising && (
            <span className="badge rise" title={`Kanalın son videoları da normalin üstünde (medyan ${times(v.channel_trend)}): tek video değil, kanalın tamamı yükseliyor olabilir.`}>
              Kanal yükselişte
            </span>
          )}
          {v.low_confidence && (
            <span className="badge low" title={`Kanal normali ${v.baseline_videos} videodan ve küçük bir izlenme seviyesinden hesaplandı: yüksek skor kırılgan olabilir.`}>
              Düşük güven
            </span>
          )}
          <span className="badge dim">{ageLabel(v.age_hours)}</span>
        </span>
      </div>
      <div className="body">
        <h3 title={v.title}>{v.title}</h3>
        {(v.tags?.length > 0 || v.radar_topics?.length > 0) && (
          <div className="tags">
            {(v.radar_topics || []).map((t) => (
              <span key={"r" + t} className="tag radar" title="Radar konusu: bu video Radar sekmesindeki bir dalgada">◉ {t}</span>
            ))}
            {(v.tags || []).map((t) => (
              <span key={t} className="tag">{t}</span>
            ))}
          </div>
        )}
        <div className="meta">
          <span className="channel">{v.channel}</span>
          <span className={"tier t-" + v.channel_tier}>{TIER[v.channel_tier]}</span>
          <span className="cat">{CATEGORY[v.category] || v.category}</span>
        </div>
        <div className="stats">
          <div title="Şu anki izlenme">
            <b>{num(v.views)}</b>
            <small>izlenme</small>
          </div>
          <div title="Kanal ortalamasına göre bu yaşta beklenen izlenme">
            <b>{num(v.expected_views)}</b>
            <small>beklenen</small>
          </div>
          <div title={v.views_per_hour == null ? "Hız, birkaç saatlik ölçümden sonra hesaplanır" : "Son ~6 saatte saat başına izlenme"}>
            <b>{v.views_per_hour == null ? "—" : num(v.views_per_hour)}</b>
            <small>/saat</small>
          </div>
          <Sparkline points={v.history} />
        </div>
      </div>
    </a>
  );
}
