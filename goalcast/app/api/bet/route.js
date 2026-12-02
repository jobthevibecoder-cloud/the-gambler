import { sql } from "@/lib/db.js";

export const dynamic = "force-dynamic";
const col = { home: "odds_home", draw: "odds_draw", away: "odds_away" };

export async function POST(req) {
  const { stake, legs } = await req.json();
  const s = Number(stake);
  if (!(s > 0) || !Array.isArray(legs) || !legs.length) return Response.json({ error: "Invalid bet" }, { status: 400 });

  const ids = legs.map((l) => Number(l.matchId));
  const rows = await sql`SELECT id, status, kickoff, odds_home, odds_draw, odds_away FROM matches WHERE id = ANY(${ids})`;
  if (rows.length !== ids.length) return Response.json({ error: "Match not found" }, { status: 400 });

  let total = 1;
  const priced = [];
  for (const l of legs) {
    const m = rows.find((r) => r.id === Number(l.matchId));
    const o = Number(m?.[col[l.pick]]);
    if (!m || m.status !== "pre" || new Date(m.kickoff) <= new Date() || !(o > 1))
      return Response.json({ error: "A match in your slip has started or has no odds" }, { status: 400 });
    total *= o;
    priced.push({ matchId: m.id, pick: l.pick, odds: o });
  }

  const paid = await sql`UPDATE wallet SET balance = balance - ${s} WHERE id = 1 AND balance >= ${s} RETURNING balance`;
  if (!paid.length) return Response.json({ error: "Not enough balance" }, { status: 400 });

  const [bet] = await sql`INSERT INTO bets (stake, total_odds) VALUES (${s}, ${Math.round(total * 100) / 100}) RETURNING id`;
  for (const p of priced)
    await sql`INSERT INTO bet_legs (bet_id, match_id, pick, odds) VALUES (${bet.id}, ${p.matchId}, ${p.pick}, ${p.odds})`;

  return Response.json({ ok: true, balance: Number(paid[0].balance), betId: bet.id });
}