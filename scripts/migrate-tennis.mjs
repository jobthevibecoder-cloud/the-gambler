import { neon } from "@neondatabase/serverless";
const sql = neon(process.env.DATABASE_URL);

await sql`ALTER TABLE matches ADD COLUMN IF NOT EXISTS sport text DEFAULT 'football'`;
await sql`ALTER TABLE matches ADD COLUMN IF NOT EXISTS winner text`;
await sql`ALTER TABLE matches ADD COLUMN IF NOT EXISTS info jsonb`;
await sql`CREATE TABLE IF NOT EXISTS settings (key text PRIMARY KEY, value text)`;
await sql`CREATE TABLE IF NOT EXISTS tennis_results (
  id serial PRIMARY KEY, tour text NOT NULL, espn_id text NOT NULL, day date NOT NULL,
  p1_id text, p1 text, p2_id text, p2 text, winner_id text, score text, tournament text,
  UNIQUE (tour, espn_id)
)`;
console.log("Tennis tables ready.");