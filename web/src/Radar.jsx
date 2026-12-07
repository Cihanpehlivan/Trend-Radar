import { useCallback, useEffect, useRef, useState } from "react";
import { CATEGORY, TIER, ago, heat, num, times, vsNormal } from "./format.js";
import { PatternTable } from "./components.jsx";
import { HOT_MIN, TRACK_LABEL, sinceDiff, snapshot, useSeen, useTracked } from "./track.js";

const SINCE_VIDEOS = 6;

// Son bakışından beri ne değişti? (yeni konular, aşama değişenler, yeni 10×+ videolar)
function SinceLast({ topics, feed, onOpen }) {
  const [seen, setSeen] = useSeen();
  // İlk açılış: o anki durumu sessizce kaydet (akış verisi gelince, yoksa her 10×+ video "yeni" sayılır)
  useEffect(() => {
    if (!seen && feed) setSeen(snapshot(topics, feed));
  }, [seen, feed, topics, setSeen]);
  const diff = sinceDiff(seen, topics, feed);
  if (!diff) return null;
  const { fresh, moved, videos } = diff;
  const empty = !fresh.length && !moved.length && !videos.length;
  const markSeen = () => feed && setSeen(snapshot(topics, feed));
  return (
    <section className={"since" + (empty ? " quiet" : "")} aria-label="Son bakışından beri">
      <header>
        <h2>Son bakışından beri</h2>
        <small>{ago(seen.at)}</small>
        {empty ? <span className="since-none">Yeni bir şey yok.</span> : (
          <button className="chip" onClick={markSeen} title="Bu listeyi temizle: şu anki durum yeni karşılaştırma noktası olur">Gördüm ✓</button>
        )}
      </header>
      {!empty && (
        <div className="since-body">
          {fresh.length > 0 && (
            <div className="since-group">
              <span className="row-label">Yeni konu</span>
              {fresh.map((t) => (
                <button key={t.id} className={"chip since-chip s-" + t.stage} onClick={() => onOpen(t)}>
                  <span className="dot" /> {t.name} <small>{stageName(t.stage)}</small>
                </button>
              ))}
            </div>
          )}
          {moved.length > 0 && (
            <div className="since-group">
              <span className="row-label">Aşama değişti</span>
              {moved.map(({ t, before }) => (
                <button key={t.id} className={"chip since-chip s-" + t.stage} onClick={() => onOpen(t)}>
                  <span className="dot" /> {t.name} <small>{stageName(before)} → {stageName(t.stage)}</small>
                </button>
              ))}
            </div>
          )}
          {videos.length > 0 && (
            <div className="since-group">
              <span className="row-label">Yeni {HOT_MIN}×+ video</span>
              <div className="since-videos">
                {videos.slice(0, SINCE_VIDEOS).map((v) => (
                  <a key={v.video_id} href={v.url} target="_blank" rel="noreferrer" title={v.title}>
                    {v.thumbnail && <img src={v.thumbnail} alt="" loading="lazy" />}
                    <span>
                      <b className={"pill " + heat(v.outlier)}>{times(v.outlier)}</b> {v.title}
                      <small>{v.channel}</small>
                    </span>
                  </a>
                ))}
                {videos.length > SINCE_VIDEOS && <small className="since-more">+{videos.length - SINCE_VIDEOS} video daha (Outlier Akışı)</small>}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function TrackFlag({ s }) {
  return s ? <span className={"flag trk-" + s.status} title={`${TRACK_LABEL[s.status]} · ${ago(s.at)}`}>{TRACK_LABEL[s.status]}</span> : null;
}

const STAGES = [
  ["sinyal", "Sinyal", "Yeni konu, 1-2 kanal, ortalamanın üstünde. En erken fırsat."],
  ["yukselen", "Yükselen", "3+ kanal: yeni başlamış bir dalga ya da hızla ivmelenen bir konu."],
  ["zirve", "Zirve", "Daha önce de konuşulmuş, çok kanal girmiş; ivme yavaşladı ya da ana akımda."],
  ["sonen", "Sönen", "İlgi düşüyor; yeni videolar ortalamanın altında ya da hiç yok."],
];

function Accel({ x }) {
  if (typeof x !== "number" || !isFinite(x)) return null;
  if (x >= 1.5) return <span className="acc up" title="Önceki haftaya göre ivme">↑ {times(x)}</span>;
  if (x < 0.7) return <span className="acc down" title="Önceki haftaya göre ivme">↓ {times(x)}</span>;
  return <span className="acc flat" title="Önceki haftaya göre ivme">→ {times(x)}</span>;
}

// Türkçe boşluk kontrolü (collector/turkce.py): yok = fırsat
const TR_LABEL = { yok: "Türkçe'de yok", az: "Türkçe'de az", var: "Türkçe'de var" };
function TrFlag({ tr }) {
  if (!tr) return null;
  const tip = tr.status === "yok"
    ? `Son 30 günde bu konuda Türkçe video bulunamadı: fırsat. Kontrol: ${ago(tr.checked_at)}`
    : `Son 30 günde ${tr.count} Türkçe video bulundu. Kontrol: ${ago(tr.checked_at)}`;
  return (
    <span className={"flag tr-" + tr.status} title={tip}>
      {TR_LABEL[tr.status]}{tr.status !== "yok" ? ` (${tr.count})` : ""}
    </span>
  );
}

// Teyit: konu kaç ayrı içerik üreticisi kanalında 2×+ yaptı (tek kanal = kanal etkisi olabilir)
function ValidFlag({ v }) {
  if (!v || v.status === "yok") return null;
  return v.status === "teyitli" ? (
    <span className="flag valid" title={`${v.of} kanaldan ${v.channels}'i bu konuda kendi normalinin 2 katını geçti: talep birden çok kitlede teyitli.`}>Teyitli talep ({v.channels})</span>
  ) : (
    <span className="flag single" title="Bu konuda 2×+ yapan tek kanal var: patlama konudan değil kanaldan kaynaklanıyor olabilir.">Tek kanal</span>
  );
}

// Arama talebi: YouTube otomatik tamamlama (collector/arama.py)
function SearchFlag({ s }) {
  if (!s) return null;
  if (s.status === "tr")
    return <span className="flag srch-tr" title={"Türkçe aramada iz var:\n• " + s.tr.join("\n• ")}>Türkçe'de aranıyor</span>;
  if (s.status === "yok") return <span className="flag srch-no" title="YouTube arama önerilerinde bu konu yok: arama talebi henüz oluşmamış olabilir.">Aramada iz yok</span>;
  return null;
}

// "Bugün ne çekmeli?": Türkçe'de boşluk olan, dalganın başındaki konular öne çıkar.
// Puan = Türkçe ağırlığı × aşama ağırlığı × (1 + ln(1 + momentum)). Kural tabanlı, kolay ayarlanır.
const PICK_TR = { yok: 1.0, az: 0.6, var: 0.15 };
const PICK_TR_UNKNOWN = 0.5;
const PICK_STAGE = { yukselen: 1.0, sinyal: 0.85, zirve: 0.4 };
const PICK_COUNT = 3;
// Arama talebi (collector/arama.py) ve teyit (collector/icgoru.py): Türkçe aranıyorsa ve birden çok kanalda tuttuysa öne
const PICK_SEARCH = { tr: 1.25, genel: 1.0, yok: 0.85 };
const PICK_VALID = { teyitli: 1.15, tek: 0.85, yok: 0.9 };

const isCreator = (v) => v.category !== "resmi" && v.category !== "anaakim";
const bestVideo = (t) =>
  [...(t.videos ?? [])].filter((v) => isCreator(v) && v.outlier != null).sort((a, b) => b.outlier - a.outlier)[0];

// tracked: "Çektim" işaretli konular öneriden çıkar (zaten çekildi)
export function pickTopics(items, tracked = {}) {
  return items
    .filter((t) => PICK_STAGE[t.stage] && !t.mainstream && bestVideo(t) && tracked[t.id]?.status !== "cektim")
    .map((t) => {
      const trw = t.tr ? PICK_TR[t.tr.status] ?? PICK_TR_UNKNOWN : PICK_TR_UNKNOWN;
      const sw = PICK_SEARCH[t.search?.status] ?? 1;
      const vw = PICK_VALID[t.validated?.status] ?? 1;
      return { t, score: trw * sw * vw * PICK_STAGE[t.stage] * (1 + Math.log1p(Math.max(0, t.momentum_72h ?? 0))) };
    })
    .sort((a, b) => b.score - a.score)
    .slice(0, PICK_COUNT)
    .map((x) => x.t);
}

// Öneri kartı: rakam dizisi yerine okunur cümleler
const TR_SENTENCE = {
  yok: () => "Türkçe'de henüz video yok.",
  az: (n) => `Türkçe'de yalnız ${n} video var.`,
  var: (n) => `Türkçe'de ${n} video var.`,
};
function pickReason(t) {
  const n = t.channels_72h;
  const parts = [`Son 3 günde ${n} kanal bu konuyu işledi`];
  const m = t.median_outlier_72h;
  if (m != null) parts[0] += m >= 1.3 ? `; videolar ${vsNormal(m)} izleniyor.` : m >= 0.8 ? "; videolar kanal normali civarında izleniyor." : "; videolar kanal normalinin altında kalıyor.";
  else parts[0] += ".";
  parts.push(t.tr ? TR_SENTENCE[t.tr.status]?.(t.tr.count) ?? "" : "Türkçe durumu henüz kontrol edilmedi.");
  const a = t.acceleration;
  if (typeof a === "number" && isFinite(a)) {
    if (a >= 1.5) parts.push("İlgi önceki haftaya göre hızlanıyor.");
    else if (a < 0.7) parts.push("İlgi önceki haftaya göre yavaşlıyor.");
  }
  parts.push(`İlk görülme ${ago(t.first_seen)}.`);
  return parts.filter(Boolean).join(" ");
}

function stageName(s) {
  return (STAGES.find((x) => x[0] === s) || [, "İzleniyor"])[1];
}

function Picks({ items, onOpen, tracked }) {
  const picks = pickTopics(items, tracked);
  if (picks.length === 0) return null;
  return (
    <section className="picks" aria-label="Bugün ne çekmeli?">
      <header>
        <h2>Bugün ne çekmeli?</h2>
        <small title="Puan = Türkçe video durumu (yok > az > bilinmiyor > var) × Türkçe arama izi (aranıyor > genel > yok) × teyit (birden çok kanalda tuttu > tek kanal) × aşama (Yükselen > Sinyal > Zirve) × momentum. Ana akıma düşmüş ve “Çektim” işaretli konular hariç.">
          Dışarıda yükselen, Türkçe'de boşluk olan konular · nasıl seçiliyor?
        </small>
      </header>
      <div className="pick-list">
        {picks.map((t, i) => {
          const v = bestVideo(t);
          return (
            <button key={t.id} className={"pick s-" + t.stage} onClick={() => onOpen(t)}>
              <span className="pick-rank">{i + 1}</span>
              <div className="pick-body">
                <div className="pick-head">
                  <h3>{t.name}</h3>
                  <span className={"stage-tag s-" + t.stage}>{stageName(t.stage)}</span>
                  <TrFlag tr={t.tr} />
                  <SearchFlag s={t.search} />
                  <ValidFlag v={t.validated} />
                  <TrackFlag s={tracked[t.id]} />
                </div>
                <p className="pick-why">{pickReason(t)}</p>
                <div className="pick-video">
                  {v.thumbnail && <img src={v.thumbnail} alt="" loading="lazy" />}
                  <div>
                    <span className="pick-vtitle">{v.title}</span>
                    <span className="tl-meta">
                      En iyi örnek · {v.channel} · <span className={"pill " + heat(v.outlier)}>{times(v.outlier)}</span> {vsNormal(v.outlier, true)}
                    </span>
                  </div>
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}

function TopicCard({ t, onOpen, track }) {
  const top = [...(t.videos ?? [])].filter((v) => v.category !== "resmi" && v.category !== "anaakim")
    .sort((a, b) => (b.outlier ?? 0) - (a.outlier ?? 0)).slice(0, 3);
  return (
    <button className={"topic s-" + t.stage} onClick={() => onOpen(t)}>
      <div className="topic-head">
        <h3>{t.name}</h3>
        <Accel x={t.acceleration} />
      </div>
      {t.aliases?.length > 0 && <div className="aliases">{t.aliases.slice(0, 3).join(" · ")}</div>}
      <div className="topic-stats">
        <span><b>{t.channels_72h}</b> kanal / 3 gün</span>
        <span><b>{t.channels_14d}</b> kanal / 14 gün</span>
        {t.median_outlier_72h != null && (
          <span title="Son 3 gündeki videoların kanal ortalamasına göre medyan performansı">
            <b>{times(t.median_outlier_72h)}</b> medyan
          </span>
        )}
      </div>
      <div className="thumbs">
        {top.map((v) => (
          <span key={v.video_id} className="mini">
            {v.thumbnail && <img src={v.thumbnail} alt="" loading="lazy" />}
            {v.outlier != null && <i className={heat(v.outlier)}>{times(v.outlier)}</i>}
          </span>
        ))}
      </div>
      <div className="topic-foot">
        <TrackFlag s={track} />
        <TrFlag tr={t.tr} />
        <SearchFlag s={t.search} />
        <ValidFlag v={t.validated} />
        {t.is_new && <span className="flag new">Yeni</span>}
        {t.official_launch && <span className="flag off">Resmi lansman</span>}
        {t.mainstream && <span className="flag main">Ana akımda</span>}
        <span className="first">İlk görülme {ago(t.first_seen)}</span>
      </div>
    </button>
  );
}

// Çekim brifi: bu konuda video çekeceksen bilmen gerekenler, tek yerde. Kural tabanlı, yapay zeka yok.
const BRIEF_REFS = 3;
const BRIEF_QS = 6;

function briefText(t, refs) {
  const L = [`# Çekim brifi: ${t.name}`, "", `Neden şimdi: ${pickReason(t)}`];
  if (t.validated) L.push(`Teyit: ${t.validated.status === "teyitli" ? `${t.validated.channels} kanalda 2×+ (talep teyitli)` : t.validated.status === "tek" ? "tek kanalda 2×+ (kanal etkisi olabilir)" : "henüz 2×+ yapan kanal yok"}`);
  if (t.angles?.length) L.push("", "Bu konuda çalışan açılar:", ...t.angles.slice(0, 3).map((a) => `- ${a.label}: ${a.n} video, medyan ${times(a.median)}, en iyi ${times(a.best)}`));
  if (refs.length) L.push("", "Referans videolar (başlığı kopyalama, açıyı incele):", ...refs.map((v) => `- ${times(v.outlier)} · ${v.title} (${v.channel}) ${v.url}`));
  if (t.questions?.length) L.push("", "İzleyicinin sorduğu, cevap bekleyen sorular:", ...t.questions.slice(0, BRIEF_QS).map((q) => `- ${q.text}${q.likes ? ` (${q.likes} beğeni)` : ""}`));
  if (t.search?.tr?.length) L.push("", "Türkçe aramalar:", ...t.search.tr.map((s) => `- ${s}`));
  if (t.search?.en?.length) L.push("", "İngilizce aramalar:", ...t.search.en.map((s) => `- ${s}`));
  if (t.tr) L.push("", `Türkçe'de durum: ${TR_LABEL[t.tr.status]} (${t.tr.count} video, son 30 gün)`);
  return L.join("\n");
}

function Brief({ t, creatorVids }) {
  const [copied, setCopied] = useState(false);
  const refs = [...creatorVids].sort((a, b) => b.outlier - a.outlier).slice(0, BRIEF_REFS);
  const hasAny = t.angles?.length || t.questions?.length || t.search || refs.length;
  if (!hasAny) return null;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(briefText(t, refs));
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };
  const topAngle = t.angles?.[0];
  return (
    <section className="brief" aria-label="Çekim brifi">
      <header>
        <h4>Çekim brifi</h4>
        <ValidFlag v={t.validated} />
        <SearchFlag s={t.search} />
        <button className="chip" onClick={copy} title="Brifi Markdown olarak panoya kopyala">{copied ? "✓ Kopyalandı" : "Brifi kopyala"}</button>
      </header>
      <p className="brief-why">{pickReason(t)}</p>
      <div className="brief-grid">
        {t.angles?.length > 0 && (
          <div>
            <h5>Çalışan açı</h5>
            <p>
              <b>{topAngle.label}</b> · {topAngle.n} video, medyan <span className={"pill " + heat(topAngle.median)}>{times(topAngle.median)}</span>
              {topAngle.n === 1 && <small className="brief-warn" title="Tek videoya dayanıyor: açıdan çok o videonun kendisi (kanal, kapak) etkili olabilir."> · tek örnek</small>}
            </p>
            {t.angles.length > 1 && (
              <p className="brief-sub">Diğer: {t.angles.slice(1, 4).map((a) => `${a.label} (${times(a.median)})`).join(" · ")}</p>
            )}
          </div>
        )}
        {refs.length > 0 && (
          <div>
            <h5>Referans videolar</h5>
            <ul className="brief-refs">
              {refs.map((v) => (
                <li key={v.video_id}>
                  <a href={v.url} target="_blank" rel="noreferrer">
                    <span className={"pill " + heat(v.outlier)}>{times(v.outlier)}</span> {v.title}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
      {t.questions?.length > 0 && (
        <>
          <h5>İzleyicinin sorduğu sorular <small>cevabı olan video = fırsat</small></h5>
          <ul className="brief-qs">
            {t.questions.slice(0, BRIEF_QS).map((q, i) => (
              <li key={i}>
                <a href={q.url} target="_blank" rel="noreferrer" title={`Video: ${q.video}`}>“{q.text}”</a>
                {q.likes > 0 && <small> · {q.likes} beğeni</small>}
              </li>
            ))}
          </ul>
        </>
      )}
      {t.search && (t.search.tr.length > 0 || t.search.en.length > 0) && (
        <>
          <h5>İnsanlar ne arıyor? <small>YouTube arama önerileri · {ago(t.search.checked_at)}</small></h5>
          <div className="brief-search">
            {t.search.tr.map((s) => <span key={"tr" + s} className="kw tr">{s}</span>)}
            {t.search.en.map((s) => <span key={"en" + s} className="kw">{s}</span>)}
          </div>
        </>
      )}
    </section>
  );
}

function TopicDetail({ t, onClose, track, setTrack }) {
  const creatorVids = (t.videos ?? []).filter((v) => isCreator(v) && v.outlier != null);
  const gallery = [...creatorVids].filter((v) => v.thumbnail).sort((a, b) => b.outlier - a.outlier);
  const toggle = (status) => setTrack(t, track?.status === status ? null : status);
  const closeRef = useRef(null);
  useEffect(() => {
    const k = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", k);
    // Panel açıkken arka plan kaymasın; klavye odağı panele geçsin, kapanınca geri dönsün
    const prevFocus = document.activeElement;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    return () => {
      window.removeEventListener("keydown", k);
      document.body.style.overflow = prevOverflow;
      prevFocus?.focus?.();
    };
  }, [onClose]);
  const stage = STAGES.find((s) => s[0] === t.stage);
  return (
    <div className="overlay" onClick={onClose}>
      <aside className="drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={t.name}>
        <button ref={closeRef} className="close" onClick={onClose} aria-label="Kapat">×</button>
        <div className={"stage-tag s-" + t.stage}>{stage ? stage[1] : "İzleniyor"}</div>
        <h2>{t.name}</h2>
        {t.aliases?.length > 0 && <p className="aliases">Diğer adları: {t.aliases.join(" · ")}</p>}
        <div className="kpis">
          <div><b>{t.channels_72h}</b><small>kanal (3 gün)</small></div>
          <div><b>{t.channels_14d}</b><small>kanal (14 gün)</small></div>
          <div><b>{t.momentum_72h}</b><small>momentum</small></div>
          <div><b><Accel x={t.acceleration} /></b><small>ivme</small></div>
        </div>
        <div className="track-btns" role="group" aria-label="Konu takibi">
          <button className={"chip" + (track?.status === "takipte" ? " on" : "")} aria-pressed={track?.status === "takipte"} onClick={() => toggle("takipte")}
            title="Bu konuyu izlemeye al: panonun üstündeki listede görünür">
            {track?.status === "takipte" ? "✓ Takipte" : "Takibe al"}
          </button>
          <button className={"chip cektim" + (track?.status === "cektim" ? " on" : "")} aria-pressed={track?.status === "cektim"} onClick={() => toggle("cektim")}
            title="Bu konuda video çektin: “Bugün ne çekmeli?” önerilerinden çıkar">
            {track?.status === "cektim" ? "✓ Çektim" : "Çektim"}
          </button>
          {track && <small className="tl-meta">İşaretlendi {ago(track.at)} · yalnız bu tarayıcıda saklanır</small>}
        </div>
        <Brief t={t} creatorVids={creatorVids} />
        {t.tr && (
          <>
            <h4>Türkçe'de durum <TrFlag tr={t.tr} /></h4>
            {t.tr.videos?.length > 0 ? (
              <ul className="tr-list">
                {t.tr.videos.map((v) => (
                  <li key={v.video_id}>
                    <a href={v.url} target="_blank" rel="noreferrer">
                      <span className="tl-title">{v.title}</span>
                      <span className="tl-meta">{v.channel} · {num(v.views)} izlenme · {ago(v.published_at)}</span>
                    </a>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="tr-empty">Son 30 günde Türkçe video bulunamadı. Arama: <code>{t.tr.query}</code> · kontrol {ago(t.tr.checked_at)}</p>
            )}
          </>
        )}
        {gallery.length > 0 && (
          <>
            <h4>Kapak galerisi: en çok aşan videolar önce</h4>
            <div className="gallery">
              {gallery.map((v) => (
                <a key={v.video_id} href={v.url} target="_blank" rel="noreferrer" title={`${v.title} · ${v.channel}`}>
                  <img src={v.thumbnail} alt={v.title} loading="lazy" />
                  <i className={heat(v.outlier)}>{times(v.outlier)}</i>
                </a>
              ))}
            </div>
          </>
        )}
        {creatorVids.length >= 6 && <PatternTable videos={creatorVids} title="Bu konudaki başlık kalıpları" />}
        <h4>Zaman çizelgesi: kim, ne zaman girdi?</h4>
        <ol className="timeline">
          {(t.videos ?? []).map((v) => (
            <li key={v.video_id} className={"c-" + v.category}>
              <time title={new Date(v.published_at).toLocaleString("tr-TR")}>{ago(v.published_at)}</time>
              <a href={v.url} target="_blank" rel="noreferrer">
                <span className="tl-title">{v.title}</span>
                <span className="tl-meta">
                  {v.channel}
                  {v.category === "resmi" ? <span className="flag off">Resmi</span>
                    : v.category === "anaakim" ? <span className="flag main">Ana akım</span>
                    : <span className={"tier t-" + v.channel_tier}>{TIER[v.channel_tier]}</span>}
                  <span className="cat">{CATEGORY[v.category]}</span>
                  · {num(v.views)} izlenme
                  {v.is_short && " · Shorts"}
                </span>
              </a>
              {v.outlier != null && <span className={"pill " + heat(v.outlier)}>{times(v.outlier)}</span>}
            </li>
          ))}
        </ol>
      </aside>
    </div>
  );
}

export default function Radar({ data, feed }) {
  const [open, setOpen] = useState(null);
  const close = useCallback(() => setOpen(null), []);
  const [showWatch, setShowWatch] = useState(false);
  const [tracked, setTrack] = useTracked();
  const by = (s) => data.items.filter((t) => t.stage === s);
  const watching = by("izleniyor");
  const fading = by("sonen");
  const [showFading, setShowFading] = useState(false);
  const byId = new Map(data.items.map((t) => [t.id, t]));
  const trackedList = Object.entries(tracked).sort((a, b) => (a[1].status === "cektim") - (b[1].status === "cektim") || b[1].at.localeCompare(a[1].at));

  return (
    <main>
      <details className="howto">
        <summary>Nasıl çalışır?</summary>
        <p>
          Konular, video başlıklarında ve açıklamanın ilk cümlesinde <b>son günlerde birden çok kanalda aniden sıklaşan</b> ifadelerden
          otomatik çıkarılır (etiketler sayılmaz). Sıralama: son 3 günün momentumu (her kanalın o konudaki en iyi videosunun kendi
          ortalamasına göre performansı, kanal başına bir kez). Yanlış birleşen veya gereksiz
          konular <code>config/topics.yaml</code> ile düzeltilebilir.
        </p>
        <dl>
          {STAGES.map(([k, label, desc]) => (
            <div key={k} className={"s-" + k}><dt><span className="dot" /> {label}</dt><dd>{desc}</dd></div>
          ))}
        </dl>
      </details>
      <SinceLast topics={data.items} feed={feed} onOpen={setOpen} />
      {trackedList.length > 0 && (
        <section className="tracked" aria-label="Takip ettiğin konular">
          <span className="row-label">Takibim</span>
          {trackedList.map(([id, s]) => {
            const t = byId.get(id);
            return (
              <button key={id} className={"chip" + (t ? "" : " gone")} onClick={() => t && setOpen(t)} disabled={!t}
                title={t ? `${s.status === "cektim" ? "Çektim" : "Takipte"} · işaretlendiğinde: ${stageName(s.stage)} · şimdi: ${stageName(t.stage)}` : "Bu konu artık radar listesinde yok"}>
                <TrackFlag s={s} /> {s.name}
                <small>{t ? (t.stage !== s.stage ? `${stageName(s.stage)} → ${stageName(t.stage)}` : stageName(t.stage)) : "listede yok"}</small>
              </button>
            );
          })}
        </section>
      )}
      <Picks items={data.items} onOpen={setOpen} tracked={tracked} />
      <div className="board">
        {STAGES.filter(([key]) => key !== "sonen").map(([key, label, desc]) => (
          <section key={key} className={"col s-" + key}>
            <header title={desc}>
              <span className="dot" /> {label} <small>{by(key).length}</small>
            </header>
            <p className="col-desc">{desc}</p>
            {by(key).length === 0 ? (
              <div className="col-empty">Şu an bu aşamada konu yok.</div>
            ) : (
              by(key).map((t) => <TopicCard key={t.id} t={t} onOpen={setOpen} track={tracked[t.id]} />)
            )}
          </section>
        ))}
      </div>

      {fading.length > 0 && (
        <section className="watch s-sonen">
          <button className="link" aria-expanded={showFading} onClick={() => setShowFading(!showFading)}>
            {showFading ? "▾" : "▸"} <span className="dot" /> Sönen konular ({fading.length}): ilgi düşüyor
          </button>
          {showFading && (
            <div className="fading-grid">
              {fading.map((t) => <TopicCard key={t.id} t={t} onOpen={setOpen} track={tracked[t.id]} />)}
            </div>
          )}
        </section>
      )}

      {watching.length > 0 && (
        <section className="watch">
          <button className="link" aria-expanded={showWatch} onClick={() => setShowWatch(!showWatch)}>
            {showWatch ? "▾" : "▸"} İzlenen diğer konular ({watching.length}): henüz bir aşamaya oturmayan adaylar
          </button>
          {showWatch && (
            <div className="watch-list">
              {watching.map((t) => (
                <button key={t.id} className="chip" onClick={() => setOpen(t)}>
                  {t.name} <small>{t.channels_14d} kanal</small>
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      {open && <TopicDetail t={open} onClose={close} track={tracked[open.id]} setTrack={setTrack} />}
    </main>
  );
}
