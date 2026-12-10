# Transfer evidence in the synthetic wallet

The SOC compares the original decision with extra hold thresholds on the same transfers. KZT exposure includes only eligible, unambiguously labelled KZT cases. The public replay uses the exact amounts supplied to the scorer and both fraud and legitimate labels. Neither measure estimates realised bank losses.

Evidence on a payment edge uses the recipient of the selected decision, the direction of flow and a 24-hour settlement window ending just before the decision. The current graph can contain links that appeared later.

Device keys are opt-in within one private jury room. A trusted HTTPS origin or local `http://localhost:18003` is fixed at startup. A signed challenge binds the resolved account, amount in tiyn, currency, request ID and scoring context. Enrollment is stored in SQL so losing Redis challenges cannot silently turn off verification. Fresh requests require a fresh authorization. The bank would own device enrollment, recovery and identity in a pilot.

Each jury room hosts a simulated issuer and verifier. The receiving institution requests a fresh signed advisory for a single linked case. It gets an opaque case reference, a reason to review, a version and a short validity period. The source withdraws the warning when the confirmed finding changes. No customer identifiers or claims about other cases leave the issuer in this exchange. Both participants run in the same process.

An open redirect dispute reserves only its original approved KZT credit. The synthetic wallet computes availability from posted debits and credits and the existing virtual opening balance. The sender lock serializes spending, final release and review. A legacy dispute is picked up during migration. Ed25519 statements describe the status at issuance, and verification separately reports whether that state is still current. The signing key lasts for the jury room's lease.

The officer queue measures its one-hour training target from the original report. For legacy cases without a retained report it starts at case creation. The first audited SOC action ends the wait. Automatic Guardian events and client replies leave the case in the waiting queue. The read-only filter orders pending cases by oldest report across pages.

### Familiar-payee call trial, 25 November 2026

The incumbent is the v3 call-aware forest. Train a regularized logistic specialist on independent synthetic sessions (seed 63119). Choose its review threshold on development calls (14803, 256 sessions per family, ambiguous sessions labelled both ways) by minimizing false pauses while catching at least the incumbent count plus two percentage points of all labelled scams, if feasible. Freeze the threshold before scoring either new test population. Use paired full-engine decisions on the historical 640 observations (20261217), a fresh 1,280 (92071), and 640 with extra telemetry loss (34307). Each ambiguous pair stays in the same population. Promote in the demo only if the fresh and missing-data populations each have fewer false pauses, at least as many intercepted scams, zero added hard blocks, unchanged out-of-scope decisions and warmed scoring p95 below 2 ms. Historical scores are descriptive. Bank activation requires independent labelled bank data and policy approval. The synthetic proportions are experimental choices.

The first specialist missed three additional labelled scams in the sensor-loss cohort. The browser also sums all gaps of at least 1.5 seconds, while both legacy generators used the longest gap. Preserve that trial in `docs/evidence/familiar-call-first-trial.json`. Before recalculating any results, give the sensor-aligned revision a new version and independent seeds (training 204113, development 37013, test 72491, extra loss 78157). Keep the historical 640 unchanged for continuity. Retain the development objective and gates above. Both specialists remain observational for this release because the legacy-sensor stress test already found an additional miss. Publish the revision's benchmark verdict separately from its actual activation status.

### Frozen model calibration cohort

Bind seed 78114239, 20,000 generated rows and the feature order to a versioned SHA-256 before inspecting predictions or modifying the decision rules. At the fixed 0.50 cutoff, report the original simulation and a prior-shift sensitivity with prevalence 0.0005. Reliability, Brier and precision use the same class weights. Retain the trained forests and threshold unchanged.

### Jury CSV trial, 25 November 2026

Run the existing blind-call scorer on accepted rows of anonymous UTF-8 CSVs, with at most 32 rows per jury run. Store only the latest frozen forecast in its private ephemeral room. Reject repeated identifiers on all affected rows. Bind the downloadable forecast and subsequent grade to the same SHA-256, and keep labels out of scoring. The room and its examples use synthetic transfers.

### Clearing evidence in the collection exhibit

Only the synthetic clearing register supplies settlement evidence. Match the posting reference, debtor, beneficiary, currency and integer amount, and require receipt before scoring, a current validity window and no effective revocation. Re-evaluate collection-only pressure with the matched payout attributed to clearing in an isolated projection. Preserve the observed ledger and all decisions with independent warnings. The paired trial is read-only and never changes a customer payment decision.

### Officer outcome denominators

The cohort follows transfer creation dates in Kazakhstan time. A cancellation and a referral can describe the same original hold. Confirmed share divides unambiguous retained fraud findings by all original holds. Reopened and conflicting findings do not label a payment. Rule counts deduplicate each transfer per code. Reaction time starts at the report and ends at the first staff event for a linked case. Unanswered cases do not contribute to response percentiles.

### Local message checks and case consent

Run the same phrase matcher in the browser client and connected wallet. Keep the original message and matched fragments on the device. An authenticated owner may share one of four fixed categories with one eligible report after explicit consent. The server checks ownership, status and retention time, then records at most one event per report and category using the existing audit table. SOC receives the category and timestamp. A category alone has no effect on a transfer decision.

### Public homepage follows bcc.kz, 26 November 2026

The homepage takes its palette, heading face and shapes from bcc.kz as measured on 26 November 2026: canvas `#F5F5FA`, ink `#1D1D1E`, green `#00AB75`, Roboto Flex 700 headings, 12 px buttons, 16–24 px cards and 32 px banners without shadows. Suisse Intl, the bank's text face, is commercial, so Onest stays for body text. White text on `#00AB75` reaches only 3:1, so buttons and small green text use `#00875C` and `#007A53`, the same hue at 4.5:1. The tokens are scoped to `.public-home` and leave `/mobile`, `/soc` and `/pitch` unchanged. The 3D objects come from the Android wallet. The drop-network scene uses three.js only after `lib/fx-tier.ts` approves the device and falls back to a drawn SVG of the same layout otherwise. The threshold, collection and model exhibits move into a collapsed panel that opens itself for README deep links. The scene does not claim cash-machine blocking: stage four shows only that new transfers into the flagged hub are held.

### Homepage shows the product, not decoration, 26 November 2026

The team rejected the glossy clay icons, tinted backgrounds and floating objects as generated-looking. The homepage now presents the product the way Freedom Bank presents cards: large white product panels with a title, checked benefits and one green button beside a real-time render. The hero renders the Saq Bol card in three.js as deep-green plastic under the glass shield, which frosts while a transfer is held. Below, a features section shows eight working functions with small interface excerpts: call pause, call check, trusted person, message and link checks, payee name, mistaken-transfer return, prepayment warning and police report. Amber appears only in status dots and pills, never as a background. The ULB/Worldline Kaggle benchmark moves from the ignored `.local-checks` folder into `backend/scripts/ulb_card_benchmark.py` with its result in `docs/evidence`. The page reports it with its limits: European card data without call features, so it is not presented as evidence about BCC customers.

## Preflight on the website origin

Render may return HTML before it can serve the wallet. The independent website polls an allowlisted credential-free readiness endpoint and redirects only after a positive database/Redis check. GitHub Pages has no server route, so the static export keeps direct configured wallet links and can be warmed before a demonstration.

## Multiworker graph authority

BCC_SHARED_GRAPH_READS selects committed SQL aggregates for each evaluation and release and a repeatable PostgreSQL snapshot for the SOC graph. Each transfer receives its own graph view. Redis continues to deduplicate settled velocity by transfer UUID.

## Offline scoring parity

Both test suites independently execute five shared cases and compare the complete rule-code set, numeric score and outcome. The model and Redis engine run in the Python test. Offline examples only have the scenario coverage exercised here.

## Bank-side session evidence

Only an authenticated bank-side source can submit a tenant-keyed HMAC of the IP and coarse region. At most 30 days of observations are eligible and the next ingest purges expired rows. The P2P browser cannot supply these fields. Workplace NAT, shared Wi-Fi and travel alone add no risk. Either new region needs established history across two days.

## ATM simulation scope

The authenticated client chooses whether the caller requested the cash. The server owns the deadline and serializes one open synthetic instruction per owner in Redis. A separate instruction cannot bypass the hold. No dispenser or banking ledger is connected.

## Passive brand reports

Only authenticated officers add observations from received reports. The application excludes known official channels, strips identifiers to a host or handle, and never opens a target or sends a takedown. Drafts identify an allegation for human verification. Inventory is bounded to 100 observations over 30 days. BCC lists its official support bot at https://www.bcc.kz/.

## Statements are separate from the score

Only the authenticated sender or recipient can submit their own categorical account for a reported payment. An immutable private audit record per party supports retries. The officer sees both versions. In isolated jury rooms only, the officer can issue a ten-minute link for the other synthetic participant, restricted to one dispute, with its source marked. The link has no wallet or payment rights. The entry is excluded from shared receipts and scoring explanations. A separate browser can submit the reply without joining the room. A non-authorizing room selector is accepted only on the reply endpoint, together with the expiring per-transfer invitation.

## Ledger and privacy handoff

The adapter contract is a proposed bank interface. Decision state is distinct from a ledger receipt. Bank identity, lawful basis, residency and retention require agreement before receiving identifiable client records.

## Pitch as one scrolling page (26 Nov 2026)

`/pitch` is now the five-minute pitch laid out as a page, not a slide console: a deep-green opening with the live phone, the 3D card freezing, the client story told by a sticky phone, the 3D drop network, a bento of what BCC gets, SOC, architecture, evidence, the case requirements, competitors and the shadow pilot. Arrow keys and Space move between 15 anchors whose timings add up to 300 seconds; T starts the clock and N shows speaker notes. It opens in Kazakh (`?lang=ru` for Russian) because the defence is given in Kazakh. The previous console with pilot economics and jury questions stays at `/pitch/console`. Figures are the ones already measured in the repository; each links to its file on the `codex/final-nov26` branch.

## Large text (26 Nov 2026)

Older clients asked for bigger type. Rather than a second set of font sizes, the "Aa" switch on the site scales the whole document (`zoom`), so layouts keep their proportions. The choice is a per-device preference in localStorage. The team decided against the switch in Android; it was removed before any APK build.

## Public wallet readiness (26 Nov 2026)

The Cloudflare Worker probes each configured Render health endpoint with manual redirect handling. A redirect or a response without the expected JSON leaves the stand pending. In workerd, passing `redirect: "error"` throws before the network request. The compiled Worker test exercises the real fetch path for both origins. Visitors can open the same configured stand directly during the bounded 90-second wait.

Render can return HTTP 429 with `x-render-routing: hibernate-rate-limited` to a Worker probing a sleeping free service. Its health endpoint can also stay pending until the visitor opens the service directly. For an explicit pending response from our readiness route (503 with `ready:false`) or a hibernation response (429 with `open_directly:true`), the browser opens the originally selected URL once and lets Render handle startup. Neither response marks the stand ready. A malformed response or network failure retains the startup screen and direct link.

## Pitch as a slide deck (26 Nov 2026, later)

A scrolling page read as a website, not a pitch. `/pitch` is now a 1920×1080 deck scaled to the screen: 14 slides, 300 seconds, one idea per slide and one moving explanation each (the scam call, the antifraud blind spot, a 3D stack of the four layers, the live phone, the freezing card, the Telegram link, the 3D drop network, the tilted SOC screen, the decision gauge). Animations replay on every entry; heavy 3D mounts only for the current and adjacent slides. Controls hide while the mouse rests. The scrolling page moved to `/pitch/web`. PDFs in `docs/pitch/` are full-HD screenshots of each slide with the 3D rendered, because a print of the page would lose the WebGL scenes.

The competitor comparison slide was dropped from the deck and the web pitch: naming other banks invites questions the prototype cannot answer from public data alone. Slide 13 is now the pilot plan (what BCC provides, what the team delivers) and slide 14 the close with QR codes and the full team, presented by Almaz.

## Claude site assistant (6 Dec 2026)

The homepage gets a help dock that answers questions about Saq Bol and about a suspicious call. The model is limited to `claude-haiku-5-5` (default) or `claude-sonnet-5-5`, enforced by the settings type. The budget is capped at $20 and cannot be configured higher. Before each call the API reserves the worst case (whole prompt as a cache write plus the full output limit) in a Redis counter and refuses the call if the reservation would cross the cap; afterwards it books the real usage. A failed call releases its reservation; a cancelled one keeps it, so the counter can only overstate spend. The Anthropic Console spend limit stays the hard backstop. The browser never talks to Anthropic: the Worker signs a visitor id from the client address, the Next route forwards to the API with the service key, and the API limits each visitor to 12 messages per 10 minutes and the whole site to 30 per minute. Card numbers and codes are stopped in the browser before sending. The dock is hidden until the API reports a configured key, so a missing key shows nothing instead of an error.

## One-tap jury entry (6 Dec 2026)

Jurors should not type logins. The jury stand mints an HMAC-signed link (role, language, nonce, expiry) that works once within ten minutes; the signing key lives only in the process, so a restart invalidates open links, which is acceptable for a ten-minute token. Opening it reuses the browser's room or creates one with the 30-minute history, issues the role session as the existing HttpOnly cookie and passes only the synthetic subject id in the URL fragment, never a secret. Messengers and crawlers fetch links without `Sec-Fetch-Dest: document`; they get a confirmation page with a same-origin POST button, so a preview cannot spend the link. Direct buttons `/jury/demo/{role}` serve the site and the stand landing page. Minting is limited to 10 per minute per address and 120 per stand, and CORS admits only the site origin. Password sign-in stays for team accounts.

## New-payee limits (6 Dec 2026)

Scammers rarely ask for one large transfer to one stranger any more; they ask for several medium ones, or for a 100 ₸ "test" first. Three rules close that gap. `NEW_PAYEE_DAILY_LIMIT`: everything sent today to payees that were new today (settled rows from the ledger, with a Redis and graph fallback) plus the current amount is compared with 300 000 ₸. Crossing it lifts the score only to the cooling-off threshold, so the result is a pause with the questionnaire, never a block; long-standing payees such as rent are outside the limit. `SPLIT_PATTERN`: three or more payments within 60 minutes to payees linked by a shared device, at least two distinct payees, a total above the sender's split threshold and no single payment above 80 % of the total. Unrelated payees (a market, a pharmacy, a taxi) are not linked by a device and do not trigger it, and repeated payments to one payee stay with `SPLIT_TRANSFERS_24H`. `TEST_TRANSFER`: a payee who received at most 1 000 ₸ in the last 30 minutes is still treated as new for the follow-up of 20 000 ₸ or more. The probe adds 10 points only under call pressure, because careful clients test a new payee too. On the 120 stand scenarios none of the three changes a decision or a score; they add an explanation to 21 of them. Counter-examples kept in the tests: a 350 000 ₸ rent payment to a saved payee, three unrelated small purchases within an hour, and a probe without a call.

## Final benchmark (6 Dec 2026)

The deck needs one reproducible number set instead of scattered scenario counts. `scripts/benchmark_final.py` generates one synthetic bank (3 000 clients, 45 days, 120 cases of each of six schemes), hashes the stream before any variant is scored and replays it through the real engine in time order; models train on days 1–30 and every metric uses days 31–45 only. Production thresholds and fixed false-pause levels are reported side by side: in this generator the production pause threshold stops 72.6 % of fraud money with the shipped model but pauses 9.8 % of honest transfers (82 % of those are bill-split organizers, 9 % salary payouts), while at 0.092 % honest pauses the engine still stops 33–47 % of fraud money. The new-payee rules lift fraud money stopped from 54.9 % to 70.0 % for +0.95 pp honest pauses, 103 of the 165 extra pauses being large first purchases from a new seller; they stay, because a pause asks questions and never blocks. Leave-one-scheme-out shows the cost of an unseen scheme: investment falls back to the rules' 32.7 %, marketplace prepayment keeps 25 % against 3.1 % for rules alone. Limits stated in the model card: our own generator, an equal scheme mix and rules written for the same schemes, so rule numbers are an upper bound.

## Presenter autopilot (6 Dec 2026)

The presenter needs the whole chain in eight clicks with real server events, not a recording. The autopilot drives a dedicated jury room through the routes a browser uses, in process (`httpx.ASGITransport` into the room app), and stores each result read back from the room. Repeating a finished `step` returns the stored result and runs nothing, so double clicks are harmless; ids derived from the room key and run number (`uuid5`) make a retried failed step safe as well. Step 6 calls the same `escalate_due` that the room's 15-second monitor runs, so the SOC case appears at once instead of after the timer. Reset rebuilds the room from fresh storage under the same key (`RoomPool.recycle`): the room leaves the routing table, in-flight requests drain, and the context is re-entered for the same slot. The guardian invitation survives; signed-in browsers open their links again. Guardian selection and both sign-ins happen before step 1, so `latency_ms` measures the chain itself (10–100 ms locally; the test requires under 300 ms for every step in two runs). Only rooms created by the autopilot can be driven. Jury rooms keep the offline Telegram adapter, so the guardian is always the room's simulated contact; the real test bot stays on the staging API.

## Load test and replicas (6 Dec 2026)

The load script is open loop: requests leave on a fixed schedule, so an overloaded server shows up as latency and errors, never as a quietly lower send rate, and it refuses a plan that would push one sender past the 512 scored rows per day. The API key comes only from the environment. Replica safety is proven in process rather than assumed: two independent apps over one database and one Redis must reproduce a single app's decisions on a 21-transfer script. They do with `BCC_SHARED_GRAPH_READS=true`; without it the second replica misses part of a drop hub's fan-in, which confirms that mode is for one worker only. Profiling found no N+1 and no missing index (15 indexed statements for an ordinary transfer, scoring about 5 ms of it), so no speculative query rewrite was made; the first measured limit is one Python process per core. The configurable ceiling of the per-address limiter rises from 10 000 to 60 000 per minute so a disposable load environment can lift it for 200 rps from one generator; the default stays 120. The Railway run writes 42 000 transfers and therefore belongs in a separate Railway environment, never the demo database.
## Client polish, self-reported money mules and share to check (6 Dec 2026)

The client keeps the bcc.kz design language; BCC, Kaspi and Freedom store screens (`docs/design-ref/`) were used to check density, not to copy a look. Fixes live in one late stylesheet (`client-polish.css`) so the shared theme and SOC stay untouched. A browser test measures every client control at 390 px in kk and ru and fails under 48 px.

A client who was asked to receive or forward money freezes only the incoming payments they choose. This reuses the existing disputed-credit reserve (`PaymentReturn.reported_at`), so balances, transfers and SOC review already honour it; nothing new holds money. All named payments are validated before any is frozen. One `GuardianReport` and one `FraudCase` are created with the same id; `source` is derived as `self_reported` (like the Guardian sources) and the category is `money_mule`. The confirmation code is random (Crockford base32, 10 characters) and stored with the case, not derived from a secret, so SOC and the client can verify it without key management; codes are only looked up by authenticated clients (own codes) and SOC. Copy avoids legal language on purpose: the goal is that an innocent client comes forward.

Share to check uses a small native plugin (`ShareInbox`) on the singleTask activity. Images are downscaled and re-encoded to JPEG on the phone and read by the existing tesseract OCR; only the recognised text goes to the existing scam check, which is what a manual check already sends. A share that arrives before sign-in waits in memory until the client signs in.

## Team merge (6 Dec 2026)

Three branches were merged into `main` together: the duress PIN and hub outreach, the client polish with self-reported money mules and share to check, and unique OpenAPI operation ids for the mobile proxy. Both feature branches had rebuilt the "Почему пауза?" explanation on the held-transfer screen. The merged screen keeps one heading: the plain-language section from the client polish (why the money is paused, the reasons, the bank-never-asks tip) comes first, and the server score with the synthetic amount comparison sits inside it as a collapsed "Оценка и сравнение". The timer card no longer repeats the explanation there; finished holds still open the full explanation. The `duress` case category was added to the web SOC and the Android SOC labels, because a duress case would otherwise fail the web case schema and empty the officer's list. The Honor recording script now builds from `main`. `codex/final-nov26` (open the team stand directly while Render wakes it) was merged as well, because the team wallet still runs on Render; only the jury stand and the core API moved to Railway. Branches not merged: `codex/kaggle-ulb-benchmark` (its ULB benchmark is already in `main`), and `codex/research-register-nov26`, an archive of internal research notes that name other banks and teams and stays out of the product branch.

## Site release manifest at build 26 (6 Dec 2026)

The published site served APK build 26 since 27 November, but the repository still pointed at build 24, so the release guard refused every site deploy as a downgrade. The build 26 file existed only on the live site. It was downloaded from there and committed after checking that its bytes and SHA-256 match the published manifest, that it is signed with the team certificate `0dd732df…`, and that its package and versionCode are `kz.qadamx.bccshield.demo` and 26. Rebuilding from `904f84e` instead would produce different bytes under the same versionCode, which the guard rightly rejects. The build 24 file stays in `downloads/` for the older acceptance records that link to it.

## Wallet installer per server (6 Dec 2026)

Pointing the site at build 26 broke every wallet image: `stage-installer.mjs` took the APK only from the site's `current.json`, whose build talks to `saq-bol-mobile-staging`, and refused it for `saq-bol-mobile` (Render manual deploy of `9f3a329` failed; the Railway wallet uses the same step). An installer must never hand out an APK bound to a different server, because the client would land in another database. So the site manifest stays the default, and a wallet whose address differs reads `downloads/wallet-<host>.json` instead, validated by the same rules (team package, version, SHA-256, size). `saq-bol-mobile` is pinned to build 24, the last signed build for its own address. Without a pin the mismatch is still rejected.

## Obfuscation-resistant message check (6 Dec 2026)

Both message checks now undo common disguises before matching: the server rules (`backend/app/integrations/scam_check.py`, ruleset `scam-rules-1.1.0`) and the on-device rules in `frontend/src/lib/message-patterns.mjs`, which the web check and the Android wallet share. In order: NFKC; invisible format characters and combining marks (Mn, Me) are dropped, while precomposed Kazakh letters stay; three or more single letters split by whitespace or by one or two of `. - _ * · • |` (plus Unicode dashes and dot operators) are joined, unless every letter is an ordinary one-letter word (а б в е ж и к о с у я), so "а я в" stays as written; inside words that already contain Cyrillic, Latin lookalikes (a c e o p x y k m t in either case, capital B H, lowercase u n r, i/I as Kazakh і) and Greek ones (α ε ι κ ο π ρ τ χ and Α Β Ε Η Ι Κ Μ Ο Π Ρ Τ Υ Χ) become Cyrillic, and an accented shape counts as its base letter; Latin rule keywords glued to a Cyrillic suffix (SMSке) stay Latin; a 0, 3, 4 or 6 that touches a letter and no other digit becomes о, з, ч or б, so amounts, phones, IBANs and card numbers stay digits and are still masked; @ between two letters becomes а unless it starts an e-mail domain; three or more identical Cyrillic letters collapse to one. Greek ν υ β μ γ η λ are not mapped because none reliably looks like one Cyrillic letter. The browser keeps each folded character tied to its original span, so the highlighted phrase is still exactly what the client typed.

A stretched word collapses to a single letter, so the three rule stems with a real double letter were relaxed (`соо?бщ`, `удален`, `комисс?и`). The on-device code request now also covers a password ("назовите пароль", "құпиясөзді жіберіңіз") and its label says so in both languages. `backend/qa/scam_obfuscation_v1.json` holds 35 vectors that both engines must fold to the same working copy; a 30 000-string differential run found no difference other than the browser collapsing whitespace runs. The 40-case evaluation panel did not move (only the version string changed); its latency was measured again, and the API examples and OpenAPI were re-exported for the new version.

Trade-offs: 4 → ч follows Cyrillic usage, so "п4р0ль" (4 used for а) is still missed. When a whole sentence is spelled out letter by letter, word boundaries are lost and neighbouring words merge ("д е н ь г и с ч е т" → "деньгисчет", "Я с о т р у д н и к" loses "я"). Abbreviations such as "и т. д." and single digits glued to a unit ("3мин") also change in the working copy; that copy is never shown and no rule uses those words.

## Guardian removal waits 24 hours (6 Dec 2026)

A scammer coaching a victim over the phone first asks to remove or silence the relative who would hear about a large transfer. Removal used to be immediate, so that step left no trace for the relative. Now an owner's removal of a consented contact, and switching its notifications off, are stored as `revoke_at` / `mute_at` 24 hours ahead, the same delay as switching off family protection and second confirmation. Until then the contact stays verified and keeps receiving alerts, and the worker immediately sends the contact a Telegram notice in their language saying what was requested and when it takes effect. The owner can cancel with `POST /trusted-contacts/{id}/keep` (a notice not yet sent is dropped). Due changes are applied by the worker every tick and, without a worker, whenever the contact is read under its row lock or the owner's list is opened, so the result never depends on the worker running. Unconfirmed invitations and a contact who leaves on their own (Telegram) still end at once: neither protects anyone yet or is the owner's decision. A pending removal still occupies one of the three slots until it takes effect, so it cannot be used to swap guardians instantly. The new audit events appear in the owner's permission history.

## Verifiable transfer receipt (6 Dec 2026)

Every transfer the bank paused or blocked gets a receipt ("Квитанция" / "Түбіртек") in the transfer detail; a pause that later ends (cancelled by the client, sent after the questions, stopped at release, returned by the timer or an officer) adds its outcome to the same receipt. The core service writes two records to the existing hash-chained audit ledger (`audit_chain`, source `transfer_receipt`): `transfer_decision` when the transfer is scored (receipt code, `hold`/`block`, amount, currency, time, reason codes) and `transfer_resolution` when the pause ends (receipt code, outcome, who acted, resolution code, time). Neither record holds names, phones, IBANs or account ids. A row in `transfer_receipts` (migration `0023`) links the transaction to the code and the two record hashes; it has no foreign key, like the ledger, so deleting demo data never rewrites history.

The client receipt is a fixed statement (`v`, issuer, code, operation id, amount, currency, decision, decision time, reasons, outcome, actor, resolution code and time, the latest record hash, key id) built only from the chained records, then signed with Ed25519 over `saq-bol/transfer-receipt/v1\n` + canonical JSON. The gateway signs the first time the client opens each stage, and only after it has walked the chain from genesis to that record; it stores the signature, the signed record hash and the public key. An edit to a chained record breaks the chain: the check says "altered" and the client endpoint answers 409 `receipt_unverifiable`, and the app tells the client not to forward the receipt and to call 505. An edited stored signature or hash also makes the check say "altered". The client's next view signs again only after the chain has been checked again, because the chain, not the stored signature, is the source of truth. The recipient name and masked IBAN are shown to the paying client from the transaction, exactly as the detail already shows them, and are never signed or published.

Key: `BCC_MOBILE_RECEIPT_KEY` (at least 32 characters) seeds the signing key on a stand, and then only that key is accepted. Without it each process, and so each jury room, makes a random key and the check trusts the public key stored with the receipt. That still catches any edit to the record or the signature, but someone with write access to the database could re-sign; real deployments set the key (an HSM in production). Silent duress holds are chained for audit but have no client receipt (404), because the client must keep seeing "approved" until the money returns.

Public check: the QR holds `/r/{code}.{first 12 hex of the record hash}`, where the code is 128 random bits (`secrets.token_urlsafe(16)`), so ids cannot be guessed or enumerated. `GET /r/{token}` is a script-free kk/ru page (ҚАЗ/РУС links, 48 px targets, strict CSP, `noindex`), and `GET /mobile/v1/receipts/{token}` returns the same answer as JSON. It says only "genuine", "altered" or "not found", plus the decision, outcome, local date and an amount band (under 50 000, 50 000–200 000, 200 000–1 000 000, over 1 000 000 ₸). A check is one indexed lookup, at most two record reads, one signature check and a walk of the chain prefix (the ledger stays small on a stand). It is limited to 30 per minute per address: Redis on a stand, and an in-process window on the jury host, which asks each live room in turn (at most 8) without keeping idle rooms alive. Client route: `GET /mobile/v1/wallet/transfers/{id}/receipt` (client role only; another client's transfer is 404). The wallet draws the QR itself (`www/qr.mjs`, byte mode, level M), and a unit test decodes it with jsQR.

## Persistent wallet on Railway within the trial limits (8 Dec 2026)

The Railway trial allows five services in `angelic-clarity`, and four were taken (core API `saq-bol`, the jury room, `saq-bol-db`, `Redis`). Provisioning a second Redis was refused with "resource provision limit exceeded", so the wallet became the fifth service without servers of its own: a separate database `saq_bol_wallet` on the `saq-bol-db` server and Redis DB 3 (the core API uses DB 0). Rows of the two products never share a database. `scripts/ensure_database.py` creates the database in the pre-deploy step from `BCC_ADMIN_DATABASE_URL`, because Railway SSH would have needed a new key on the owner's account; it accepts only a plain lowercase name on the same server.

The Render history is not copied. The Railway database is reachable only inside Railway, there is no local `pg_dump`, and the jury uses its own room, so a restore three days before the final buys little and risks the stand. The Railway wallet starts from the seeded demo; Render keeps its data and stays the fallback until the final. `scripts/compare_row_counts.py` remains for a later move.

The Telegram worker stays on Render for now: one bot token may be read by exactly one worker, and there is no free service slot. Until the worker moves (planned as an `api+worker` mode in the wallet container, so it still needs no extra service), the Railway wallet runs Telegram in `fake` mode.

Update, 9 Dec 2026: the worker moved. The wallet now starts with `sh scripts/start-persistent.sh all` (API and worker in one container, one replica) and runs Telegram in `test` mode with the owner and trusted-contact chats in its variables; `/ready` reports `guardian: ready`. The Render core API `saq-bol-api` had the same bot in its process and the two pollers kept failing with Telegram's getUpdates conflict, so it is suspended (Resume in Render brings the conflict back). Reasons for Railway over Render for the final: Render's free instances sleep and need up to 50 s to wake, Railway does not; and the site, wallet, SOC and bot then use one stack. Render `saq-bol-mobile` stays up as the wallet fallback without the bot.

## Established recipients are not paused without pressure (8 Dec 2026)

The final benchmark paused 9.8 % of honest transfers (~125 pauses a day per 3 000 clients); on training days 1–30 the reasons were friends paying a bill-split organizer (the organizer's ordinary spending makes its lifetime out/in ratio look like transit, and transit corroborates fan-in, so the collection signals kept full weight) and payroll (sender burst plus the worker's popularity). New rule `ESTABLISHED_RECIPIENT`: when there is no call, post-call request, bank-call denial, remote access or screen share, duress, loan in the last 24 h, new device, active hold, or any complaint about the recipient (a single unverified stop-list report in the 72 h window, an active stop-list entry, a SOC flag), the score drops the weights that an established relationship explains — recipient fan-in, many senders, transit ratio and the ML uplift, plus the sender burst for a known payee — and keeps every other weight and floor rule. It applies to (a) a payee with at least 2 settled transfers, the first at least 7 days ago, so history built inside one scheme does not count; (b) a share of at most the sender's usual amount and 50 000 ₸ to an account with settled transfers to or from at least 3 people that began a month or more ago. Live money movement (instant cash-out, sender pass-through, shared device or network) is never explained away. A call never gets the relief, so "call + established recipient" keeps the ordinary scoring and still pauses whenever it paused before.

Ambiguity resolved: the request named "repeated collections to a shared account". Diagnosed on training days only, that narrow version (≥ 5 senders before today) left 1 634 of 2 007 organizer-share pauses, because almost every organizer in the generator collects for the first time; the chosen version keys on the recipient's own month-old activity instead. All rule constants were fixed before days 31–45 were replayed once.

Result on the frozen days 31–45 (same stream hash `c1df7e4c…`, rules + shipped v3): honest pauses 9.80 % → 2.76 % (1 708 → 480 in 15 days, 114 → 32 a day), fraud money stopped 72.6 % → 72.6 %, every scheme's recall and money unchanged, false blocks 0.086 % unchanged; `evaluate_fraud_model` output identical. "Before" was reproduced twice: the original script on `main` and the new `*_without_established_rule` variants agree exactly. What remains is the organizer paying the restaurant right after the collection (277, new payee plus sender pass-through — the same trace as a mule cashing out) and large first purchases from a new seller (111); neither has an established recipient. Blind spot stated in the evaluation: every fraud recipient in the generator is a fresh account, so the unchanged fraud figure cannot show the real risk of aged, complaint-free drop accounts receiving small shares without a call, or a taken-over account of someone the client knows; stricter options are listed there. The API reads pair and recipient history from the ledger under the sender lock and reports from the stop-list window; without ledger rows the engine falls back to the graph, whose hydrated aggregates only know the last settlement (history can look younger, never older).

## Four-eyes flag lift in the website's officer view (8 Dec 2026)

Since the four-eyes merge, the backend turns an officer's request to lift a recipient flag into a proposal (`202`, `ApprovalOut`) that a second, differently named officer approves through `POST /soc/approvals/{id}/approve`; both calls need `X-SOC-Officer`. No client was updated, so the website's "Снять пометку" was sent without an officer, answered `400 officer_identity_required`, and the flag could never be lifted from the web: compose-demo stayed red because the reviewed demo recipient stayed blocked for every later rehearsal.

The website now follows the backend rather than weakening it. The lift form asks for the officer's login (the same pattern as the backend, `^[A-Za-z0-9][A-Za-z0-9._-]{1,55}$`); the client sends it only in the header and only on the lift and the approval; the Next proxy forwards it only for those two routes, validates it again and allowlists exactly `soc/approvals/{uuid}/approve` (body `{note?}`). A proposal shows "Ждёт подтверждения второго сотрудника" with the proposer and a field for the second officer's login; the backend still refuses self-approval, and the UI says so. The browser demo (static Pages and `BCC_API_MODE=demo`) has no second officer and keeps lifting at once; its approve route answers 404. The server is the authority in both paths: the UI never marks a flag lifted until it re-reads the flag state.

Limit: an open proposal lives in the officer's page. After a reload the flag still reads as flagged and the proposal waits in `GET /soc/approvals`, which the website does not list yet; a new proposal can be made. The officer login is a name, not authentication: the shared SOC service key remains the access boundary, as for the backend's four-eyes design (`docs/API_CONTRACTS.md`, four-eyes).

## Escalating payments to a young payee (9 Dec 2026)

Investment scams were the weakest scheme with money at stake. At the production pause threshold the engine found 32.7 % of cases and stopped 39.7 % of the money, and the same 32.7 % when the scheme was left out of training, so the model was not the answer. Public guidance names the shape: AUSTRAC's November 2026 investment-scam indicators ("start small, grow with trust"), and FICO and Mastercard on scoring the payee side of a payment.

The engine now has `YOUNG_PAYEE_ESCALATION`. It gives the questionnaire when all three hold:

- the payee was first paid 24 hours to 7 days ago;
- the next payment is at least 3× the largest earlier one;
- that payment is at least 100 000 ₸.

It is a floor: it raises the score to 40, never adds to a higher score and never blocks by itself. It never fires in three cases:

- earlier payments of 1 000 ₸ or less, which stay with `TEST_TRANSFER`;
- the first day, where a deposit followed by the full price is ordinary and the new-payee limit and the post-call follow-up rule already apply;
- a pair known only as a `graph_edges` aggregate, whose age and amounts are unknown, so an old payee does not look young after a restart.

The ledger now also returns the largest settled amount of the pair.

The first version had no 24-hour lower bound. It reached 90.0 % of fraud money on the benchmark, but the frozen follow-up pair set (`scripts/payee_followup_replay.py`) showed three honest arms paused (deposit then full price, all within 15 hours) for one extra scam caught. Our generator has no honest "deposit, then the rest" behaviour, so the benchmark could not show that cost. With the lower bound the pair set improves strictly: missed scams 4 → 3, honest pauses 1 → 1. `scripts.evaluate_fraud_model` gives a byte-identical report before and after.

Result on the frozen days 31–45 (same stream hash `c1df7e4c…`, rules + shipped v3, production thresholds):

| Metric | Before | After |
|---|---|---|
| Fraud money stopped | 72.6 % | 87.0 % |
| Investment cases found (leave-one-scheme-out too) | 32.7 % | 81.6 % |
| Investment money stopped | 39.7 % | 83.7 % |
| Honest pauses | 480 | 480, the same split by honest kind |
| False blocks | 0.086 % | 0.086 % |

Of the nine investment cases still missed, two were stopped on days 27–29, before the test window. In the other seven the first top-up came within 24 hours. The "without new-payee rules" ablation also switches this rule off, because with probes disabled it would read a 1 ₸ card check as a real payment. The previous evidence is kept as `docs/evidence/final-benchmark-before-escalation-rule.json`.

Disclosure:

- The numeric thresholds were not tuned: 7 days, 3×, 100 000 ₸ and 24 hours were already engine constants.
- The investment weakness was known from earlier runs on the same held-out days, and the 24-hour bound was added after seeing the pair set. That set is therefore no longer a clean holdout for this rule, and days 31–45 were run once per version; both results are reported.
- The scheme's shape comes from our own generator, so 81.6 % is an upper bound. A scheme spread over more than a week, a top-up within the first day, or steps below 3× passes the rule. A bank would add a longer window and recipient-account data such as account age and inter-bank complaints.
- The fixed false-pause points (0.2–1 %) barely move, because the rule is a pause floor at 40 and those thresholds sit above it.
- "Relative in trouble" and marketplace prepayment remain the weak schemes. In this generator a single first payment to a new payee looks the same as an honest large purchase unless the details were pasted.

## SOC queue ranked by the model's probability (9 Dec 2026)

Problem: the fixed false-alarm points barely moved for any change, at about 50 % of fraud money for 1 % honest alerts, because they rank transfers by the decision score. That score caps the model at the pause floor: ML may add up to 15 points but never above 40. So above 40 the ranking was rules only, even when the model separated cases well. A validation inside the training window (model trained on days 1–20, measured on days 20–30, test days untouched) showed ranking by the model's probability reaching 96.5 % of fraud money at 1 % honest alerts, 92.9 % without the paste feature.

Decision: keep the customer-facing decision exactly as it was and add an alert queue ordered by model probability. `GET /soc/feed?order=risk` orders by `evaluation_snapshot.ml_score` (rows without one last), then risk score, then recency. The order uses JSON extraction that works on SQLite and PostgreSQL, so it needs no migration. The SOC panel has a kk/ru toggle, and the static demo orders the same way. The benchmark reports `ml_ranked_queue` for every model variant. Its cut is fixed on days 1–30 honest transfers and then applied to days 31–45; the test-day "oracle" cut is reported next to it. It also has a variant trained and scored without the paste feature, because in our generator only scams paste.

Result on days 31–45 with the model trained on days 1–30, 1 % budget: 0.62 % honest alerts, 95.2 % of fraud money and 86.2 % of fraud transfers, against 51.6 % by decision score. Without paste: 93.5 % at 0.79 %. The shipped v3 (trained on another generator) gives 61.8 % with the days 1–30 cut and 79.8 % with the test-day cut.

Disclosure: the days 1–30 model learns our own generator, so 95.2 % is an upper bound; v3's 61.8–79.8 % is the more transferable figure. Numbers from other teams use their own data and metrics and are not directly comparable. This changes the order of the SOC queue, not who gets paused.

## /mobile: card and balance on the first screen (9 Dec 2026)

Problem: on a 390 px phone `/mobile` showed four rows of service controls before the balance (header, a full-width green "Jury room", "Team wallet / Android" links, "Home · Aa · Reading mode"), about 200–300 of 844 px. Two equally bright green buttons ("Jury room" and "Send money") competed, and there were three entry points. On desktop the wallet stretched to a ~500 px card.

Decision: one thin dark strip on top carries the mode label, "Jury room" and the APK link. One header row carries the brand, "Aa", ҚАЗ/РУС and a single soft "Sign in" (team wallet). On the phone the home screen has no title row: the tab bar already says "Home", and the screen title stays as an `sr-only` heading. Inner screens keep the back button and title. "Send money" is now the only bright green button. From 960 px the same wallet sits in a phone frame (its body scrolls inside) with a three-step explanation beside it. The tab labels are short ("Тексеру"/"Проверка", ru "Близкие") and never wrap; the home list keeps the full names. The jury link keeps the `.jury-entry` class that the jury-tour QA script reads.

Result: the chrome above the balance went from about 300 px (ru) to about 96 px; the card, balance, "Send money", the protection list and the tab bar all fit in 390×844. Screenshots: `docs/screenshots/mobile-first-screen/{before,after}/`.

## /mobile scenarios, no UUID field, real SOC fixes (9 Dec 2026)

- **Scenarios.** The jury could reach the pause only through three hidden toggles. The transfer screen now offers three "Дайын сценарий / Готовый сценарий" chips that reuse the full layout's presets (`config.presets`). A tap fills the form, then opens the confirmation instead of submitting at once, so the jury still sees the recipient check and presses "Transfer" themselves. Shown only in demo or test-account mode, never in pilot.
- **Sender UUID.** It is a stand detail, so on `/mobile` it is hidden unless `?debug=1` is set or the configuration left it empty. The value stays in the form state.
- **SOC scope.** In production `/soc` redirects to the Railway wallet SOC (`android-app/www`), so the Next.js officer page is not what the jury sees. The fixes went into `android-app/www/soc.css`:
  - The "Участники в ленте" illustration no longer covers the number at ≥1080 px.
  - At 1080–1279 px the feed table uses narrower minimum columns, so the page no longer scrolls sideways; checked at 1100, 1180, 1279 and 1280 px.

## Landing: three items borrowed from Kaspi and Halyk (9 Dec 2026)

From `docs/BANK_DESIGN_COMPARISON.md`, items 1–3.

- **Numbers first (Kaspi).** Every feature card, and the pause block, now opens with one large number, then the title and one sentence. Only numbers the product backs:
  - 15 минут: the cooling-off pause.
  - 505: the call check sends the client to the bank's own number.
  - 1 нажатие: the trusted contact stops the transfer from Telegram.
  - 0 байт: the SMS check runs on the phone.
  - 2 имени: bank directory name against the contact name.
  - 2 стороны: sender and recipient both explain a disputed return.
  - 0 переводов: a seller the client has never paid.
  - 0 страниц: the link check does not open the page.
  - Ст. 190: the police report cites the fraud article.
  - Three sentences were rewritten so each explains its number. Cards in one row share subgrid tracks, so the numbers line up.
- **The product in the hero (Kaspi).** The FxCard in a grey box is replaced with the existing `HeroDemo` phone held on the pause screen, with the live 15:00 countdown. The floating "the bank isn't calling" badge was removed: at 1440 px it covered the phone's second button and had no free spot. The call check keeps its own card. The two unused toast strings were removed.
- **Main button opens the scenarios (Halyk).** With the jury tour on:
  - The hero primary is "Сценарийді байқау / Попробовать сценарий" → `/mobile?screen=transfer`.
  - `TransferPhone` honours `?screen=` (transfer, circle, scam, returns) in its bare `/mobile` layout, so the visitor lands on the three "Готовый сценарий" chips.
  - "Демоны көру / Смотреть демо" (`/mobile?tour=1`) stays as the second button, because `docs/STAGE_STORY.md` starts from it.
  - The Android download leaves the hero but stays in the nav, the closing block and the footer.
  - Without the tour (pilot) the hero keeps the download button.
- Screenshots at 390 and 1440 px in kk and ru: `docs/screenshots/bank-borrow/`. No horizontal overflow; three chips on `/mobile?screen=transfer` in every case.

## One 3D shield shared by the site and the SOC (9 Dec 2026)

Item 4 of `docs/BANK_DESIGN_COMPARISON.md`. Kaspi, Halyk and BCC each carry one 3D object or photo. We used the drawn card as decoration on the landing hero and the `/pitch` cover.

- **The object.** The wallet SOC shows `img3d/shield.webp` on every approved transfer, and the same file was already in `frontend/public/media/3d/shield.webp`, unused. A new `ShieldArt` component (`shield-art.tsx`/`.css`) shows it with a slow float, a floor shadow and an optional green glow; reduced motion stops the float. No new image was added.
- **Where it goes:**
  - The `/pitch` cover, instead of the card. The glow and the "paused · 15:00" / "money on the account" chips arrive two seconds in.
  - The landing's "For the bank" section, above the eyebrow, next to the SOC preview.
  - The `/mobile` desktop explainer (≥960 px), above the eyebrow.
- **Where the card stays:**
  - The `/pitch` freeze slide and the `/pitch/web` hold section, where a freezing account is the story.
  - Inside the app itself: the wallet card, the receipt and the cooling sheet.
  - The `/download/android` phone mock-up, which is an app screen.
- `docs/STAGE_STORY.md` does not mention the card, so the stage script is unchanged.
- Screenshots: `docs/screenshots/shield-3d/`. The landing at 390 and 1440 px, `/mobile` at 1440 px and the `/pitch` cover at 1920 px, kk and ru. No horizontal overflow; the image loads (384 px) in every case.
- **Sharper shield (same day).** The only shield file is 384 px (exported from the team's Figma PDF; no larger original is in the repo or its history), so the 440 px `/pitch` cover was soft on 2× screens.
  - `public/media/3d/shield-1024.webp` (72 KB) is a 4× Real-ESRGAN upscale of that same picture, using the official RealESRGAN_x4plus weights, run on CPU, reduced to 1024 px with Lanczos.
  - The colour and the transparency were upscaled separately, so the edges stay clean on the landing's dark green.
  - A close-up shows the same shape and colours, with no new detail invented: `docs/screenshots/shield-3d/sharpness-before-after.png` (left: the old file stretched by the browser; right: the upscale).
  - `ShieldArt` serves both files through `srcset`/`sizes`. At 2× the `/pitch` cover loads the 1024 px file; the 72 px and 128 px placements keep the 384 px one.
  - The SOC keeps its 384 px file, which is enough for its small feed rows.

## Every page checked; the worst ones fixed (9 Dec 2026)

Everyone agreed the landing was fine and the other pages were not. Every route of the site and of the Railway wallet was opened at 390 and 1440 px in kk and ru: a production build, with the backend on SQLite and seeded demo data. Full list and screenshots: `docs/PAGE_PASS.md`.

- **`/connect` and 404 share one centred status card** (`status-page.css`): brand, kk/ru switch, one main button and one secondary. `/connect` adds the 3D shield and an indeterminate progress bar, because a minute of waiting must read as work.
- **`/mobile` circle and check tabs explain themselves.** Errors became calm amber cards or a one-line note, the bot handle became a chip, and "Guardian" became "Вопросы для самопроверки". `?screen=returns` follows the home screen's rule, so demo mode never opens an error.
- **`/pitch/web` hides the presenter bar** until `?present=1` or the keyboard drives the slides. `/pitch` itself, the stage deck, is unchanged except for a portrait-phone note.
- **Test count updated** to the current run: 1 144 backend, 239 frontend, 81 Android.
- **Railway root (`release.html`) rewritten** in the brand style with a ҚАЗ/РУС switcher; only the `<!-- android-download -->` placeholder is relied on by `backend/tests/test_mobile_readiness.py`.
- **`counterparty.html`** gets a page-scoped class, so `.paper` elsewhere in the wallet is untouched.

## The three page-pass leftovers (9 Dec 2026)

- **Wallet sign-in on a wide screen is three blocks, not two columns of unequal height.** The title and a short "what the wallet does" panel (3D shield and three points) sit left, the form sits right, and the other ways to enter run along the bottom in one row. The panel is decorative (`aria-hidden`) and hidden below 880 px, so the phone sign-in is unchanged.
- **`/pitch/console` on a phone keeps every label on one line.** The four tabs become a 2×2 segmented control; the slide's eyebrow truncates instead of pushing the brand and the counter into two lines. The comparison table still scrolls sideways (a card layout would change the slide for the projector too); a pinned feature column and an edge shadow show there is more to see.
- **"Circle not connected" is a state, not an error.** The members API answers 404 `unavailable` when this deployment has no circle integration; a retry cannot change that, so the tab explains it calmly without a retry button or an empty count. Only 503 and network failures keep the "temporarily unavailable" card with "Обновить". The deployment variables are listed in `docs/PAGE_PASS.md`.
## Model v4: a second opinion on a first payment to a new payee (9 Dec 2026)

Question: should a model trained on days 1–30 of the final generator replace v3, so that the SOC-queue figure (95.2 % of fraud money at 0.62 % honest alerts) becomes the shipped model's figure? No. On checks that never touch days 31–45, that model loses what v3 knows. ROC AUC on v3's own holdout drops 0.988 → 0.813, false positives at raw cutoff 50 rise 3.7 % → 20.8 %, and it finds 0 of 256 dictated transfers during a call (v3: 168). Its 95.2 % stays an in-generator upper bound.

Shipped instead, `bcc-synthetic-rf-v4`: both v3 forests unchanged, plus a third forest for one segment, a first payment to a new payee without a call. It learns v2's routine rows of that segment and days 1–30 of the final bank. Those rows are committed as `backend/app/ml/final_bank_days_1_30.npz` with a manifest hash, because production images install without dev dependencies and cannot replay the generator with fakeredis. The forest has three roles:

- `ML_STEP_UP`: probability ≥ 50 asks the questionnaire. It is a floor at 40, never a block, with kk/ru reasons.
- The capped uplift (≤ 15) stays on v3's forest, so known payees and calls score exactly as in v3.
- `ml_score`, shown to SOC and used for `order=risk`, is the higher of the two forests.

Threshold: out-of-fold probabilities on three ten-day blocks of days 1–30 (`scripts/select_ml_step_up.py`, `docs/evidence/ml-step-up-selection.json`). The rule may add no honest pause. Candidates ran from 50 to 97.5, and 50 (the old raw-model cutoff) was the floor declared beforehand. Every candidate down to 50 added none.

Rejected on off-test evidence, none ever run on days 31–45:

- both forests on days 1–30 plus v3 rows: +28 honest pauses during calls, holdout FPR 6.8 %;
- a balanced no-call forest: holdout FPR 7.0 %;
- an unweighted no-call forest for all payments: +5 honest holds on known payees in the 120-case scenario stand;
- the new forest replacing v3 on new payees: the drop-hub control fell 79.6 → 46.8;
- the maximum of both in the uplift: days 1–30 honest pauses over budget.

Result on the frozen days 31–45 (hash `c1df7e4c…`, one run after the threshold was fixed). v3 in the same run reproduces the earlier evidence exactly:

| Metric | v3 | v4 |
|---|---|---|
| Fraud money stopped | 87.0 % | 89.5 % |
| Fraud transfers stopped | 69.7 % | 75.3 % |
| "Relative in trouble" cases / money | 41.0 % / 59.6 % | 74.4 % / 81.1 % |
| Marketplace prepayment cases / money | 25.0 % / 37.9 % | 65.6 % / 77.8 % |
| Honest pauses | 480 (2.76 %) | 480, identical by honest kind |
| False blocks | 0.086 % | 0.086 % |
| SOC queue, 1 % budget, days 1–30 cut | 61.8 % | 63.3 % |
| Scenario stand | 57/60, 4 honest holds | 58/60, 4 honest holds |

Disclosure: the forest learns the same generator as the test days, and the segment was chosen knowing which schemes were weak on earlier runs of those days, so 74.4 % and 65.6 % are upper bounds. In our generator no honest payer pastes details. In a real bank pasting a card number is common, so the threshold must be re-chosen on the bank's labelled transfers, starting in observation mode. The SOC queue barely improved. Leave-one-scheme-out does not apply to v4.

Qaqpan's public repository has no licence file, so their message test sets were not downloaded or run.

## Merge of main into the page-pass branch (9 Dec 2026)

- **`test_start_persistent.py` fixture: the SOC seed is a quick step.** Since `825f3b3`, `start-persistent.sh all` runs `python -m scripts.seed_soc_demo` in the foreground before both processes. The test's fake `python` ran forever, so the seed never returned and two tests timed out (red on main as well). The fake now exits 0 for the seed and does not log it; the script and the tests' assertions are unchanged.
- **Test count on the site:** 1 482 (1 162 backend, 239 frontend, 81 Android) after model v4's tests.

## Pilot kit: shadow replay of a bank's own history (9 Dec 2026)

A bank cannot change its payment flow to find out whether Saq Bol is worth a pilot, so the first step needs no integration: `scripts.pilot_replay` reads a CSV export of labelled transfers and scores it through the same `AntifraudEngine` inside the bank's perimeter, with no network access. Every transfer is applied as it really happened, whatever Saq Bol would have decided (shadow mode). The graph and velocity state therefore never depend on our decisions, and threshold what-ifs over the recorded scores are exact; the price is that a fraudster's reaction to a pause is not modelled. Input is pseudonymous by construction: columns named like personal identifiers (`iin`, `phone`, `iban`, `card_number`, ...) refuse the run before any row is read, and the outputs carry only the bank's own `transfer_id`. Any invalid row refuses the whole file rather than scoring a partial history. The pause threshold is chosen on the first part of the period within the bank's pause budget and measured once on the rest, the same discipline as the final benchmark. The `ML_STEP_UP` sweep can only raise the shipped threshold or switch the rule off, because lowering it changes which transfers the engine pauses and needs a re-run. State stays in memory (fakeredis from the `mobile-ephemeral` group), so the kit never touches a live Redis. The live payment flow still has no scoring-only mode; that remains a pilot task (docs/PILOT_READINESS.md).

## Remote-control decoy (9 Dec 2026)

- **Trigger:** the phone reports a live remote session (`screen_share_active`) and the payee is new to this sender. An installed AnyDesk/RustDesk alone is not enough; a known payee is never decoyed; the duress PIN takes precedence.
- **"Live session" on Android:** Android 15+ uses the system screen-recording callback (`DETECT_SCREEN_RECORDING`; RustDesk/AnyDesk/TeamViewer capture through MediaProjection, which counts). Mirroring to a presentation display counts on every version. Android 14 and older have no recording signal, so there the enabled accessibility service of a known remote-control app is used; on those phones the "session ended" moment is when that service is switched off, which is weaker. Not compiled in the cloud workspace (no Android SDK): build on a machine with the SDK.
- **Server:** reuses the duress silent path. The transfer is stored `BLOCKED` with `duress_state = "decoy"`; every client-facing read (`shown_status`, transfer view, wallet ledger and analytics, receipt, protection packet, client report list) shows an ordinary success while the state is `decoy`. Unlike a duress hold, the balance is not shown debited: no money left, so nothing has to come back.
- **SOC:** one hold case per transfer (`trigger=remote_decoy`, category `remote_access`) and a stop-list signal with the new verified source `remote_decoy`, which opens the four-eyes proposal at once; a second officer still approves. Migration `0028_remote_decoy` widens the source check.
- **Truth:** `POST /mobile/v1/protection/remote-session/ended` unmasks the client's decoys (`duress_state = "revealed"`, reason shown) and returns the calm kk/ru text. The app calls it when the native signal goes from live to idle and once at start when idle (an app restart during the session). Empty list = nothing to tell.
- **Also fixed for duress holds:** the client's report list and the protection packet no longer show the SOC case of a masked transfer, whose description says "client shown an ordinary success".

## Threshold simulator in SOC analytics (9 Dec 2026)

`GET /mobile/v1/wallet/soc/threshold-simulation?days=&hold=&block=&limit=` replays the last N (default 500, max 2,000) transfers of the 7/30/90-day window under the current 40/75 and a proposed pair of cut-offs. Each transfer keeps its frozen initial `risk_score`; only the thresholds move, so the replay is deterministic and has no model or randomness in it.

- Fraud = a live closed case labelled `confirmed_fraud` (same labels as the policy comparison). Everything else counts as honest, so "honest paused per 1,000" is an upper bound while labels are sparse.
- "Stopped" means paused or blocked. Money sums are KZT only.
- SOC cases per day = (pauses + blocks) / window days, or / the sample's own time span when the sample hit `limit`.
- The wallet never recomputes: sliders re-query the endpoint on release, and the CSV and printed one-page report reuse that response.

## Homepage back to the 9 December version (10 Dec 2026)

Outside feedback on the morning before the final: the homepage got worse and no longer said what Saq Bol does. Compared with `e3e7cd4` (the version the team called fine), three things made it harder to read: feature cards that opened with bare numbers ("505", "0 байт", "0 страниц", "Ст. 190"), a second block of five "additional tools" cards before the bank requirements, and three hero buttons, two of them the same green.

- `landing.tsx`, `landing.css` and `landing-copy.ts` are restored from `e3e7cd4`: the card hero with its two toasts, plain feature cards, no extra block.
- Kept from later work: the layout and contrast fixes (`f1510bc`), "58 / 60" after model v4 (`805fc50`), and the one-tap jury entry. In the hero it is the only green button; the tour is the outlined one and "Попробовать как клиент" is a text link under them. Without the demo flag the hero keeps "Скачать для Android".
- The duress PIN, stop-list, rules, early warning and threshold simulator stay in the product, the pitch and the SOC; only their homepage cards are gone.

## Pitch for the final: 16 slides, held-out numbers, offline copies from the live deck (10 Dec 2026)

Two tasks for the final: update /pitch and show the three differences with honest numbers.

- **Two slides added; still 300 seconds.**
  - Slide 8, duress PIN: an animated phone goes from PIN to an ordinary «Аударым жіберілді» receipt, then «деньги на счёте» and the SOC alarm appear.
  - Slide 13, three differences from `STAGE_STORY.md` §4: Kazakh first with Russian underneath, whatever the switcher says, because the slide is read aloud in Kazakh.
  - To pay for them, seven slides lost 5 s each: scam, blind, layers, drops, SOC, value, arch.
- **No names of other teams on slides.** The differences are worded as what we do, not as attacks on others.
- **Headline numbers are the held-out ones:** 89,5 % of fraud money, 2,8 % honest pauses and 0,086 % false blocks, all on days 31–45, each with «синтетика» on the slide. 58/60 from the stand stays on the homepage and in the Q&A, not as the pitch headline.
  - A test now fails if a figure's file is missing on disk or if «95 % точности» or «готово к продакшену» appears.
- **Evidence links point at `main`** instead of the 26 Nov `codex/final-nov26` branch. On that branch `MODEL_EVALUATION.md` has no v4 numbers and `STAGE_STORY.md` does not exist.
- **SOC and value slides now carry the December features:** four-eyes stop-list, warning other victims of a hub, the remote-access decoy, and client rules (new-payee limit, no night transfers, loan lock).
- **The closing QRs are the live demo and the one-tap jury entry** (`/connect?stand=jury-officer`). The Android download QR is dropped: the APK is frozen and the download page is one tap from the site.
- **PDF and pptx are screenshots of the live deck** (`scripts/pitch-deck/`), so they cannot drift from `/pitch` in content. Each pptx slide has its speaker note.
  - The cost: the pptx is not editable text. Accepted for an offline fallback.

## SOC on a projector (10 Dec 2026)

Checked as `admin_demo` on a local gateway (SQLite, seeded demo) at 1280×720 and 1920×1080, ru and kk; Railway is not reachable from the agent session. Screenshots: `docs/screenshots/final/soc-projector/`.

- **Decisions screen showed the login form.** The screen wrapper only wrapped keys of the legacy `screens` table; `approvals` exists only in the SOC workspace, so it fell back to `loginView` ("Вход в кабинет") inside the SOC shell — since the screen was added on 9 Dec. The wrapper now covers SOC-only keys too; `tests/browser/four-eyes.spec.mjs` fails without the fix.
- **Model-ranked queue in the wallet.** "Сначала новые" was a static label. It is now a toggle to "По риску ML", which asks the existing `GET /soc/feed?order=risk` in all three feed reads (first load, legacy open, background refresh). Default stays newest first; the order resets on sign-out.
- **Projector mode fits 1280×720.** The hero becomes one row (title left, period and mode right, no art, no subtitle) and KPI cards lose their minimum height, so the first feed rows are above the fold. KPI numbers use a smaller clamp so "28 клиентов" stays inside its card.
- **Readable recipient graph.** Node captions use the short name ("Утемисов Т."; the full name stays in a `<title>` and in the linked-accounts list) and edge counts appear only on graphs of ten nodes or fewer; on a 15-node hub they hid the names.
- **Small layout fixes:** feed search wraps under the chips instead of cutting off the last chip; case-state chips wrap at 1280; ML score "—/100" no longer breaks into "—/10 0"; title bar aligned with the 1600px content on wide screens; the proposal id in Decisions does not break.

## Pause reasons and «Aa» for older clients (10 Dec 2026)

Goal: someone who has never seen the app names the pause reason and finds «Aa» within five seconds. Spec with every final kk/ru text and the presenter's 15-second phrase: `docs/PAUSE_REASONS_SPEC.md`.

- **One-line headline per reason.** Each `warning*` key gets a `warning*Short` headline (at most six words, the situation the client is in, no scores). The pause sheet shows the headline in 19 px bold with the existing sentence under it. `warningKeys` and the server reasons are unchanged.
- **Reasons right under the title.** «Почему пауза / Неге кідіріс» used to follow the long description and sat at the bottom of the first phone screen; it now follows the title, so the headline is on the first screen at 390–412 px.
- **«Aa» on the pause sheet itself.** The page header's «Аа» is behind the sheet, so the sheet toolbar gets its own framed 44 px «Аа» (with «Увеличить текст / Мәтінді үлкейту» on wide screens). Both copies share one state through a window event and `saqbol.a11y.large`; with large text on, the decorative frozen card on the first step is hidden to leave room for the reason.
- **Checked by** `frontend/e2e/bank-call-scenario.spec.ts` (kk/ru): exact headline text above the fold, «Аа» in the sheet toolbar ≥ 44 px, toggles and syncs with the header. Not checked: a real first-time user with a stopwatch.
- The Android wallet has no in-app «Aa»; it follows the phone's system font size.

## Web pages in the bank look (10 Dec 2026)

Small, safe changes before the 18:00 freeze, against `docs/DESIGN_SYSTEM.md` (canvas `#F5F5FA`, white panels, green `#00875C`, no stock photos, no dark page backgrounds, one primary action). Screenshots before/after at 1440 and 390: `docs/screenshots/final/web-pages/`.

- **Jury room (`/jury/`):** the Tien Shan stock photo is replaced by a light green panel with the SOC's 3D shield and «Защита переводов / Аударымдарды қорғау»; canvas, radii and greens moved to the tokens; the black «Открыть с историей» button becomes outlined, so the one-tap role buttons are the only filled actions. `alatau-*.webp` removed.
- **Wallet sign-in:** the dark full-page stage becomes the `#F5F5FA` canvas in the light theme (the dark theme keeps it); the language button gets its own row above the card on desktop instead of sitting on its corner. The green card panel stays as brand art.
- **`/jury/results`:** same canvas, Onest, white bordered panels, green buttons and a «Saq Bol × BCC» mast. It still shows both languages side by side; moving it to the ҚАЗ/РУС switch changes strings the backend tests pin and is left for after the final.
- **`/jury/trial` and `/connect`:** checked at 1440 and 390 in kk/ru, already on the tokens; no change. SOC: see «SOC on a projector».
