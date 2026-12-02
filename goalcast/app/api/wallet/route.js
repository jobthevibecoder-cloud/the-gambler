import { sql } from "@/lib/db.js";

export const dynamic = "force-dynamic";

export async function GET() {
  const [w] = await sql`SELECT balance FROM wallet WHERE id = 1`;
  const [rec] = await sql`
    SELECT count(*) FILTER (WHERE won) AS won, count(*) FILTER (WHERE NOT won) AS lost FROM (
      SELECT (COALESCE(lp.pick, ip.pick) =
        CASE WHEN m.score_home > m.score_away THEN 'home' WHEN m.score_home < m.score_away THEN 'away' ELSE 'draw' END) AS won
      FROM matches m
      LEFT JOIN predictions ip ON ip.match_id = m.id AND ip.stage = 'initial'
      LEFT JOIN predictions lp ON lp.match_id = m.id AND lp.stage = 'live'
      WHERE m.status = 'post' AND COALESCE(lp.pick, ip.pick) IS NOT NULL
    ) t`;
  const bets = await sql`
    SELECT b.id, b.stake, b.total_odds, b.status, b.payout, b.created_at,
      (SELECT json_agg(json_build_object('home', m.home, 'away', m.away, 'pick', l.pick, 'odds', l.odds,
        'result', l.result, 'status', m.status, 'sh', m.score_home, 'sa', m.score_away) ORDER BY l.id)
       FROM bet_legs l JOIN matches m ON m.id = l.match_id WHERE l.bet_id = b.id) AS legs
    FROM bets b ORDER BY b.id DESC LIMIT 30`;
  return Response.json({
    balance: Number(w?.balance ?? 0),
    won: Number(rec?.won ?? 0),
    lost: Number(rec?.lost ?? 0),
    bets,
  });
}