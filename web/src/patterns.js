// Başlık kalıpları: hangi başlık biçimi kanal normalini daha çok aşıyor? Kural tabanlı (yapay zeka yok).
// Her kalıp için: kaç video, bu videoların medyan outlier'ı, setin geri kalanına göre fark.

const ACRONYMS = new Set(["NVIDIA", "OPENAI", "CHATGPT", "AGENT", "AGENTS", "GITHUB", "API", "APIS", "LLMS", "SHORTS", "LIVE", "NEWS", "MINIMAX", "LLVM", "GEMINI", "CLAUDE", "QWEN", "GROK", "KIMI", "DEEPSEEK", "CUDA", "JSON", "HTML"]);

export const PATTERNS = [
  ["vs", "Karşılaştırma (X vs Y)", (t) => /\b(vs\.?|versus)\b/i.test(t)],
  ["tested", "Denedim / test ettim", (t) => /\bi (tested|tried|used|let|gave|asked|compared)\b|\btested\b/i.test(t)],
  ["built", "Yaptım / kurdum", (t) => /\bi (built|made|created|automated)\b/i.test(t)],
  ["news", "Haber (just dropped, is here)", (t) => /\bjust (dropped|released|launched|announced|changed|got|killed)\b|\b(is|are) (here|out)\b/i.test(t)],
  ["howto", "Rehber (how to, tutorial)", (t) => /\bhow to\b|\btutorial\b|\bguide\b|\bstep[- ]by[- ]step\b|\bfor beginners\b/i.test(t)],
  ["minutes", "Süre vaadi (in N minutes)", (t) => /\bin \d+ (sec|second|seconds|min|mins|minutes|hours?)\b/i.test(t)],
  ["list", "Sayılı liste (10 …)", (t) => /^\s*\d+\s|\b\d+ (ways|tips|tools|things|features|hidden|reasons|apps|prompts|use cases|skills|mistakes)\b/i.test(t)],
  ["question", "Soru başlık (?)", (t) => /\?/.test(t)],
  ["hype", "Abartı (insane, crazy)", (t) => /\b(insane|crazy|wild|shocking|unbelievable|mind[- ]?blowing|game[- ]?changer|incredible|massive|huge)\b/i.test(t)],
  ["free", "Ücretsiz", (t) => /\bfree\b/i.test(t)],
  ["warning", "Uyarı (stop, don't, never)", (t) => /\b(stop|don'?t|warning|never|mistakes?|wrong)\b/i.test(t)],
  ["caps", "BÜYÜK HARF vurgu", (t) => (t.match(/\b[A-Z]{4,}\b/g) || []).some((w) => !ACRONYMS.has(w))],
];

const med = (xs) => {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

// videos: [{title, outlier}] -> [{key, label, n, median, rest, lift}] (en az minN video, farka göre)
export function titlePatterns(videos, minN = 2) {
  const vs = videos.filter((v) => v.outlier != null && v.title);
  const all = med(vs.map((v) => v.outlier));
  return PATTERNS.map(([key, label, test]) => {
    const hit = vs.filter((v) => test(v.title));
    const rest = vs.filter((v) => !test(v.title));
    const m = med(hit.map((v) => v.outlier));
    const r = med(rest.map((v) => v.outlier));
    return { key, label, n: hit.length, share: vs.length ? hit.length / vs.length : 0, median: m, rest: r, lift: m != null && (r ?? all) ? m / (r ?? all) : null };
  })
    .filter((p) => p.n >= minN)
    .sort((a, b) => (b.lift ?? 0) - (a.lift ?? 0));
}
