import { Component } from "react";
import { CATEGORY, TIER, ageLabel, heat, num, times } from "./format.js";
import { titlePatterns } from "./patterns.js";

// Başlık kalıpları: verilen videolarda hangi başlık biçimi daha yüksek outlier getirmiş?
// "Fark" = kalıplı videoların medyan outlier'ı / kalıpsızların medyanı. Az videoda yalnız ipucudur.
export function PatternTable({ videos, open = false, minN = 2, title = "Başlık kalıpları" }) {
  const rows = titlePatterns(videos, minN);
  const n = videos.filter((v) => v.outlier != null).length;
  if (rows.length === 0) return null;
  const maxLog = Math.max(...rows.map((r) => Math.abs(Math.log(r.lift || 1))), 0.1);
  return (
    <details className="patterns" open={open}>
      <summary>
        <b>{title}</b> · {n} videoda hangi başlık biçimi kanal normalini daha çok aştı?
      </summary>
      <table className="pat-table">
        <thead>
          <tr>
            <th>Kalıp</th>
            <th className="n">Video</th>
            <th className="n" title="Bu kalıptaki videoların medyan outlier'ı">Medyan</th>
            <th title="Kalıplı videoların medyanı / kalıpsız videoların medyanı">Diğerlerine göre</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key}>
              <td>{r.label}</td>
              <td className="n">{r.n} <small>(%{Math.round(r.share * 100)})</small></td>
              <td className="n">{r.median != null && <span className={"pill " + heat(r.median)}>{times(r.median)}</span>}</td>
              <td>
                {r.lift != null && (
                  <>
                    <span className={"pat-bar" + (r.lift < 1 ? " neg" : "")} style={{ width: `${Math.round((Math.abs(Math.log(r.lift)) / maxLog) * 80) + 2}px` }} />
                    {times(r.lift)}
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="pat-note">Kural tabanlı eşleşme (İngilizce başlıklar). Video sayısı azsa fark şans eseri olabilir; 10+ videolu kalıplara daha çok güven.</p>
    </details>
  );
}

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

// Skoru yorumlarken bilinmesi gerekenler: tek satır, küçük simgeli notlar (ayrıntı fareyle üstüne gelince)
function CardNotes({ v }) {
  const notes = [];
  if (v.sponsored) notes.push(["warn", "$", "Sponsorlu", "Ücretli tanıtım: izlenme reklamla gelmiş olabilir."]);
  if (v.engagement_flag === "yuksek")
    notes.push(["good", "♥", "Yüksek etkileşim", `Beğeni + yorum oranı bu kanalın normalinin ${times(v.engagement_ratio)} katı: izleyici konuya gerçekten ilgi gösteriyor.`]);
  if (v.engagement_flag === "dusuk")
    notes.push(["bad", "♡", "Düşük etkileşim", `Beğeni + yorum oranı bu kanalın normalinin ${times(v.engagement_ratio)} katı: izlenme dış trafikten (öneri, tıklama tuzağı, paylaşım) gelmiş olabilir.`]);
  if (v.channel_rising)
    notes.push(["info", "↗", "Kanal yükselişte", `Kanalın son videoları da normalin üstünde (medyan ${times(v.channel_trend)}): tek video değil, kanalın tamamı yükseliyor olabilir.`]);
  if (v.low_confidence)
    notes.push(["dim", "≈", "Düşük güven", `Kanal normali ${v.baseline_videos} videodan ve küçük bir izlenme seviyesinden hesaplandı: yüksek skor kırılgan olabilir.`]);
  if (!notes.length) return null;
  return (
    <div className="notes">
      {notes.map(([cls, icon, label, tip]) => (
        <span key={label} className={"note n-" + cls} title={tip}>
          <i aria-hidden="true">{icon}</i>
          {label}
        </span>
      ))}
    </div>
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
        {/* Görselin üstünde yalnız skor, biçim ve yaş; uyarılar gövdede */}
        <span className="badges">
          {v.is_short && <span className="badge">Shorts</span>}
          <span className="badge dim">{ageLabel(v.age_hours)}</span>
        </span>
      </div>
      <div className="body">
        <h3 title={v.title}>{v.title}</h3>
        <CardNotes v={v} />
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
