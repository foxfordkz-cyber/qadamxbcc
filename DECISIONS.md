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
