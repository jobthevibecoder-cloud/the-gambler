"use client";
import { useEffect, useMemo, useState } from "react";

const eat = (d) => new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Nairobi" }).format(d);
const money = (n) => "KSh " + Number(n || 0).toLocaleString("en-KE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const LABEL = { home: "1", draw: "X", away: "2" };

function left(ms) {
  if (ms <= 0) return "starting";
  const s = Math.floor(ms / 1000), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
  return `${h ? h + "h " : ""}${m}m ${String(x).padStart(2, "0")}s`;
}

function Bars({ p, home, away, two }) {
  if (!p) return <div className="muted">waiting for prediction…</div>;
  return (
    <div>
      <div className="bar">
        <i className="h" style={{ width: p.home_pct + "%" }} />
        {!two && <i className="d" style={{ width: p.draw_pct + "%" }} />}
        <i className="a" style={{ width: p.away_pct + "%" }} />
      </div>
      <div className="legend">
        <span>{home} {p.home_pct}%</span>
        {!two && <span>Draw {p.draw_pct}%</span>}
        <span>{away} {p.away_pct}%</span>
      </div>
    </div>
  );
}

function Team({ name, t }) {
  if (!t) return null;
  return (
    <div>
      <strong>{name}</strong> <span className="muted">{t.formation}</span>
      <div className="muted">{t.strength}</div>
      <div className="muted">Form: {t.form}</div>
      {(t.key_players || []).map((p, i) => (
        <div className="player" key={i}><b>{p.name}</b> · {p.rating}/10<div className="muted">+ {p.strength} | − {p.weakness}</div></div>
      ))}
    </div>
  );
}

function Player({ name, t }) {
  if (!t) return null;
  return (
    <div>
      <strong>{name}</strong>
      <div className="muted">{t.strength}</div>
      <div className="muted">Form: {t.form}</div>
      <div className="muted">Surface: {t.surface_fit}</div>
      <div className="muted">+ {t.strengths} | − {t.weaknesses}</div>
    </div>
  );
}

function Match({ m, now, slip, toggle }) {
  const tennis = m.sport === "tennis";
  const keys = tennis ? ["home", "away"] : ["home", "draw", "away"];
  const ko = new Date(m.kickoff);
  const ia = m.initial?.analysis, la = m.live?.analysis;
  const final = m.live?.pick || m.initial?.pick;
  const koTime = ko.toLocaleTimeString("en-GB", { timeZone: "Africa/Nairobi", hour: "2-digit", minute: "2-digit" });
  const canBet = m.status === "pre" && ko > now;
  const actual = m.status === "post"
    ? (m.winner || (m.score_home > m.score_away ? "home" : m.score_home < m.score_away ? "away" : "draw")) : null;
  const sel = slip.find((s) => s.matchId === m.id)?.pick;
  const oddsOf = { home: m.odds_home, draw: m.odds_draw, away: m.odds_away };
  const title = tennis ? [m.info?.tournament, m.info?.round].filter(Boolean).join(" · ") || m.league.toUpperCase() : m.league;

  return (
    <div className="card">
      <div className="top">
        <span>{tennis ? "🎾" : "⚽"} {title}</span>
        <span>
          {m.status === "in" ? <span className="live">● LIVE {tennis ? "" : m.clock}</span>
            : m.status === "post" ? <>Full time {actual && final && <span className={"tag " + (actual === final ? "won" : "lost")}>{actual === final ? "predicted ✓" : "missed ✗"}</span>}</>
            : <><span>{koTime} EAT</span> · <span className="timer">{tennis ? "≈ " : ""}{left(ko - now)}</span></>}
        </span>
      </div>
      <div className="teams">
        <span>{m.home}</span>
        <span className="score">{m.status === "pre" ? "vs" : `${m.score_home ?? 0} - ${m.score_away ?? 0}`}</span>
        <span>{m.away}</span>
      </div>
      {tennis && m.status !== "pre" && m.clock && <div className="setline">{m.clock}</div>}

      <div className="label">Initial prediction</div>
      <Bars p={m.initial} home={m.home} away={m.away} two={tennis} />
      <div className="label">{tennis ? "After the first set" : "At 70 minutes"}</div>
      <Bars p={m.live} home={m.home} away={m.away} two={tennis} />

      <div className="odds" style={{ gridTemplateColumns: `repeat(${keys.length}, 1fr)` }}>
        {keys.map((k) => (
          <button key={k} className={"odd" + (sel === k ? " sel" : "") + (final === k ? " pred" : "")}
            disabled={!canBet || !(oddsOf[k] > 1)} onClick={() => toggle(m, k)}>
            <small>{LABEL[k]}{final === k ? " · model pick" : ""}</small>{oddsOf[k] > 1 ? Number(oddsOf[k]).toFixed(2) : "–"}
          </button>
        ))}
      </div>

      {(ia || la) && (
        <details>
          <summary>Analysis</summary>
          {ia && (<>
            <div className="cols">
              {tennis ? <><Player name={m.home} t={ia.player1} /><Player name={m.away} t={ia.player2} /></>
                      : <><Team name={m.home} t={ia.home} /><Team name={m.away} t={ia.away} /></>}
            </div>
            <p className="muted">{ia.reasoning}</p>
          </>)}
          {la && (<>
            <div className="label">Live read</div>
            {tennis
              ? <div className="muted">Leading: {la.leading} · Momentum: {la.momentum}</div>
              : <><div className="muted">Leading: {la.leading} · Possession: {la.possession}</div>
                  <div className="muted">On pitch: {la.players_on_pitch} · Red cards: {la.red_cards}</div></>}
            <ul className="muted">{(la.factors || []).map((f, i) => <li key={i}>{f}</li>)}</ul>
            <p className="muted">{la.reasoning}</p>
          </>)}
        </details>
      )}
    </div>
  );
}

export default function Page() {
  const [day, setDay] = useState(eat(new Date()));
  const [matches, setMatches] = useState(null);
  const [wallet, setWallet] = useState({ balance: 0, record: {}, bets: [] });
  const [sport, setSport] = useState("all");
  const [tab, setTab] = useState("all");
  const [now, setNow] = useState(new Date());
  const [slip, setSlip] = useState([]);
  const [stake, setStake] = useState(10);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [bump, setBump] = useState(0);

  useEffect(() => { const t = setInterval(() => setNow(new Date()), 1000); return () => clearInterval(t); }, []);

  const loadWallet = async () => {
    const j = await (await fetch("/api/wallet", { cache: "no-store" })).json();
    setWallet((w) => { if (j.balance > w.balance) setBump((b) => b + 1); return j; });
  };

  useEffect(() => {
    let stop = false;
    const load = async () => {
      const j = await (await fetch(`/api/matches?day=${day}`, { cache: "no-store" })).json();
      if (!stop) setMatches(j.matches);
      loadWallet();
    };
    load();
    const t = setInterval(load, 30000);
    return () => { stop = true; clearInterval(t); };
  }, [day]);

  const toggle = (m, pick) =>
    setSlip((s) => {
      const cur = s.find((x) => x.matchId === m.id);
      const rest = s.filter((x) => x.matchId !== m.id);
      if (cur && cur.pick === pick) return rest;
      const odds = Number({ home: m.odds_home, draw: m.odds_draw, away: m.odds_away }[pick]);
      return [...rest, { matchId: m.id, pick, odds, home: m.home, away: m.away, sport: m.sport }];
    });

  const totalOdds = useMemo(() => slip.reduce((a, l) => a * l.odds, 1), [slip]);
  const potential = slip.length ? stake * totalOdds : 0;

  const all = matches || [];
  const counts = { all: all.length, football: all.filter((m) => m.sport !== "tennis").length, tennis: all.filter((m) => m.sport === "tennis").length };
  const inSport = all.filter((m) => sport === "all" ? true : sport === "tennis" ? m.sport === "tennis" : m.sport !== "tennis");
  const liveCount = inSport.filter((m) => m.status === "in").length;
  const shown = inSport.filter((m) => tab === "all" ? true : tab === "live" ? m.status === "in" : tab === "upcoming" ? m.status === "pre" : m.status === "post");

  const rec = wallet.record || {};
  const pickRec = (s) => rec[s] || { won: 0, lost: 0 };
  const won = sport === "all" ? pickRec("football").won + pickRec("tennis").won : pickRec(sport).won;
  const lost = sport === "all" ? pickRec("football").lost + pickRec("tennis").lost : pickRec(sport).lost;

  const place = async () => {
    setBusy(true); setErr("");
    const r = await fetch("/api/bet", { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ stake, legs: slip.map((s) => ({ matchId: s.matchId, pick: s.pick })) }) });
    const j = await r.json();
    setBusy(false);
    if (!r.ok) return setErr(j.error || "Failed");
    setSlip([]); loadWallet();
  };

  return (
    <div className="wrap">
      <header>
        <h1>⚽🎾 Goalcast</h1>
        <input type="date" value={day} onChange={(e) => setDay(e.target.value)} />
      </header>

      <div className="stats">
        <div className="stat bal"><small>Virtual balance</small><b key={bump} className={bump ? "up" : ""}>{money(wallet.balance)}</b></div>
        <div className="stat"><small>Live now</small><b>{liveCount}</b></div>
        <div className="stat"><small>Predictions won</small><b style={{ color: "var(--green)" }}>{won}</b></div>
        <div className="stat"><small>Predictions lost</small><b style={{ color: "var(--red)" }}>{lost}</b></div>
        <div className="stat"><small>Open bets</small><b>{wallet.bets.filter((b) => b.status === "open").length}</b></div>
      </div>

      <div className="layout">
        <div>
          <div className="tabs">
            {[["all", "All sports"], ["football", "⚽ Football"], ["tennis", "🎾 Tennis"]].map(([k, l]) => (
              <button key={k} className={"tab" + (sport === k ? " on" : "")} onClick={() => setSport(k)}>{l} ({counts[k]})</button>
            ))}
          </div>
          <div className="tabs">
            {[["all", "All"], ["live", "Live"], ["upcoming", "Upcoming"], ["done", "Finished"]].map(([k, l]) => (
              <button key={k} className={"tab" + (tab === k ? " on" : "")} onClick={() => setTab(k)}>{l}</button>
            ))}
          </div>
          {matches === null && <p className="muted">Loading…</p>}
          {matches && shown.length === 0 && <p className="muted">Nothing here yet.</p>}
          {shown.map((m) => <Match key={m.id} m={m} now={now} slip={slip} toggle={toggle} />)}
        </div>

        <div>
          <div className="slip">
            <h2>Betslip ({slip.length})</h2>
            {slip.length === 0 && <div className="muted">Tap an odd on a match to add it.</div>}
            {slip.map((l) => (
              <div className="leg" key={l.matchId}>
                <div><b>{l.sport === "tennis" ? "🎾" : "⚽"} {l.home} vs {l.away}</b><div className="muted">Pick: {LABEL[l.pick]} ({l.pick}) @ {l.odds.toFixed(2)}</div></div>
                <button onClick={() => setSlip((s) => s.filter((x) => x.matchId !== l.matchId))}>✕</button>
              </div>
            ))}
            {slip.length > 0 && (<>
              <div className="row"><span>Total odds</span><b>{totalOdds.toFixed(2)}</b></div>
              <div className="row"><span>Stake</span><input type="number" min="1" value={stake} onChange={(e) => setStake(Number(e.target.value))} style={{ width: 100 }} /></div>
              <div className="row"><span>Potential win</span><b style={{ color: "var(--green)" }}>{money(potential)}</b></div>
              <button className="place" disabled={busy || !(stake > 0) || stake > wallet.balance} onClick={place}>Place bet</button>
              {err && <div className="err">{err}</div>}
            </>)}
          </div>

          <div className="mybets">
            <h2>My bets</h2>
            {wallet.bets.length === 0 && <div className="muted">No bets yet.</div>}
            {wallet.bets.map((b) => (
              <div className="bet" key={b.id}>
                <div className="row" style={{ margin: 0 }}>
                  <span>Stake {money(b.stake)} @ {Number(b.total_odds).toFixed(2)}</span>
                  <span className={"tag " + b.status}>{b.status === "won" ? "won +" + money(b.payout) : b.status}</span>
                </div>
                {(b.legs || []).map((l, i) => (
                  <div className="muted" key={i}>
                    {l.sport === "tennis" ? "🎾" : "⚽"} {l.home} vs {l.away} · {LABEL[l.pick]} @ {Number(l.odds).toFixed(2)}
                    {l.status !== "pre" && ` · ${l.sh ?? 0}-${l.sa ?? 0}`}
                    {l.result !== "open" && <span className={"tag " + l.result} style={{ marginLeft: 6 }}>{l.result}</span>}
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}