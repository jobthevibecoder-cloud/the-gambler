import { sync, predictInitial, predictLive, settle } from "@/lib/pipeline.js";

export const maxDuration = 300;
export const dynamic = "force-dynamic";

export async function GET() {
  const t = Date.now();
  const out = {};
  const step = async (name, fn) => {
    try { out[name] = await fn(); } catch (e) { out[name] = { error: e.message }; }
  };
  await step("live", () => predictLive());
  await step("settle", () => settle());
  await step("sync", () => sync());
  await step("initial", () => predictInitial(t + 230000));
  return Response.json(out);
}