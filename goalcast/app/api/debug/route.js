import { sql } from "@/lib/db.js";
import { nairobiDay, ymd } from "@/lib/http.js";
import { fetchBetikaToday } from "@/lib/betika.js";
import { scoreboard } from "@/lib/espn.js";
import { pair } from "@/lib/matching.js";

export const maxDuration = 120;
export const dynamic = "force-dynamic";

export async function GET() {
  const day = nairobiDay();
  await sql`DELETE FROM runs WHERE day = ${day}`;
  const out = { day };

  try {
    const url = `https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard?dates=${ymd(0)}`;
    const r = await fetch(url, { headers: { "user-agent": "Mozilla/5.0 goalcast" }, cache: "no-store" });
    out.espnTest = { url, status: r.status, body: (await r.text()).slice(0, 200) };
  } catch (e) { out.espnTest = { error: e.message }; }

  let betika = [], events = [];
  try { betika = await fetchBetikaToday(day); } catch (e) { out.betikaError = e.message; }
  try { events = await scoreboard(); } catch (e) { out.espnError = e.message; }
  out.betikaCount = betika.length;
  out.espnCount = events.length;
  out.linked = pair(betika, events).length;
  out.betikaSample = betika.slice(0, 8).map((b) => `${b.home} vs ${b.away} | ${b.kickoff.toISOString()}`);
  out.espnSample = events.slice(0, 8).map((e) => `${e.home.name} vs ${e.away.name} | ${e.kickoff} | ${e.league}`);
  return Response.json(out);
}