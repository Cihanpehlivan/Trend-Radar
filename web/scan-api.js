// "Şimdi tara" düğmesi için yerel uç nokta. Yalnızca `npx vite` (Radarı Aç) ile çalışırken vardır;
// statik derlemede (npm run build) yoktur, düğme o zaman görünmez.
//
//   GET  /api/scan  -> { running, trigger, started_at, last, cooldown_s }
//   POST /api/scan  -> taramayı arka planda başlatır (scripts/hourly.sh, SCAN_TRIGGER=manual)
//
// Güvenlik: POST yalnızca bu sayfadan gelir (özel başlık + Origin kontrolü), girdi almaz,
// sabit bir betiği çalıştırır. Kota boşa gitmesin diye iki tarama arası en az COOLDOWN_S saniye.
import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const LOCK = join(ROOT, "data", "scan.lock");
const LAST = join(ROOT, "data", "last-scan.json");
const SCRIPT = join(ROOT, "scripts", "hourly.sh");
const COOLDOWN_S = 5 * 60;
// Windows'ta Git Bash kullanılır ("bash" adı WSL'e gidebilir, o yüzden tam yol).
const GIT_BASH = "C:/Program Files/Git/bin/bash.exe";
const BASH = process.platform === "win32" ? (existsSync(GIT_BASH) ? GIT_BASH : "bash") : "/bin/bash";

const read = (p) => {
  try {
    return readFileSync(p, "utf8").trim();
  } catch {
    return null;
  }
};

let spawnedAt = 0; // betik başlayıp kilidi alana kadar geçen kısa süre için

function status() {
  const running = existsSync(LOCK) || Date.now() - spawnedAt < 10_000;
  let last = null;
  try {
    last = JSON.parse(read(LAST));
  } catch {}
  // Bekleme yalnızca başarılı taramadan sonra: hata olduysa hemen yeniden denenebilsin
  const since = last?.ok && last?.finished_at ? (Date.now() - Date.parse(last.finished_at)) / 1000 : Infinity;
  return {
    running,
    trigger: running ? read(join(LOCK, "trigger")) || "manual" : null,
    started_at: running ? read(join(LOCK, "started_at")) : null,
    last,
    cooldown_s: Math.max(0, Math.ceil(COOLDOWN_S - since)),
  };
}

function sameOrigin(req) {
  const origin = req.headers.origin;
  if (!origin) return true; // tarayıcı aynı kaynaktan GET/POST'ta bazen göndermez
  try {
    const u = new URL(origin);
    return ["localhost", "127.0.0.1", "[::1]"].includes(u.hostname) && u.host === req.headers.host;
  } catch {
    return false;
  }
}

function send(res, code, body) {
  res.statusCode = code;
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.setHeader("Cache-Control", "no-store");
  res.end(JSON.stringify(body));
}

export default function scanApi() {
  return {
    name: "trend-radar-scan-api",
    configureServer(server) {
      server.middlewares.use("/api/scan", (req, res) => {
        if (req.method === "GET") return send(res, 200, status());
        if (req.method !== "POST") return send(res, 405, { error: "Yalnızca GET ve POST." });
        if (req.headers["x-trend-radar"] !== "1" || !sameOrigin(req)) return send(res, 403, { error: "İzin yok." });

        const s = status();
        if (s.running) return send(res, 409, { ...s, error: "Zaten bir tarama sürüyor." });
        if (s.cooldown_s > 0) return send(res, 429, { ...s, error: `Son tarama çok yeni. ${s.cooldown_s} sn sonra tekrar dene.` });

        const child = spawn(BASH, [SCRIPT], {
          cwd: ROOT,
          env: { ...process.env, SCAN_TRIGGER: "manual" },
          detached: true, // Terminal kapansa da tarama yarıda kalmasın
          stdio: "ignore",
        });
        child.unref();
        spawnedAt = Date.now();
        return send(res, 202, status());
      });
    },
  };
}
