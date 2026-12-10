"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Ban, CheckCheck, Clock3, RefreshCw, Search, ShieldAlert, UserCheck, X } from "lucide-react";
import { api, ApiError } from "@/lib/contracts";
import { useLocale } from "@/lib/i18n";
import { officerHeaders, officerSchema } from "@/lib/recipient-flag";
import { approveBlock, matchesStoplist, stoplistNoteSchema, timeLeft, type ApproveBlock, type StoplistApproval, type StoplistEntry, type StoplistProposal } from "@/lib/stoplist";
import { isStoplistMessage, stoplistText, type StoplistMessage } from "@/lib/stoplist-copy";
import "./soc-stoplist.css";

const OFFICER_KEY = "saqbol.soc.officer";
type Notice = { key: StoplistMessage; ok: boolean };

function Masks({ row, t }: { row: StoplistEntry | StoplistProposal; t: (key: StoplistMessage) => string }) {
  return <dl className="stoplist-masks">
    {row.card_masked && <div><dt>{t("card")}</dt><dd>{row.card_masked}</dd></div>}
    {row.recipient && <div><dt>{t("phone")}</dt><dd>{row.recipient.phone_masked}</dd></div>}
    {row.recipient && <div><dt>{t("account")}</dt><dd>{row.recipient.iban_masked}</dd></div>}
  </dl>;
}
function Sources({ sources, t }: { sources: string[]; t: (key: StoplistMessage) => string }) {
  return <ul className="stoplist-sources" aria-label={t("sources")}>{sources.map(source => <li key={source}>{isStoplistMessage(source) ? t(source) : source}</li>)}</ul>;
}

export function SocStoplist({ revision = 0, focusRecipient }: { revision?: number; focusRecipient?: string | null }) {
  const { lang } = useLocale(); const t = useCallback((key: StoplistMessage) => stoplistText(lang, key), [lang]);
  const [entries, setEntries] = useState<StoplistEntry[] | null>(null), [proposals, setProposals] = useState<StoplistProposal[] | null>(null);
  const [loading, setLoading] = useState(true), [failed, setFailed] = useState(false), [busy, setBusy] = useState<string | null>(null);
  const [officer, setOfficer] = useState(""), [query, setQuery] = useState(""), [notice, setNotice] = useState<Notice | null>(null);
  const [blocks, setBlocks] = useState<Record<string, ApproveBlock>>({});
  const [recipient, setRecipient] = useState(focusRecipient ?? ""), [note, setNote] = useState("");
  const [removing, setRemoving] = useState<string | null>(null), [removeNote, setRemoveNote] = useState("");
  const [now, setNow] = useState(() => Date.now());
  const mounted = useRef(true), serial = useRef(0);
  const read = useCallback(async () => {
    const attempt = ++serial.current; setLoading(true);
    try {
      const [list, pending] = await Promise.all([api<StoplistEntry[]>("soc/stoplist?state=active"), api<StoplistProposal[]>("soc/stoplist/proposals")]);
      if (!mounted.current || attempt !== serial.current) return;
      setEntries(list); setProposals(pending); setFailed(false); setNow(Date.now());
    } catch { if (mounted.current && attempt === serial.current) setFailed(true); }
    finally { if (mounted.current && attempt === serial.current) setLoading(false); }
  }, []);
  useEffect(() => {
    mounted.current = true;
    try { setOfficer(sessionStorage.getItem(OFFICER_KEY) ?? ""); } catch { /* Storage is optional. */ }
    const tick = setInterval(() => setNow(Date.now()), 30_000), poll = setInterval(() => void read(), 30_000);
    return () => { mounted.current = false; clearInterval(tick); clearInterval(poll); };
  }, [read]);
  useEffect(() => { void read(); }, [read, revision]);
  useEffect(() => { if (focusRecipient) { setRecipient(focusRecipient); setQuery(""); } }, [focusRecipient]);
  useEffect(() => { try { sessionStorage.setItem(OFFICER_KEY, officer); } catch { /* Storage is optional. */ } }, [officer]);
  useEffect(() => {
    let live = true;
    void Promise.all((proposals ?? []).map(async row => [row.id, await approveBlock(row, officer)] as const)).then(pairs => { if (live) setBlocks(Object.fromEntries(pairs)); });
    return () => { live = false; };
  }, [proposals, officer]);

  async function act(id: string, call: () => Promise<unknown>, done: StoplistMessage) {
    if (busy) return;
    setBusy(id); setNotice(null);
    try { await call(); if (mounted.current) setNotice({ key: done, ok: true }); return true; }
    catch (error) {
      const code = error instanceof ApiError ? error.code : "";
      if (mounted.current) setNotice({ key: isStoplistMessage(code) && code !== "rejected" ? code : "rejected", ok: false });
      return false;
    } finally { if (mounted.current) { setBusy(null); await read(); } }
  }
  const validOfficer = officerSchema.safeParse(officer).success;
  const headers = () => officerHeaders(officer);
  const propose = async () => {
    const id = recipient.trim();
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)) { setNotice({ key: "invalidRecipient", ok: false }); return; }
    if (!stoplistNoteSchema.safeParse(note).success) { setNotice({ key: "noteHint", ok: false }); return; }
    if (await act("propose", () => api<StoplistApproval>("soc/stoplist/propose", { method: "POST", body: JSON.stringify({ recipient_id: id, note: note.trim() }), headers: headers() }), "doneProposed")) { setNote(""); }
  };
  const approve = (row: StoplistProposal) => act(row.id, () => api<StoplistApproval>(`soc/approvals/${row.id}/approve`, { method: "POST", body: "{}", headers: headers() }), "doneApproved");
  const renew = (row: StoplistEntry) => act(row.id, () => api<StoplistEntry>(`soc/stoplist/${row.recipient_id}/renew`, { method: "POST", body: "{}", headers: headers() }), "doneRenewed");
  const remove = async (row: StoplistEntry) => {
    if (!stoplistNoteSchema.safeParse(removeNote).success) { setNotice({ key: "noteHint", ok: false }); return; }
    if (await act(row.id, () => api<StoplistEntry>(`soc/stoplist/${row.recipient_id}/remove`, { method: "POST", body: JSON.stringify({ note: removeNote.trim() }), headers: headers() }), "doneRemoved")) { setRemoving(null); setRemoveNote(""); }
  };
  const shownProposals = (proposals ?? []).filter(row => matchesStoplist(row, query));
  const shownEntries = (entries ?? []).filter(row => matchesStoplist(row, query));
  const proposer = (by: string) => by === "system:stoplist" ? t("system") : by.replace(/^officer:/, "");

  return <section className="panel soc-stoplist" aria-labelledby="soc-stoplist-title" aria-busy={loading}>
    <div className="stoplist-heading"><div><h2 id="soc-stoplist-title"><ShieldAlert size={18} />{t("title")}</h2><p>{t("intro")}</p></div>
      <button type="button" className="secondary icon-button" onClick={() => void read()} disabled={loading} aria-label={t("refresh")} title={t("refresh")}><RefreshCw size={16} className={loading ? "animate-spin" : ""} /></button></div>
    <div className="stoplist-toolbar">
      <label className="stoplist-field"><span>{t("officer")}</span><input data-testid="stoplist-officer" autoComplete="username" maxLength={56} value={officer} onChange={event => setOfficer(event.target.value)} aria-describedby="stoplist-officer-hint" /><small id="stoplist-officer-hint">{t("officerHint")}</small></label>
      <label className="stoplist-field"><span>{t("search")}</span><span className="stoplist-search"><Search size={16} aria-hidden="true" /><input data-testid="stoplist-search" type="search" maxLength={64} autoComplete="off" value={query} placeholder={t("searchHint")} onChange={event => setQuery(event.target.value)} />{query && <button type="button" aria-label={t("clearSearch")} onClick={() => setQuery("")}><X size={14} /></button>}</span></label>
    </div>
    {notice && <p className={notice.ok ? "stoplist-notice ok" : "stoplist-notice error"} role={notice.ok ? "status" : "alert"} data-testid="stoplist-notice">{t(notice.key)}</p>}
    {failed && <p className="stoplist-notice error" role="alert">{t("failed")}</p>}

    <h3>{t("proposals")} <span className="stoplist-count">{shownProposals.length}</span></h3>
    {proposals && !shownProposals.length && <p className="stoplist-empty">{t(query ? "noMatches" : "noProposals")}</p>}
    <ul className="stoplist-list">{shownProposals.map(row => {
      const block = blocks[row.id] ?? "officerMissing";
      return <li key={row.id} className="stoplist-card is-proposed" data-testid="stoplist-proposal" data-recipient-id={row.recipient_id}>
        <div className="stoplist-card-head"><strong>{row.recipient?.display_name ?? row.recipient_id}</strong><span className="stoplist-status proposed">{t("proposed")}</span></div>
        <Masks row={row} t={t} />
        <Sources sources={row.sources} t={t} />
        <dl className="stoplist-facts"><div><dt>{t("reports")}</dt><dd>{row.reporters}</dd></div><div><dt>{t("proposedBy")}</dt><dd><bdi>{proposer(row.proposed_by)}</bdi></dd></div></dl>
        {row.note && <p className="stoplist-note">{row.note}</p>}
        <div className="stoplist-actions"><button type="button" className="primary" data-testid="stoplist-approve" disabled={!!block || busy !== null} aria-describedby={block ? `block-${row.id}` : undefined} onClick={() => void approve(row)}><UserCheck size={15} />{busy === row.id ? t("saving") : t("approve")}</button></div>
        {block && <p className="stoplist-block" id={`block-${row.id}`} data-testid="stoplist-approve-reason">{t(block)}</p>}
      </li>;
    })}</ul>

    <h3>{t("entries")} <span className="stoplist-count">{shownEntries.length}</span></h3>
    {entries && !shownEntries.length && <p className="stoplist-empty">{t(query ? "noMatches" : "noEntries")}</p>}
    <ul className="stoplist-list">{shownEntries.map(row => {
      const left = timeLeft(row.expires_at, now);
      return <li key={row.id} id={`stoplist-${row.recipient_id}`} className={`stoplist-card is-${row.state}${focusRecipient === row.recipient_id ? " is-focus" : ""}`} data-testid="stoplist-entry" data-recipient-id={row.recipient_id}>
        <div className="stoplist-card-head"><strong>{row.recipient?.display_name ?? row.recipient_id}</strong><span className={`stoplist-status ${row.state}`}>{t(row.state === "active" ? "approved" : row.state)}</span></div>
        <Masks row={row} t={t} />
        <Sources sources={row.sources} t={t} />
        <dl className="stoplist-facts"><div><dt>{t("reports")}</dt><dd>{row.reporters}</dd></div>
          <div><dt>{t("left")}</dt><dd><Clock3 size={13} aria-hidden="true" /> {left.hours} {t("hours")} {String(left.minutes).padStart(2, "0")} {t("minutes")}</dd></div>
          {row.renewals > 0 && <div><dt>{t("renewals")}</dt><dd>{row.renewals}</dd></div>}</dl>
        <div className="stoplist-meter" role="presentation"><span style={{ width: `${Math.round(left.share * 100)}%` }} /></div>
        {row.state === "active" && <div className="stoplist-actions">
          <button type="button" className="secondary" data-testid="stoplist-renew" disabled={!validOfficer || busy !== null} onClick={() => void renew(row)}><CheckCheck size={15} />{t("renew")}</button>
          <button type="button" className="secondary stoplist-remove" data-testid="stoplist-remove" disabled={!validOfficer || busy !== null} onClick={() => { setRemoving(removing === row.id ? null : row.id); setRemoveNote(""); }}><Ban size={15} />{t("remove")}</button>
        </div>}
        {row.state === "active" && !validOfficer && <p className="stoplist-block">{t("officerMissing")}</p>}
        {removing === row.id && <form className="stoplist-form" onSubmit={event => { event.preventDefault(); void remove(row); }}>
          <label className="stoplist-field"><span>{t("removeReason")}</span><textarea data-testid="stoplist-remove-note" rows={2} maxLength={200} required value={removeNote} onChange={event => setRemoveNote(event.target.value)} /><small>{t("noteHint")}</small></label>
          <div className="stoplist-actions"><button className="primary" disabled={!removeNote.trim() || busy !== null}>{t("confirmRemove")}</button><button type="button" className="secondary" onClick={() => setRemoving(null)}>{t("cancel")}</button></div>
        </form>}
      </li>;
    })}</ul>

    <form className="stoplist-form stoplist-propose" onSubmit={event => { event.preventDefault(); void propose(); }}>
      <h3>{t("propose")}</h3><p className="stoplist-hint">{t("proposeHint")}</p>
      <label className="stoplist-field"><span>{t("proposeRecipient")}</span><input data-testid="stoplist-recipient" autoComplete="off" spellCheck={false} maxLength={36} value={recipient} onChange={event => setRecipient(event.target.value)} /></label>
      <label className="stoplist-field"><span>{t("proposeNote")}</span><textarea data-testid="stoplist-note" rows={2} maxLength={200} value={note} onChange={event => setNote(event.target.value)} aria-describedby="stoplist-note-hint" /><small id="stoplist-note-hint">{t("noteHint")}</small></label>
      <div className="stoplist-actions"><button className="primary" data-testid="stoplist-propose" disabled={!validOfficer || !recipient.trim() || !note.trim() || busy !== null}>{busy === "propose" ? t("saving") : t("proposeSubmit")}</button></div>
      {!validOfficer && <p className="stoplist-block">{t("officerMissing")}</p>}
    </form>
  </section>;
}
