import { NextRequest, NextResponse } from "next/server";
import { returnActionInput, returnRoute, reviewInput } from "@/lib/payment-returns";
import { z } from "zod";
import { demoPayee, payeeInput, payeeResult } from "@/lib/payee-check";
import { traceRoute } from "@/lib/funds-trace";
import { edgeQuery, edgeReceiptRoute } from "@/lib/edge-receipts";
import { anchorsRoute } from "@/lib/trace-anchors";
import { lookbackRoute, priorReceiptQuery } from "@/lib/recipient-lookback";
import { outreachCloseInput, outreachCloseRoute, outreachPreviewRoute, outreachRunRoute, outreachSchema, outreachTasksQuery, outreachTasksRoute } from "@/lib/hub-outreach";
import { outreachCloseDemo, outreachPreviewDemo, outreachRunDemo, outreachTasksDemo } from "@/lib/hub-outreach-demo";
import { priorReceiptsDemo } from "@/lib/demo";
import { answersSchema, cancelSchema, feedQuerySchema, postCallSchema, transferSchema, validateApiResponse } from "@/lib/contracts";
import { approvalDecisionSchema, approvalRoute, officerHeaders, OFFICER_HEADER, recipientFlagInputSchema } from "@/lib/recipient-flag";
import { appConfig, ids } from "@/lib/config";
import { backendHeaders, checkAccess } from "@/lib/server-access";
import { readBoundedJson, RequestBodyError } from "@/lib/request-body";
import { apiAdmission } from "@/lib/request-quota";
import { maskCard, stoplistListQuery, stoplistProposeInput, stoplistRegistryInput, stoplistRemoveInput, stoplistRoute, validateStoplistResponse, type StoplistEntry } from "@/lib/stoplist";
import { approveStoplistDemo, listStoplistDemo, listStoplistProposalsDemo, proposeStoplistDemo, removeStoplistDemo, renewStoplistDemo } from "@/lib/stoplist-demo";
import { abandonDemo, bankCallDemo, callCheckDemo, cancelDemo, DemoError, detailDemo, evaluateDemo, feedDemo, graphDemo, postCallDemo, recipientFlagDemo, resolveDemo, setRecipientFlagDemo } from "@/lib/demo";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
type RouteContext = { params: Promise<{ path: string[] }> };
const json = (body: unknown, status = 200) => NextResponse.json(body, { status, headers: { "Cache-Control": "no-store" } });
/** Card → account map the BFF already uses for card transfers; it never leaves the server unmasked. */
function cardAccounts(mode: string): Record<string, string> {
  return mode === "demo" ? { "4400000000000002": ids.friend, "4400000000000003": ids.stranger, "4400000000000004": ids.hub }
    : z.record(z.string(), z.uuid()).parse(JSON.parse(process.env.BCC_CARD_ACCOUNT_MAP || "{}"));
}
/** Adds the masked card of a stop-listed recipient so officers can search by card mask. */
function withCardMasks<T extends Pick<StoplistEntry, "recipient_id">>(rows: T[], mode: string): T[] {
  let mapping: Record<string, string> = {};
  try { mapping = cardAccounts(mode); } catch { /* A malformed map only hides card masks. */ }
  const byAccount = new Map(Object.entries(mapping).map(([card, account]) => [account.toLowerCase(), maskCard(card)]));
  return rows.map(row => ({ ...row, card_masked: byAccount.get(row.recipient_id.toLowerCase()) ?? null }));
}
const STOPLIST_ERRORS = ["officer_identity_required", "self_approval_refused", "account_not_found", "stoplist_entry_active", "stoplist_entry_not_active"];

async function handle(request: NextRequest, context: RouteContext) {
  const access = checkAccess({ method: request.method, headers: request.headers, origin: request.nextUrl.origin, pathname: request.nextUrl.pathname });
  if (access) return json({ error: access.error }, access.status);
  const { path } = await context.params;
  const route = path.join("/");
  const lookback = request.method === "GET" && lookbackRoute.test(route);
  const linked = returnRoute(route);
  if (linked && (request.nextUrl.search || (linked.kind === "list" && request.method !== "GET") || (linked.kind === "review" && request.method !== "POST"))) return json({error:"notFound"}, 404);
  const evaluate = request.method === "POST" && route === "transfers/evaluate";
  const resolve = request.method === "POST" && /^transfers\/[0-9a-f-]{36}\/resolve-cooling$/i.test(route);
  const postCall = request.method === "POST" && /^transfers\/[0-9a-f-]{36}\/post-call$/i.test(route);
  const cancel = request.method === "POST" && /^transfers\/[0-9a-f-]{36}\/cancel$/i.test(route);
  const postpone = request.method === "POST" && /^transfers\/[0-9a-f-]{36}\/postpone$/i.test(route);
  const abandon = request.method === "POST" && /^transfers\/requests\/[0-9a-f-]{36}\/abandon$/i.test(route);
  const detail = request.method === "GET" && /^transfers\/[0-9a-f-]{36}$/i.test(route);
  const feed = request.method === "GET" && route === "soc/feed";
  const graph = request.method === "GET" && /^soc\/graph\/[0-9a-f-]{36}$/i.test(route);
  const evidence = request.method === "GET" && edgeReceiptRoute.test(route);
  const fundsTrace = request.method === "GET" && (traceRoute.test(route) || anchorsRoute.test(route) || evidence);
  if (fundsTrace && !evidence && request.nextUrl.search) return json({ error: "invalid" }, 422);
  const recipientFlag = ["GET", "POST"].includes(request.method) && /^soc\/recipients\/[0-9a-f-]{36}\/flag$/i.test(route);
  // Four-eyes: a second officer approves a proposed lift of a recipient flag.
  const approval = request.method === "POST" && approvalRoute.test(route) && !request.nextUrl.search;
  // Warn everyone who paid a flagged hub: dry run, the button, the callback queue and its outcomes.
  const outreachPreview = request.method === "GET" && outreachPreviewRoute.test(route) && !request.nextUrl.search;
  const outreachRun = request.method === "POST" && outreachRunRoute.test(route) && !request.nextUrl.search;
  const outreachTasks = request.method === "GET" && outreachTasksRoute.test(route);
  const outreachClose = request.method === "POST" && outreachCloseRoute.test(route) && !request.nextUrl.search;
  const outreach = outreachPreview || outreachRun || outreachTasks || outreachClose;
  const callCheck = request.method === "POST" && route === "call-check";
  const payee = request.method === "POST" && route === "payee-check" && !request.nextUrl.search;
  const bankCall = request.method === "POST" && route === "call-check/demo/bank-call";
  const guide = request.method === "GET" && route === "scam-check/guide";
  const stop = stoplistRoute(route, request.method);
  if (!linked && !stop && !evaluate && !resolve && !cancel && !postCall && !postpone && !abandon && !detail && !feed && !graph && !fundsTrace && !recipientFlag && !approval && !lookback && !callCheck && !bankCall && !guide && !payee && !outreach) return json({ error: "notFound" }, 404);
  if ((abandon || graph || fundsTrace || recipientFlag || approval || lookback || outreachPreview || outreachRun) && !z.uuid().safeParse(path[2]).success) return json({ error: "invalid" }, 422);
  if (outreachClose && !z.uuid().safeParse(path[3]).success) return json({ error: "invalid" }, 422);
  if ((abandon || graph || fundsTrace || recipientFlag || approval || lookback) && !z.uuid().safeParse(path[2]).success) return json({ error: "invalid" }, 422);
  if ((resolve || cancel || postCall || postpone || detail) && !z.uuid().safeParse(path[1]).success) return json({ error: "invalid" }, 422);
  const admission = apiAdmission();
  if (admission.status !== 200) {
    const response = json({ error: admission.status === 429 ? "rateLimited" : "apiError" }, admission.status);
    if (admission.retryAfter) response.headers.set("Retry-After", String(admission.retryAfter));
    return response;
  }
  try {
    const config = appConfig();
    if (evidence) {
      if (config.publicSocReadOnly || process.env.BCC_DEMO_PUBLIC_ORIGIN) return json({ error: "integrationForbidden" }, 403);
      const params = request.nextUrl.searchParams;
      if (params.size !== 2) return json({ error: "invalid" }, 422);
      edgeQuery.parse(Object.fromEntries(params));
    }
    if (lookback) {
      if (config.publicSocReadOnly || process.env.BCC_DEMO_PUBLIC_ORIGIN) return json({ error: "integrationForbidden" }, 403);
      const params = request.nextUrl.searchParams;
      if (params.size !== new Set(params.keys()).size) return json({ error: "invalid" }, 422);
      const query = priorReceiptQuery.parse(Object.fromEntries(params));
      if (config.mode === "demo") return json(priorReceiptsDemo(path[2], query));
    }
    if (linked && (config.mode !== "live" || config.accountMode !== "test" || !config.demoActionsEnabled)) return json({error:"notFound"}, 404);
    if (fundsTrace && config.mode === "demo") return json({ error: "traceBackendRequired" }, 501);
    if (config.publicSocReadOnly && route.startsWith("soc/") && request.method !== "GET") {
      return json({ error: "integrationForbidden" }, 403);
    }
    let body: unknown;
    if (stop) {
      const params = request.nextUrl.searchParams;
      if (params.size !== new Set(params.keys()).size || (stop.kind !== "list" && stop.kind !== "proposals" && params.size)) return json({ error: "invalid" }, 422);
      const query = stoplistListQuery.parse(Object.fromEntries(params));
      if (stop.kind === "proposals" && query.state) return json({ error: "invalid" }, 422);
      if (stop.kind === "propose") body = stoplistProposeInput.parse(await readBoundedJson(request));
      if (stop.kind === "registry") body = stoplistRegistryInput.parse(await readBoundedJson(request));
      if (stop.kind === "remove") body = stoplistRemoveInput.parse(await readBoundedJson(request));
      if (stop.kind === "renew") body = z.object({}).strict().parse(await readBoundedJson(request));
      if (config.mode === "demo") {
        const login = request.headers.get(OFFICER_HEADER);
        if (stop.kind === "list") return json(withCardMasks(listStoplistDemo(query.state), config.mode));
        if (stop.kind === "proposals") return json(withCardMasks(listStoplistProposalsDemo(), config.mode));
        if (stop.kind === "propose") return json(await proposeStoplistDemo(login, stoplistProposeInput.parse(body)), 202);
        if (stop.kind === "renew") return json(renewStoplistDemo(stop.recipient, login));
        if (stop.kind === "remove") return json(removeStoplistDemo(stop.recipient, login));
        return json({ error: "unavailable" }, 503);
      }
    }
    if (payee) {
      if (!config.demoActionsEnabled || (config.mode !== "demo" && config.accountMode !== "test")) return json({ error: "notFound" }, 404);
      const input = payeeInput.parse(await readBoundedJson(request));
      if (config.mode === "demo") return json(demoPayee(input));
      body = input;
    }
    let returnTransfer = false;
    if (linked && request.method === "POST") {
      if (linked.kind === "review") body = reviewInput.parse(await readBoundedJson(request));
      else {
        const input = returnActionInput.parse(await readBoundedJson(request));
        body = input;
        returnTransfer = input.action === "return_to_sender";
      }
    }
    if (outreach) {
      const query = outreachTasks ? outreachTasksQuery.parse(Object.fromEntries(request.nextUrl.searchParams)) : null;
      if (outreachClose) body = outreachCloseInput.parse(await readBoundedJson(request));
      if (outreachRun) body = undefined;
      if (config.mode === "demo") {
        if (outreachPreview) return json(outreachPreviewDemo(path[2]));
        if (outreachRun) return json(outreachRunDemo(path[2]));
        if (query) return json(outreachTasksDemo(query));
        return json(outreachCloseDemo(path[3], outreachCloseInput.parse(body).outcome));
      }
    }
    if (approval) {
      // The browser demo applies a lift at once, so it never has a proposal to approve.
      body = approvalDecisionSchema.parse(await readBoundedJson(request));
      // Demo stop-list proposals do go through a second officer.
      if (config.mode === "demo") {
        const stopApproval = await approveStoplistDemo(path[2], request.headers.get(OFFICER_HEADER));
        return stopApproval ? json(stopApproval) : json({ error: "notFound" }, 404);
      }
    }
    if (recipientFlag) {
      if (request.method === "POST") body = recipientFlagInputSchema.parse(await readBoundedJson(request));
      if (config.mode === "demo") return json(body ? setRecipientFlagDemo(path[2], recipientFlagInputSchema.parse(body)) : recipientFlagDemo(path[2]));
    }
    if (evaluate) {
      const input = transferSchema.parse(await readBoundedJson(request));
      const { recipient_card, ...rest } = input;
      if (recipient_card) {
        const mapping = config.mode === "demo" ? { "4400000000000002": ids.friend, "4400000000000003": ids.stranger, "4400000000000004": ids.hub }
          : z.record(z.string(), z.uuid()).parse(JSON.parse(process.env.BCC_CARD_ACCOUNT_MAP || "{}"));
        const recipient = (mapping as Record<string, string>)[recipient_card];
        if (!recipient) return json({ error: "cardUnsupported" }, 422);
        rest.recipient_id = recipient;
      }
      if (config.mode === "demo") return json(evaluateDemo(rest));
      body = rest;
    }
    if (resolve) {
      const parsed = z.object({ answers: answersSchema, save_only: z.boolean().optional() }).strict().parse(await readBoundedJson(request));
      if (config.mode === "demo") return json(resolveDemo(path[1], parsed.answers, Date.now(), false, parsed.save_only));
      body = parsed;
    }
    if (callCheck || bankCall) {
      if (bankCall && config.demoActionsEnabled === false) return json({ error: "notFound" }, 404);
      const parsed = z.object({ customer_id: z.uuid() }).strict().parse(await readBoundedJson(request));
      if (config.mode === "demo") return json(callCheck ? callCheckDemo(parsed.customer_id) : bankCallDemo(parsed.customer_id));
      body = parsed;
    }
    if (postCall) {
      const parsed = postCallSchema.parse(await readBoundedJson(request));
      if (config.mode === "demo") return json(postCallDemo(path[1], parsed.action));
      body = parsed;
    }
    if (cancel) {
      const parsed = cancelSchema.parse(await readBoundedJson(request));
      if (config.mode === "demo") return json(cancelDemo(path[1], Date.now(), parsed.reason === "post_call_scam"));
      body = parsed;
    }
    if (abandon || postpone) body = z.object({}).strict().parse(await readBoundedJson(request));
    // The offline demo has no hold timer to move, so it says so instead of pretending.
    if (postpone && config.mode === "demo") return json({ error: "unavailable" }, 503);
    if (guide && config.mode === "demo") return json({ error: "unavailable" }, 503);
    if (abandon && config.mode === "demo") return json(abandonDemo(path[2]));
    if (config.mode === "demo") return json(detail ? detailDemo(path[1]) : feed ? feedDemo(feedQuerySchema.parse(Object.fromEntries(request.nextUrl.searchParams))) : graphDemo(path[2], z.coerce.number().int().min(1).max(3).parse(request.nextUrl.searchParams.get("depth") ?? 2)));
    const base = (process.env.BCC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
    const headers = backendHeaders(route);
    // Only the two four-eyes calls carry the acting officer, and only a well-formed identity.
    if ((recipientFlag && request.method === "POST") || approval || outreachClose || (stop && request.method === "POST")) Object.assign(headers, officerHeaders(request.headers.get(OFFICER_HEADER) ?? ""));
    if ((evaluate || returnTransfer) && process.env.BCC_EDGE_SUBMISSION_LIMITS === "true") {
      const source = request.headers.get("x-bcc-submission-source") ?? "";
      if (!/^[a-f0-9]{64}$/.test(source)) return json({ error: "apiError" }, 503);
      headers["X-BCC-Submission-Source"] = source;
    }
    const response = await fetch(`${base}/api/v1/${route}${request.nextUrl.search}`, {
      method: request.method, headers,
      body: body === undefined ? undefined : JSON.stringify(body), cache: "no-store", signal: AbortSignal.timeout(10_000), redirect: "manual",
    });
    if (response.status >= 300 && response.status < 400) return json({ error: "apiError" }, 502);
    if (!response.ok) {
      if ((evaluate || resolve || linked) && response.status === 409) {
        const failure = await response.json().catch(() => null);
        if (failure?.detail === "disputed_amount_reserved") return json({error:"disputedAmountReserved"},409);
      }
      if (approval && [400, 403, 404, 409].includes(response.status)) {
        const value: unknown = await response.json().catch(() => null);
        const code = value && typeof value === "object" && "detail" in value ? String(value.detail) : "";
        if (["officer_identity_required", "self_approval_refused", "approval_not_found", "approval_not_pending", "flag_version_conflict"].includes(code)) return json({ error: code }, response.status);
      }
      if (outreach && [400, 404, 409].includes(response.status)) {
        const value: unknown = await response.json().catch(() => null);
        const code = value && typeof value === "object" && "detail" in value ? String(value.detail) : "";
        if (["hub_not_flagged", "account_not_found", "task_not_found", "officer_identity_required"].includes(code)) return json({ error: code }, response.status);
      }
      if (stop && [400, 403, 404, 409].includes(response.status)) {
        const value: unknown = await response.json().catch(() => null);
        const code = value && typeof value === "object" && "detail" in value ? String(value.detail) : "";
        if (STOPLIST_ERRORS.includes(code)) return json({ error: code }, response.status);
      }
      if (recipientFlag && [400, 404, 409].includes(response.status)) {
        const value: unknown = await response.json().catch(() => null);
        const code = value && typeof value === "object" && "detail" in value ? value.detail : null;
        if ((response.status === 400 && code === "officer_identity_required") || (response.status === 404 && code === "account_not_found") || (response.status === 409 && ["flag_version_conflict", "flag_idempotency_conflict"].includes(String(code)))) return json({ error: code }, response.status);
      }
      if (evaluate && response.status === 429) {
        const payload = await response.json().catch(() => null);
        if (payload?.detail === "submission_cooldown") {
          const paused = json({ error: "submissionCooldown" }, 429);
          const retry = response.headers.get("retry-after");
          if (retry && /^\d{1,4}$/.test(retry)) paused.headers.set("Retry-After", retry);
          return paused;
        }
      }
      const rejected = json({ error: response.status === 404 ? "notFound" : response.status === 409 ? "conflict" : response.status === 422 ? "invalid" : response.status === 413 ? "requestTooLarge" : response.status === 429 ? "rateLimited" : "apiError" }, response.status);
      const retry = response.headers.get("retry-after");
      if (retry && /^\d{1,5}$/.test(retry)) rejected.headers.set("Retry-After", retry);
      return rejected;
    }
    let value: unknown;
    try { value = await response.json(); }
    catch { return json({ error: "invalidResponse" }, 502); }
    if (payee) {
      const reply = payeeResult.safeParse(value);
      const input = payeeInput.parse(body);
      if (!reply.success || reply.data.bank !== input.bank || reply.data.recipient !== input.recipient) return json({error: "invalidResponse"}, 502);
      return json(reply.data);
    }
    if (stop) {
      let checked: unknown;
      try { checked = validateStoplistResponse(route, request.method, value); }
      catch { return json({ error: "invalidResponse" }, 502); }
      return json(stop.kind === "list" || stop.kind === "proposals" ? withCardMasks(checked as StoplistEntry[], config.mode) : checked, response.status);
    }
    if (linked) {
      try { return json(validateApiResponse(route, value, request.method)); }
      catch { return json({error:"invalidResponse"}, 502); }
    }
    if (outreach) {
      const schema = outreachSchema(route, request.method);
      const parsed = schema?.safeParse(value);
      return parsed?.success ? json(parsed.data) : json({ error: "invalidResponse" }, 502);
    }
    return json(recipientFlag || approval || fundsTrace || lookback ? validateApiResponse(route + request.nextUrl.search, value, request.method) : value);
  } catch (error) {
    if (error instanceof RequestBodyError) return json({ error: error.code }, error.status);
    if (error instanceof DemoError) return json({ error: error.message }, error.status);
    if (error instanceof z.ZodError || error instanceof SyntaxError) return json({ error: "invalid" }, 422);
    return json({ error: "apiError" }, 502);
  }
}
export const GET = handle;
export const POST = handle;
