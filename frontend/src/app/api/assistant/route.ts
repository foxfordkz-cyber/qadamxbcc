import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { appConfig } from "@/lib/config";
import { backendHeaders, checkAccess } from "@/lib/server-access";
import { readBoundedJson, RequestBodyError } from "@/lib/request-body";
import { apiAdmission } from "@/lib/request-quota";
import { assistantInput } from "@/lib/assistant-contract";

// The Claude key lives only on the API server. This route forwards a bounded
// conversation with the service key and a keyed hash of the visitor's address.
export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const json = (body: unknown, status = 200, extra: Record<string, string> = {}) =>
  NextResponse.json(body, { status, headers: { "Cache-Control": "no-store", ...extra } });
const upstream = () => (process.env.BCC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export async function GET() {
  try {
    if (appConfig().mode !== "live") return json({ enabled: false });
    const response = await fetch(`${upstream()}/api/v1/assistant/status`, {
      headers: backendHeaders("assistant/status"), cache: "no-store", redirect: "manual", signal: AbortSignal.timeout(5000),
    });
    const body = response.ok ? await response.json() : null;
    return json({ enabled: body?.enabled === true });
  } catch {
    return json({ enabled: false });
  }
}

export async function POST(request: NextRequest) {
  const access = checkAccess({ method: request.method, headers: request.headers, origin: request.nextUrl.origin, pathname: request.nextUrl.pathname });
  if (access) return json({ error: access.error }, access.status);
  const admission = apiAdmission();
  if (admission.status !== 200) return json({ error: admission.status === 429 ? "rateLimited" : "unavailable" }, admission.status,
    admission.retryAfter ? { "Retry-After": String(admission.retryAfter) } : {});
  let body: z.infer<typeof assistantInput>;
  try {
    body = assistantInput.parse(await readBoundedJson(request));
  } catch (error) {
    return json({ error: error instanceof RequestBodyError ? "tooLarge" : "invalid" }, error instanceof RequestBodyError ? 413 : 422);
  }
  if (appConfig().mode !== "live") return json({ error: "unavailable" }, 503);
  const visitor = request.headers.get("x-saq-visitor") ?? "";
  if (process.env.BCC_EDGE_SUBMISSION_LIMITS === "true" && !/^[a-f0-9]{64}$/.test(visitor)) return json({ error: "unavailable" }, 503);
  const headers = backendHeaders("assistant/chat");
  if (visitor) headers["X-Saq-Visitor"] = visitor;
  try {
    const response = await fetch(`${upstream()}/api/v1/assistant/chat`, {
      method: "POST", headers, body: JSON.stringify(body), cache: "no-store", redirect: "manual", signal: AbortSignal.timeout(45_000),
    });
    if (response.status === 429) return json({ error: "rateLimited" }, 429, { "Retry-After": response.headers.get("retry-after") ?? "60" });
    if (!response.ok) {
      const failure = await response.json().catch(() => null);
      return json({ error: failure?.detail === "assistantBudgetReached" ? "budget" : "unavailable" }, 503);
    }
    const reply = z.object({ reply: z.string().max(8000) }).parse(await response.json());
    return json(reply);
  } catch {
    return json({ error: "unavailable" }, 503);
  }
}
