import { sql } from "@/lib/db.js";
import { nairobiDay } from "@/lib/http.js";

export const dynamic = "force-dynamic";

export async function GET(req) {
  const day = new URL(req.url).searchParams.get("day") || nairobiDay();
  const rows = await sql`
    SELECT m.id, m.home, m.away, m.league, m.kickoff, m.status, m.score_home, m.score_away, m.clock,
      m.odds_home, m.odds_draw, m.odds_away,
      (SELECT row_to_json(p) FROM predictions p WHERE p.match_id = m.id AND p.stage = 'initial') AS initial,
      (SELECT row_to_json(p) FROM predictions p WHERE p.match_id = m.id AND p.stage = 'live') AS live
    FROM matches m WHERE m.day = ${day} ORDER BY m.kickoff`;
  return Response.json({ day, matches: rows });
}