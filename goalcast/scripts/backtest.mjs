import fs from "node:fs";

const KEY = process.env.NVIDIA_API_KEY;
if (!KEY) { console.error("NVIDIA_API_KEY missing. Run with: node --env-file=.env scripts/backtest.mjs"); process.exit(1); }

const args = Object.fromEntries(
  process.argv.slice(2).map((a) => { const [k, v] = a.replace(/^--/, "").split("="); return [k, v ?? "true"]; })
);
const FROM = args.from || "2026-11-01";
const TO = args.to || "2026-11-30";
const MAX_PER_DAY = Number(args["max-per-day"] || 0);
const CONC = Number(args.concurrency || 2);

const TOP = ["eng.1","eng.2","esp.1","ita.1","ger.1","fra.1","ned.1","por.1","bel.1","sco.1","tur.1","usa.1","mex.1","bra.1","arg.1","uefa.champions","uefa.europa","uefa.europa.conf"];
const ALL = [...TOP,"eng.3","eng.4","eng.fa","eng.league_cup","esp.2","esp.copa_del_rey","ita.2","ita.coppa_italia","ger.2","ger.dfb_pokal","fra.2","fra.coupe_de_france","gre.1","rus.1","aut.1","sui.1","den.1","nor.1","swe.1","pol.1","cze.1","cro.1","ukr.1","col.1","chi.1","uru.1","per.1","ecu.1","jpn.1","kor.1","chn.1","aus.1","sau.1","ind.1","rsa.1","egy.1","mar.1","alg.1","tun.1","nga.1","gha.1","conmebol.libertadores","conmebol.sudamericana","concacaf.champions","caf.champions","afc.champions","fifa.friendly","uefa.nations"];
const LEAGUES = args.leagues === "all" ? ALL : args.leagues ? args.leagues.split(",") : TOP;

const SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer";
const NV_URL = "https://integrate.api.nvidia.com/v1/chat/completions";
const MODEL = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning";

const SYSTEM = `You are a football match analyst. You receive a data packet for one match (Team A = home, Team B = away): last 10 matches before this game, squad, lineup and formation.
For each team assess: strength, form and past performance, formation, the players expected to play with a rating out of 10 and each player's strength and weakness.
Then split 100% between home win, draw and away win.
Reply with JSON only, in this shape:
{"home":{"strength":"","form":"","formation":"","summary":"","key_players":[{"name":"","rating":0,"strength":"","weakness":""}]},
"away":{"strength":"","form":"","formation":"","summary":"","key_players":[{"name":"","rating":0,"strength":"","weakness":""}]},
"home_pct":0,"draw_pct":0,"away_pct":0,"reasoning":""}`;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const G = (s) => `\x1b[32m${s}\x1b[0m`, R = (s) => `\x1b[31m${s}\x1b[0m`, D = (s) => `\x1b[90m${s}\x1b[0m`, B = (s) => `\x1b[1m${s}\x1b[0m`;

async function getJson(url, tries = 3) {
  for (let i = 1; i <= tries; i++) {
    try {
      const r = await fetch(url, { headers: { "user-agent": "Mozilla/5.0 goalcast" } });
      if (!r.ok) throw new Error(r.status);
      return await r.json();
    } catch { if (i === tries) return null; await sleep(500 * i); }
  }
}

async function pool(items, n, fn) {
  let i = 0;
  await Promise.all(Array.from({ length: n }, async () => { while (i < items.length) await fn(items[i++]); }));
}

const num = (s) => Number(s && typeof s === "object" ? s.value ?? s.displayValue : s);

function parse(ev, league) {
  const c = ev.competitions?.[0];
  const h = c?.competitors?.find((x) => x.homeAway === "home");
  const a = c?.competitors?.find((x) => x.homeAway === "away");
  return {
    id: String(ev.id), league, date: ev.date,
    done: !!(c?.status?.type?.completed ?? ev.status?.type?.completed),
    home: { id: String(h?.team?.id), name: h?.team?.displayName, score: num(h?.score) },
    away: { id: String(a?.team?.id), name: a?.team?.displayName, score: num(a?.score) },
  };
}

const schedCache = new Map(), rosterCache = new Map();

async function last10(league, teamId, before) {
  const k = league + ":" + teamId;
  if (!schedCache.has(k)) schedCache.set(k, await getJson(`${SITE}/${league}/teams/${teamId}/schedule`));
  return ((schedCache.get(k)?.events) || [])
    .filter((e) => new Date(e.date) < before && (e.competitions?.[0]?.status?.type?.completed ?? e.status?.type?.completed))
    .sort((x, y) => new Date(x.date) - new Date(y.date))
    .slice(-10)
    .map((e) => {
      const c = e.competitions[0].competitors;
      const me = c.find((x) => String(x.team?.id) === String(teamId));
      const op = c.find((x) => x !== me);
      const gf = num(me?.score), ga = num(op?.score);
      return { date: String(e.date).slice(0, 10), venue: me?.homeAway, opponent: op?.team?.displayName, score: `${gf}-${ga}`, result: gf > ga ? "W" : gf < ga ? "L" : "D" };
    });
}

async function squad(league, teamId) {
  const k = league + ":" + teamId;
  if (!rosterCache.has(k)) rosterCache.set(k, await getJson(`${SITE}/${league}/teams/${teamId}/roster`));
  return ((rosterCache.get(k)?.athletes) || []).flatMap((a) => a.items || [a]).slice(0, 30)
    .map((p) => ({ name: p.displayName, pos: p.position?.abbreviation, age: p.age }));
}

async function lineups(league, id) {
  const sum = await getJson(`${SITE}/${league}/summary?event=${id}`);
  return (sum?.rosters || []).map((r) => ({
    side: r.homeAway, formation: r.formation,
    starters: (r.roster || []).filter((p) => p.starter).map((p) => ({ name: p.athlete?.displayName, pos: p.position?.abbreviation })),
  }));
}

async function ask(packet, attempt = 1) {
  const r = await fetch(NV_URL, {
    method: "POST",
    headers: { Authorization: `Bearer ${KEY}`, Accept: "application/json", "content-type": "application/json" },
    body: JSON.stringify({
      model: MODEL,
      messages: [{ role: "system", content: SYSTEM }, { role: "user", content: JSON.stringify(packet) }],
      max_tokens: 8000, reasoning_budget: 4096, temperature: 0.6, top_p: 0.95, stream: false,
    }),
  });
  if ((r.status === 429 || r.status >= 500) && attempt < 4) { await sleep(8000 * attempt); return ask(packet, attempt + 1); }
  const j = await r.json();
  if (!r.ok) throw new Error(JSON.stringify(j).slice(0, 200));
  const text = (j.choices?.[0]?.message?.content || "").replace(/<think>[\s\S]*?<\/think>/g, "");
  const o = JSON.parse(text.slice(text.indexOf("{"), text.lastIndexOf("}") + 1));
  let h = +o.home_pct || 0, d = +o.draw_pct || 0, a = +o.away_pct || 0;
  const t = h + d + a || 1;
  h = Math.round((h * 100) / t); d = Math.round((d * 100) / t); a = 100 - h - d;
  return { h, d, a, pick: h >= d && h >= a ? "home" : a >= d ? "away" : "draw" };
}

// ---------- results file (resume support) ----------
fs.mkdirSync("backtest-results", { recursive: true });
const FILE = `backtest-results/${FROM}_to_${TO}.jsonl`;
const all = [];
const done = new Set();
if (fs.existsSync(FILE)) {
  for (const line of fs.readFileSync(FILE, "utf8").split("\n").filter(Boolean)) {
    const r = JSON.parse(line); all.push(r); done.add(r.key);
  }
  console.log(D(`Resuming: ${all.length} matches already done in ${FILE}`));
}

const days = [];
for (let d = new Date(FROM + "T00:00:00Z"); d <= new Date(TO + "T00:00:00Z"); d = new Date(d.getTime() + 86400000))
  days.push(d.toISOString().slice(0, 10));

const seen = new Set();
const stat = (arr) => { const n = arr.length, ok = arr.filter((x) => x.ok).length; return `${ok}/${n} (${n ? Math.round((ok / n) * 100) : 0}%)`; };

console.log(B(`\nBacktest ${FROM} → ${TO} | leagues: ${LEAGUES.length} | model: ${MODEL}\n`));

for (const day of days) {
  const ymd = day.replaceAll("-", "");
  const evs = [];
  await pool(LEAGUES, 10, async (l) => {
    const j = await getJson(`${SITE}/${l}/scoreboard?dates=${ymd}`);
    for (const e of j?.events || []) evs.push(parse(e, l));
  });
  let todo = evs
    .filter((e) => e.done && Number.isFinite(e.home.score) && Number.isFinite(e.away.score))
    .filter((e) => { const k = e.league + ":" + e.id; if (seen.has(k)) return false; seen.add(k); return true; })
    .sort((a, b) => new Date(a.date) - new Date(b.date));
  if (MAX_PER_DAY) todo = todo.slice(0, MAX_PER_DAY);

  console.log(B(`\n=== ${day} === ${todo.length} finished matches`));
  const dayRes = all.filter((r) => r.day === day);

  await pool(todo, CONC, async (e) => {
    const key = e.league + ":" + e.id;
    if (done.has(key)) return;
    const before = new Date(e.date);
    const label = `${e.home.name} ${e.home.score}-${e.away.score} ${e.away.name}`;
    try {
      const [hf, af, hs, as, lu] = await Promise.all([
        last10(e.league, e.home.id, before), last10(e.league, e.away.id, before),
        squad(e.league, e.home.id), squad(e.league, e.away.id), lineups(e.league, e.id),
      ]);
      const p = await ask({
        match: { teamA_home: e.home.name, teamB_away: e.away.name, league: e.league, kickoff: e.date },
        teamA: { last10: hf, squad: hs }, teamB: { last10: af, squad: as }, lineups: lu,
      });
      const actual = e.home.score > e.away.score ? "home" : e.home.score < e.away.score ? "away" : "draw";
      const rec = { key, day, league: e.league, home: e.home.name, away: e.away.name, sh: e.home.score, sa: e.away.score, hp: p.h, dp: p.d, ap: p.a, pick: p.pick, actual, ok: p.pick === actual };
      fs.appendFileSync(FILE, JSON.stringify(rec) + "\n");
      all.push(rec); dayRes.push(rec); done.add(key);
      console.log(`${rec.ok ? G("✓") : R("✗")} ${D(e.league.padEnd(15))} ${label} ${D("|")} H${p.h} D${p.d} A${p.a} → ${B(p.pick)} ${D("| actual:")} ${actual}`);
    } catch (err) {
      console.log(`${R("!")} ${D(e.league.padEnd(15))} ${label} ${D("| skipped: " + err.message)}`);
    }
  });

  if (dayRes.length) console.log(D(`   day result: ${stat(dayRes)} correct`));
}

// ---------- final summary ----------
console.log(B("\n================ SUMMARY ================"));
if (!all.length) { console.log("No matches were predicted."); process.exit(0); }
console.log(`Matches predicted : ${all.length}`);
console.log(`Correct           : ${stat(all)}`);
console.log(`Always-home baseline : ${stat(all.map((x) => ({ ok: x.actual === "home" })))}`);
console.log(B("\nBy pick"));
for (const k of ["home", "draw", "away"]) console.log(`  ${k.padEnd(5)} picked ${String(all.filter((x) => x.pick === k).length).padStart(4)} | correct ${stat(all.filter((x) => x.pick === k && true))}`);
console.log(B("\nBy confidence (top %)"));
const top = (x) => Math.max(x.hp, x.dp, x.ap);
for (const [name, f] of [["60%+", (x) => top(x) >= 60], ["45-59%", (x) => top(x) >= 45 && top(x) < 60], ["under 45%", (x) => top(x) < 45]])
  console.log(`  ${name.padEnd(10)} ${stat(all.filter(f))}`);
console.log(B("\nBy league"));
for (const l of [...new Set(all.map((x) => x.league))]) console.log(`  ${l.padEnd(18)} ${stat(all.filter((x) => x.league === l))}`);
console.log(B("\nBy day"));
for (const d of [...new Set(all.map((x) => x.day))].sort()) console.log(`  ${d}  ${stat(all.filter((x) => x.day === d))}`);
console.log(D(`\nAll results saved to ${FILE}`));