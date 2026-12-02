import { neon } from "@neondatabase/serverless";
const sql = neon(process.env.DATABASE_URL);
const START_BALANCE = 30;

await sql`CREATE TABLE IF NOT EXISTS runs (day date PRIMARY KEY, synced_at timestamptz DEFAULT now(), found int)`;

await sql`CREATE TABLE IF NOT EXISTS matches (
  id serial PRIMARY KEY, day date NOT NULL, espn_id text NOT NULL, league text NOT NULL,
  betika_id text, home text NOT NULL, away text NOT NULL, home_espn_id text, away_espn_id text,
  kickoff timestamptz, status text DEFAULT 'pre', score_home int, score_away int, clock text,
  initial_claim timestamptz, live_claim timestamptz, UNIQUE (espn_id, league)
)`;
await sql`ALTER TABLE matches ADD COLUMN IF NOT EXISTS odds_home numeric`;
await sql`ALTER TABLE matches ADD COLUMN IF NOT EXISTS odds_draw numeric`;
await sql`ALTER TABLE matches ADD COLUMN IF NOT EXISTS odds_away numeric`;

await sql`CREATE TABLE IF NOT EXISTS predictions (
  id serial PRIMARY KEY, match_id int REFERENCES matches(id) ON DELETE CASCADE, stage text NOT NULL,
  home_pct int, draw_pct int, away_pct int, pick text, analysis jsonb, created_at timestamptz DEFAULT now(),
  UNIQUE (match_id, stage)
)`;

await sql`CREATE TABLE IF NOT EXISTS wallet (id int PRIMARY KEY, balance numeric NOT NULL)`;
await sql`INSERT INTO wallet (id, balance) VALUES (1, ${START_BALANCE}) ON CONFLICT DO NOTHING`;

await sql`CREATE TABLE IF NOT EXISTS bets (
  id serial PRIMARY KEY, stake numeric NOT NULL, total_odds numeric NOT NULL,
  status text DEFAULT 'open', payout numeric DEFAULT 0, created_at timestamptz DEFAULT now()
)`;
await sql`CREATE TABLE IF NOT EXISTS bet_legs (
  id serial PRIMARY KEY, bet_id int REFERENCES bets(id) ON DELETE CASCADE,
  match_id int REFERENCES matches(id), pick text NOT NULL, odds numeric NOT NULL, result text DEFAULT 'open'
)`;

console.log("Neon tables ready.");