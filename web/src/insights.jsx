// "Ne çalışıyor?" paneli: seçili filtrelerdeki videolarda hangi açı, başlık ve kapak daha sık patlıyor?
// Hesap ön yüzde yapılır, filtre değişince güncellenir. Patlama = outlier ≥ 3×.
import { useState } from "react";
import { PatternBody } from "./components.jsx";
import { ANGLE, angleName, heat, times } from "./format.js";

export const BREAK = 3;
const rate = (vs) => (vs.length ? vs.filter((v) => (v.outlier ?? 0) >= BREAK).length / vs.length : 0);
const med = (xs) => {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};
const pct = (x) => `%${Math.round(x * 100)}`;

export function angleStats(videos, minN = 3) {
  const base = rate(videos);
  const by = new Map();
  for (const v of videos) if (v.angle) by.set(v.angle, [...(by.get(v.angle) || []), v]);
  return {
    base,
    rows: [...by.entries()]
      .filter(([, vs]) => vs.length >= minN)
      .map(([a, vs]) => ({ angle: a, n: vs.length, rate: rate(vs), median: med(vs.map((v) => v.outlier)), lift: base ? rate(vs) / base : null,
        best: [...vs].sort((x, y) => y.outlier - x.outlier)[0] }))
      .sort((x, y) => y.rate - x.rate || y.median - x.median),
  };
}

const THUMB = [
  ["c", "Kontrast", "Düşük", "Yüksek", "Açık ile koyu arasındaki keskinlik"],
  ["s", "Renk doygunluğu", "Soluk", "Canlı", "Renklerin canlılığı"],
  ["b", "Parlaklık", "Koyu", "Parlak", "Ortalama ışık"],
  ["d", "Detay", "Sade", "Kalabalık", "Kenar yoğunluğu: çok yazı ve öğe = kalabalık"],
];

export function thumbStats(videos) {
  const vs = videos.filter((v) => v.thumb);
  if (vs.length < 30) return null;
  return {
    n: vs.length,
    base: rate(vs),
    rows: THUMB.map(([k, label, lo, hi, tip]) => {
      const vals = vs.map((v) => v.thumb[k]).sort((a, b) => a - b);
      const t1 = vals[Math.floor(vals.length / 3)], t2 = vals[Math.floor((2 * vals.length) / 3)];
      const g = [vs.filter((v) => v.thumb[k] < t1), vs.filter((v) => v.thumb[k] >= t1 && v.thumb[k] < t2), vs.filter((v) => v.thumb[k] >= t2)];
      return { k, label, lo, hi, tip, rates: g.map(rate), ns: g.map((x) => x.length) };
    }),
  };
}

function RateBar({ value, max, base }) {
  return (
    <span className="rate-bar" title={`Patlama oranı ${pct(value)} (genel ${pct(base)})`}>
      <span className={value >= base * 1.3 ? "up" : value <= base * 0.7 ? "down" : ""} style={{ width: `${max ? Math.max(2, (value / max) * 100) : 0}%` }} />
    </span>
  );
}

function Angles({ videos, angleSel, onAngle }) {
  const { base, rows } = angleStats(videos);
  if (!rows.length) return <p className="pat-note">Bu filtrelerde yeterli video yok.</p>;
  const max = Math.max(...rows.map((r) => r.rate), base);
  return (
    <>
      <table className="pat-table ww-table">
        <thead>
          <tr>
            <th>Açı</th>
            <th className="n">Video</th>
            <th title={`Bu açıdaki videoların kaçta kaçı ${BREAK}× üstü`}>Patlama oranı</th>
            <th className="n">Medyan</th>
            <th>En iyi örnek</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.angle} className={"clickable" + (angleSel === r.angle ? " on" : "")} onClick={() => onAngle(angleSel === r.angle ? null : r.angle)}
              title={`${ANGLE[r.angle]?.[1] || ""} · tıkla: akışı bu açıya süz`}>
              <td>{angleName(r.angle)}</td>
              <td className="n">{r.n}</td>
              <td><RateBar value={r.rate} max={max} base={base} /> {pct(r.rate)}</td>
              <td className="n"><span className={"pill " + heat(r.median)}>{times(r.median)}</span></td>
              <td className="ww-ex"><a href={r.best.url} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>{r.best.title}</a></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="pat-note">Genel patlama oranı {pct(base)}. Satıra tıkla: akış o açıya süzülür. Açı başlıktan kural tabanlı çıkarılır; bir başlık birden çok açıya uyarsa ilki sayılır.</p>
    </>
  );
}

function Thumbs({ videos }) {
  const st = thumbStats(videos);
  if (!st) return <p className="pat-note">Kapak ölçümü için en az 30 video gerekir.</p>;
  const max = Math.max(...st.rows.flatMap((r) => r.rates), st.base);
  const top = videos.filter((v) => v.thumb && (v.outlier ?? 0) >= BREAK).sort((a, b) => b.outlier - a.outlier).slice(0, 8);
  return (
    <>
      <table className="pat-table ww-table">
        <thead>
          <tr>
            <th>Özellik</th>
            <th>Düşük üçte bir</th>
            <th>Orta</th>
            <th>Yüksek üçte bir</th>
          </tr>
        </thead>
        <tbody>
          {st.rows.map((r) => (
            <tr key={r.k} title={r.tip}>
              <td>{r.label}</td>
              {r.rates.map((x, i) => (
                <td key={i}>
                  <RateBar value={x} max={max} base={st.base} /> {pct(x)} <small>{i === 0 ? r.lo : i === 2 ? r.hi : ""}</small>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {top.length > 0 && (
        <div className="ww-thumbs">
          {top.map((v) => (
            <a key={v.video_id} href={v.url} target="_blank" rel="noreferrer" title={v.title}>
              <img src={v.thumbnail} alt={v.title} loading="lazy" />
              <i className={heat(v.outlier)}>{times(v.outlier)}</i>
              <span className="swatches">{(v.thumb.colors || []).map((c) => <b key={c} style={{ background: c }} />)}</span>
            </a>
          ))}
        </div>
      )}
      <p className="pat-note">
        {st.n} kapak yerelde ölçüldü (parlaklık, kontrast, doygunluk, kenar yoğunluğu). Her satır: o özelliğin düşük / orta / yüksek üçte birindeki
        kapakların patlama oranı (genel {pct(st.base)}). Yüz ve yazı tespiti yok. Fark küçükse kapak değil başka bir şey belirleyici.
      </p>
    </>
  );
}

const TABS = [["aci", "Açılar"], ["baslik", "Başlık kalıpları"], ["kapak", "Kapaklar"]];

export function WhatWorks({ videos, angleSel, onAngle }) {
  const [tab, setTab] = useState("aci");
  const n = videos.filter((v) => v.outlier != null).length;
  return (
    <details className="patterns ww">
      <summary>
        <b>Ne çalışıyor?</b> · bu filtrelerdeki {n} videoda hangi açı, başlık ve kapak daha sık {BREAK}× üstüne çıktı?
      </summary>
      <div className="ww-tabs" role="tablist">
        {TABS.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{label}</button>
        ))}
      </div>
      {tab === "aci" && <Angles videos={videos} angleSel={angleSel} onAngle={onAngle} />}
      {tab === "baslik" && <PatternBody videos={videos} minN={3} />}
      {tab === "kapak" && <Thumbs videos={videos} />}
    </details>
  );
}
