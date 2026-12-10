import { copyDraftData, hasOwn, requestId as newRequestId } from "./compat.mjs";
import { cashWindow, uuidForCash } from "./cash-window.mjs";
import { caseEvidenceView, caseLedgerView } from "./case-evidence.mjs";
import { messageMatches } from "./vendor/message-patterns.mjs";
import {revealChartSelection,stepChart} from "./spending-chart.mjs";
import { layoutNetwork, graphCamera } from "./network-graph.mjs";
let camera, caseTransaction=null, caseNetwork=null, graphSubject="";
import { ledgerTime } from "./wallet-date.mjs";
import { canUseTransferKey, verifyWithDevice } from "./transfer-key.mjs";
import { brandReports } from "./brand-reports.mjs";
import { participantStatements } from "./participant-statements.mjs";
import { disputeView } from "./dispute.mjs";
import { pinInput, pinSetup, pinView, validPin } from "./pin.mjs";
import { deviceSignals } from "./device-signals.mjs";
import { revealDecoys, revealView, watchRemoteSession } from "./remote-decoy.mjs";
import { changes as ruleChanges, rulesView } from "./rules.mjs";
import { emptyMule, muleView, requestBody as muleBody } from "./mule.mjs";
import { walletUI, icon, cardThumbnail, formatTenge as amount } from "./wallet.mjs";
import { serviceDesk } from "./service-desk.mjs";
import { familyView, checkView, packetContent, secondConfirmationView, secondSettingsView } from "./guardian.mjs";
import { packetView } from "./packet.mjs";
import { pauseReasons, pauseWhy } from "./pause-why.mjs";
import { hasReceipt, receiptView } from "./transfer-receipt.mjs";
import { canConfirmPayee, checkPayee, manualPhoneField, needsCallAnswer, payeeDetailFields, payeeVerdict, phoneNumber, submissionContext } from "./payee-check.mjs";
import { readScreenshot } from "./screenshot.mjs";
import { takeShared, onShared, markPhrases } from "./share-inbox.mjs";
import * as identity from "./identity.mjs";
import { PUBLIC_DEMO, openExternal, installedBuild } from "./native.mjs";
const product = document.documentElement.hasAttribute("data-product");
let initializingAccount = product;
let rememberLogin = true, restoreFailed = false;
let receiptPacket = null;
let deviceReceipt = null;
let partnerSignal = null;
let graphAnchor = null;
let participantView = null, interviewHref = "";
let dispute = null, certificate = null, certificateCheck = null, disputeQueue = null;
let ownerScope = "", account = null, reportDraft = null, invitation = null, caseEvents = [];
const defaultLedger=()=>({q:"",status:"",direction:"",day:"",through:"",days:""});
let mule=emptyMule();
let sharedItem=null, sharedScan=null;
let ledgerFilter=defaultLedger(),summary=null,circle=null,reportHistory=[],requests=[],caseEvidence=null,selfReport=null;
let callbackView=null, queueSnapshot=null, callbackAttempt=null;
let awaitingReplyCount=0, nextCallbackCheck=0;
let homeNotices=[], homeInboxUnavailable=false, nextHomeInboxRead=0;
let simHold=CURRENT_HOLD,simBlock=CURRENT_BLOCK;
let walletDays=7,socDays=7,selectedDay=null,caseFilter="",caseOffset=0,backStack=[];
let awaitingFirstAction = false;

function caseListPath() {
  const params = new URLSearchParams({offset: String(caseOffset)});
  if (caseFilter) params.set("state", caseFilter);
  if (awaitingFirstAction) params.set("awaiting_first_action", "true");
  return "/wallet/cases?" + params;
}
let lastRead=null;
let viewRevision=0, loginName="", projector=false, feedOrder="recent";
let polling=false, pollBackoff=new PollBackoff(), pollFailure="";
const webWallet=document.documentElement.hasAttribute("data-web-wallet");
const juryWallet=document.documentElement.hasAttribute("data-jury-wallet");
let guardRefreshed = "", guardReceived = 0;
let scanText = "", reportChoice = false;
let privateMatches = null, signalChoices = [], attachedTo = null;
const signalText = {
  bankClaim:["Представляются банком или полицией","Банк немесе полиция атынан сөйлейді"],
  safeAccount:["Просят перевод на безопасный счёт","Қауіпсіз шотқа ақша аударуды сұрайды"],
  secrecy:["Просят хранить тайну или установить приложение","Құпия сақтауды немесе қолданба орнатуды сұрайды"],
  codeRequest:["Просят передать код или пароль","Растау кодын немесе құпиясөзді сұрайды"],
};
let drafts = {byOperation:{}, last:null};
const reportKey = id => id || "general";
function readDrafts(value) {
  if (value?.version === 2) return value;
  if (!value) return {version:2, byOperation:{}, last:null};
  const key = reportKey(value.transaction_id);
  return {version:2, byOperation:{[key]:value}, last:key};
}
function persistDrafts() {
  const slot = "report." + ownerScope;
  const snapshot = copyDraftData(drafts);
  const write = savingDraft.catch(() => {}).then(() => identity.write(slot, snapshot));
  savingDraft = write;
  return write;
}
function selectReport(id) {
  reportTx = id || null;
  reportDraft = drafts.byOperation[reportKey(reportTx)] || null;
  reportChoice = false;
}
function reportContext(id) {
  return id ? T("Связанная операция","Байланысты операция") + " · " + E(id) :
    T("Без привязки к переводу","Аударымға байланыстырылмаған");
}
let savingDraft = Promise.resolve(), reportTx = null;
let presetMode = false, mutationOutcome = false, expiryChecked = null;
const accountLabel = () => T("Учебный счёт · виртуальные средства", "Оқу шоты · виртуалды қаражат");
const pendingKey = () => "qadam.mobile.pending." + ownerScope;
async function savePending(id) {
  if (product) await identity.write("pending." + ownerScope, {id});
  const saved = putLocal(pendingKey(), id);
  if (!saved && !product) throw new Error("storage unavailable");
  pending = id;
}
async function loadOwner(g, subject) {
  loginName="";
  gateway = g;
  g.onExpired = () => {
    if (gateway !== g) return;
    clearVisible();
    void identity.write("session", null).catch(() => {});
    error = errText(401);
    render();
  };
  ownerScope = await identity.scopeKey(g.origin, subject);
  const durable = product ? await identity.read("pending." + ownerScope) : null;
  pending = durable?.id ?? getLocal(pendingKey(), "");
  const old = getLocal("qadam.mobile.pending", "");
  if (!pending && old && getLocal("qadam.gateway", "") === g.origin && g.role === "client") {
    try {
      await g.api("transfers/" + old);
      await savePending(old); putLocal("qadam.mobile.pending", "");
    } catch { /* Preserve an unproven legacy request in quarantine. */ }
  }
  if (product) {
    await savingDraft.catch(() => {});
    drafts = readDrafts(await identity.read("report." + ownerScope));
    invitation = await identity.read("invite." + ownerScope);
  }
  offset = 0;
  let target=null;
  if(webWallet){
    const url=new URL(location.href);
    const id=url.searchParams.get("operation"),report=url.searchParams.get("report");
    const valid=value=>/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(value||"");
    if(valid(id))target=["detail",id];else if(valid(report))target=["reportDetail",report];
    history.replaceState({wallet:true,page:"home",scope:ownerScope,depth:0},"",location.pathname);
  }
  await open("home");
  if(target && g.role!=="platform_admin")await open(...target);
  if(sharedItem && g.role==="client")await deliverShared();
}
function clearVisible() {
  viewRevision++;pollBackoff=new PollBackoff();pollFailure="";projector=false;feedOrder="recent";loginName="";
  if(webWallet)history.replaceState({wallet:true},"",location.pathname);
  mule=emptyMule(); scanText=""; privateMatches=null; signalChoices=[]; attachedTo=null; reportChoice=false; drafts=readDrafts(null);
  workspaceRead=null; lastRead=null;
  deviceReceipt = partnerSignal = graphAnchor = null;
  participantView = null; interviewHref = "";
  dispute = certificate = certificateCheck = disputeQueue = null;
  account = reportDraft = invitation = evaluation = data = draft = selectedId = scanResult = null;
  summary=circle=caseEvidence=null;ledgerFilter=defaultLedger();reportHistory=[];requests=[];walletDays=socDays=7;simHold=CURRENT_HOLD;simBlock=CURRENT_BLOCK;caseFilter="";caseOffset=0;selectedDay=null;backStack=[];
  awaitingFirstAction = false;
  callbackView=queueSnapshot=callbackAttempt=null;
  awaitingReplyCount=nextCallbackCheck=0;
  homeNotices=[];homeInboxUnavailable=false;nextHomeInboxRead=0;
  stopDecoyWatch?.(); stopDecoyWatch = null; decoyWatched = null; decoyReveal = null;
  gateway = null; step = offset = 0; pending = ownerScope = query = filter = "";
  answers = {}; caseNetwork = caseTransaction = null; caseEvents = []; casePageCursor = null; reportTx = null; expiryChecked = null; page = "login"; presetMode = false;
}
import { SAMPLE } from "./soc-sample.mjs";
import { Gateway, gatewayOrigin, remainingSeconds } from "./gateway.mjs";
import { installBackHandler } from "./native.mjs";
import { currentTheme, toggleTheme } from "./theme-mode.mjs";
import { socUI } from "./soc-ui.mjs";
import { CURRENT_BLOCK, CURRENT_HOLD, clampThresholds, simPath, simRows } from "./threshold-sim.mjs";
import { PollBackoff, pollInterval } from "./poll-backoff.mjs";

const root = document.querySelector("#app");
const E = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const getLocal = (key, fallback) => {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
};
const putLocal = (key, value) => {
  try {
    localStorage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
};
let lang = getLocal("qadam.language", "kk") === "ru" ? "ru" : "kk";
const T = (ru, kk) => (lang === "ru" ? ru : kk);
// Remote-control decoy: the truth is shown once the remote session is over.
let decoyReveal = null, decoyWatched = null, stopDecoyWatch = null;
function watchDecoys(g) {
  if (decoyWatched === g) return;
  stopDecoyWatch?.();
  decoyWatched = g;
  stopDecoyWatch = watchRemoteSession(async () => {
    if (gateway !== g) return;
    const result = await revealDecoys(g).catch(() => null);
    if (result && gateway === g) { decoyReveal = result; render(); }
  });
}
let gateway = null,
  chosenRole = "client",
  page = "login",
  loading = false,
  error = "",
  data = null;
let evaluation = null,
  receivedAt = 0,
  selectedId = null,
  filter = "",
  offset = 0,
  query = "";
let pending = "",
  draft = null,
  step = 0,
  answers = {},
  scanResult = null;
let sampleId = null;
let loginOrigin = getLocal("qadam.gateway", "10.0.2.2:18001"),
  casePageCursor = null;
const statuses = {
  approved: ["Одобрено", "Мақұлданды"],
  cooling_off: ["Пауза", "Үзіліс"],
  blocked: ["Отклонено", "Қабылданбады"],
  cancelled: ["Отменено", "Тоқтатылды"],
};
const productStatuses={approved:["Выполнен","Орындалды"],cooling_off:["На проверке","Тексерілуде"],blocked:["Отклонён","Қабылданбады"],cancelled:["Отменён","Тоқтатылды"]};
const status = (value) => product && productStatuses[value] ? T(...productStatuses[value]) : (statuses[value] ? T(...statuses[value]) : value);
const when = ledgerTime;
const button = (action, label, style = "primary", attributes = "") =>
  `<button class="${style}" data-action="${action}" ${attributes} ${loading ? "disabled" : ""}>${E(label)}<span aria-hidden="true">→</span></button>`;
const title = (heading, intro = "") =>
  `<div class="heading"><h1 tabindex="-1">${E(heading)}</h1>${intro ? `<p>${E(intro)}</p>` : ""}</div>`;
const input = (name, label, value = "", type = "text", extra = "") =>
  `<label>${E(label)}<input name="${name}" type="${type}" value="${E(value)}" ${extra}></label>`;
const api = (...args) => gateway.api(...args);

document.addEventListener("change", async event => {
  const input = event.target;
  if (!input.matches?.("[data-dispute-file]") || !dispute?.statement || !input.files?.[0]) return;
  const file = input.files[0], id = dispute.statement.original_id;
  await perform(async () => {
    if (file.size > 8192) { certificateCheck = {authentic:false}; return; }
    let parsed;
    try { parsed = JSON.parse(await file.text()); }
    catch { certificateCheck = {authentic:false}; return; }
    try { certificateCheck=await gateway.request("/wallet/disputes/"+id+"/verify","POST",parsed); }
    catch (err) {
      if (err.status !== 422) throw err;
      certificateCheck={authentic:false};
    }
  });
});
const errText = (code) =>
  ({
    0: T(
      "Сервер не ответил. Результат неизвестен: проверьте историю и не отправляйте перевод повторно.",
      "Сервер жауап бермеді. Нәтиже белгісіз: тарихты тексеріңіз, аударымды қайта жібермеңіз.",
    ),
    401: T(
      "Сессия истекла. Войдите снова.",
      "Сессия аяқталды. Қайта кіріңіз.",
    ),
    426: T("Версия приложения несовместима с сервером. Скачайте обновление с сайта Saq Bol.","Қолданба нұсқасы сервермен үйлеспейді. Жаңартуды Saq Bol сайтынан жүктеңіз."),
    403: T(
      "У этой роли нет доступа к действию.",
      "Бұл рөлге әрекет қолжетімсіз.",
    ),
    404: T(
      "Запись не найдена или недоступна этому пользователю.",
      "Жазба табылмады немесе осы пайдаланушыға қолжетімсіз.",
    ),
    409: T(
      "Данные уже изменились. Обновите экран и повторите.",
      "Деректер өзгерген. Экранды жаңартып, қайталаңыз.",
    ),
    422: T(
      "Проверьте поля. Не вводите настоящие банковские данные и коды.",
      "Өрістерді тексеріңіз. Нақты банк деректері мен кодтарды енгізбеңіз.",
    ),
    428: T(
      "Ключ не подтвердил перевод. Проверьте сумму и получателя и повторите в браузере, где подключили ключ.",
      "Кілт аударымды растамады. Сома мен алушыны тексеріп, кілт қосылған браузерде қайталаңыз.",
    ),
    429: T(
      "Достигнут лимит запросов. Попробуйте позже.",
      "Сұрау шегіне жеттіңіз. Кейінірек қайталап көріңіз.",
    ),
    503: T(
      "Сервис временно недоступен. Попробуйте ещё раз.",
      "Қызмет уақытша қолжетімсіз. Қайта көріңіз.",
    ),
  })[code] ?? T("Не удалось выполнить действие.", "Әрекет орындалмады.");
let failureState = null;
function failureText({status,login,offline,mutation,report,code}) {
  if (code === "soc_review_required") return T("Риск всё ещё высокий. Перевод проверит сотрудник банка. Деньги на счёте.", "Тәуекел әлі жоғары. Аударымды банк қызметкері тексереді. Ақша шотта.");
  if (code === "pin_required") return T("Введите PIN подтверждения.", "Растау PIN-ін енгізіңіз.");
  if (code === "self_approval_refused") return T("Своё предложение подтвердить нельзя. Нужен второй сотрудник: войдите под officer2_demo на другом устройстве.",
    "Өз ұсынысыңызды растай алмайсыз. Екінші қызметкер керек: басқа құрылғыдан officer2_demo атымен кіріңіз.");
  if (code === "approval_not_pending") return T("Решение уже принято другим сотрудником. Список обновлён.", "Шешімді басқа қызметкер қабылдап қойды. Тізім жаңартылды.");
  if (code === "stoplist_entry_active") return T("Этот получатель уже в стоп-листе.", "Бұл алушы тоқтату тізімінде бар.");
  if (code === "approval_not_found") return T("Предложение не найдено. Обновите список.", "Ұсыныс табылмады. Тізімді жаңартыңыз.");
  if (code === "pin_invalid") return T("Неверный PIN. Перевод не отправлен.", "PIN қате. Аударым жіберілмеді.");
  if (code === "pin_locked") return T("Слишком много неверных PIN. Повторите через 15 минут.", "Қате PIN тым көп. 15 минуттан кейін қайталаңыз.");
  if (code === "disputed_amount_reserved") return T("Эта сумма затрагивает спорное зачисление. Проверьте доступный остаток.",
    "Бұл сома даулы түсімді қамтиды. Қолжетімді қалдықты тексеріңіз.");
  return offline ? T("Нет интернета. Подключитесь и повторите.", "Интернет жоқ. Қосылып, қайталаңыз.")
      : login && status === 401 ? (juryWallet
        ? T("Неверный логин или пароль. Сверьте данные своей роли в комнате жюри.", "Логин немесе құпиясөз қате. Қазылар бөлмесінен өз рөліңіздің деректерін тексеріңіз.")
        : T("Неверный логин или пароль. Здесь нужен пароль команды. Для данных жюри откройте вход для жюри.", "Логин немесе құпиясөз қате. Мұнда команданың құпиясөзі қажет. Қазыларға берілген құпиясөзбен қазылар бөлмесіне кіріңіз."))
      : report && status === 429 ? T("Обращение не отправлено. Попробуйте позже. За 24 часа можно отправить до пяти обращений.", "Өтініш жіберілмеді. Кейінірек қайталап көріңіз. 24 сағат ішінде бес өтінішке дейін жіберуге болады.")
      : status === 499 ? T("Вход отменён. Можно выбрать другой способ.", "Кіру тоқтатылды. Басқа тәсілді таңда.")
      : login && (status === 0 || status >= 500) ? T("Сервис входа пока недоступен. Попробуйте ещё раз чуть позже.", "Кіру қызметі әзірге қолжетімсіз. Сәл кейінірек қайталап көріңіз.")
      : status === 0 && !mutation ? T("Сервис не ответил. Обновите экран.", "Қызмет жауап бермеді. Экранды жаңартыңыз.")
      : errText(status);
}
async function perform(task) {
  if (loading) return;
  ++viewRevision;
  loading = true;
  error = ""; failureState=null;
  render();
  try {
    await task();
  } catch (failure) {
    if (failure.status === 409 && page === "case" && data?.id) {
      try {
        const id = data.id;
        data = await api("integrations/guardian/soc/cases/" + id);
        caseEvents = (await api("integrations/guardian/soc/cases/" + id + "/history")).items;
      } catch { data = null; }
    }
    failureState = {status:failure.status,code:failure.code,login:page==="login",report:page==="report",offline:!navigator.onLine,mutation:mutationOutcome};
    error = failureText(failureState);
    if (failure.status === 401 && page !== "login") {
      if (product) await identity.write("session", null);
      clearVisible();
    }
  } finally {
    loading = false; mutationOutcome = false;
    render();
  }
}
if (pending && !/^[0-9a-f-]{36}$/i.test(pending)) pending = "";
function accept(value) {
  evaluation = value;
  selectedId = value.transaction_id;
  receivedAt = Date.now();
}
let workspaceRead=null;
async function readWorkspace(next) {
  const g=gateway, revision=++viewRevision;
  const state={pending:new Set(),updatedAt:null};
  workspaceRead=state;
  const current=()=>gateway===g && revision===viewRevision && page===next;
  const panels = [];
  const panel=(name,request,accept)=>{
    state.pending.add(name);
    panels.push(async()=>{
      try {
        const value=await request();
        if(current()){accept(value);state.updatedAt=new Date();}
      } catch(e) {
        if(current()) {
          error=errText(e.status);
        }
      } finally {
        state.pending.delete(name);
        if(current())render();
      }
    });
  };
  if(next==="home" && g.role==="client") {
    panel("account",()=>g.request("/account"),v=>{account=v});
    panel("ledger",()=>g.request("/wallet/operations?limit=3"),v=>{data=v});
    panel("summary",()=>g.request("/wallet/analytics?days=7"),v=>{summary=v});
  } else if(next==="home" && g.role==="admin") {
    panel("summary",()=>g.request("/wallet/soc?days="+socDays),v=>{summary=v});
    const params=new URLSearchParams({offset:String(offset),limit:"20"});
    if(filter)params.set("status",filter);
    if(query)params.set("q",query);
    if(feedOrder==="risk")params.set("order","risk");
    panel("feed",()=>g.api("soc/feed?"+params),v=>{data=v});
  } else if(next==="cases") {
    if(juryWallet) panel("disputes",()=>g.request("/wallet/disputes"),v=>{disputeQueue=v;});
    panel("cases",()=>g.request(caseListPath()),v=>{data=v;socCasesAt=soc.time(Date.now(),false);});
    panel("queue",()=>g.api("integrations/guardian/soc/cases/analytics"),v=>{queueSnapshot=v});
  } else {
    panel(next,()=>g.request(next==="staff"?"/admin/staff":"/admin/metrics"),v=>{data=v});
  }
  render();
  await Promise.all(panels.map(load=>load()));
}
// SOC analytics plus the threshold replay; a missing simulator never hides the rest of the page.
const socAnalyticsRead=g=>Promise.all([
  g.request("/wallet/soc?days="+socDays+"&include_policy=true"),
  g.request(simPath(socDays,simHold,simBlock)).catch(e=>{if(e.status===401)throw e;return null;}),
]).then(([d,sim])=>({...d,threshold_simulation:sim}));
async function rerunSimulation(focus){
  const g=gateway,rev=viewRevision,card=root.querySelector(".sx-sim");
  card?.setAttribute("aria-busy","true");
  const status=root.querySelector("[data-sim-status]");
  if(status)status.textContent=T("Пересчитываем…","Қайта есептеп жатырмыз…");
  const want=[simHold,simBlock];
  const sim=await g.request(simPath(socDays,simHold,simBlock)).catch(e=>{if(e.status===401)throw e;return null;});
  // A newer slider move or another screen wins over this response.
  if(g!==gateway||rev!==viewRevision||page!=="socAnalytics"||want[0]!==simHold||want[1]!==simBlock||!data)return;
  data={...data,threshold_simulation:sim};
  render();
  if(focus)root.querySelector('[name="'+focus+'"]')?.focus({preventScroll:true});
}
function printSimulation(){
  const sim=data?.threshold_simulation;
  if(!sim)return;
  const rows=simRows(T).map(r=>r.label+": "+(sim.current[r.key]??"—")+" → "+(sim.proposed[r.key]??"—"));
  const lines=[T("Изменение порогов антифрода","Антифрод шектерін өзгерту"),
    T("Пауза","Кідіріс")+" "+sim.current.hold_threshold+" → "+sim.proposed.hold_threshold+" · "+T("Блок","Бұғат")+" "+sim.current.block_threshold+" → "+sim.proposed.block_threshold,...rows];
  // Print only the one-page management report: a detached copy sits directly under <body>.
  const sheet=document.createElement("div");
  sheet.id="sim-print";
  sheet.innerHTML=root.querySelector(".sim-report")?.outerHTML||"";
  document.body.append(sheet);
  document.body.classList.add("print-sim");
  const done=()=>{document.body.classList.remove("print-sim");sheet.remove();};
  window.addEventListener("afterprint",done,{once:true});
  return Promise.resolve(identity.printPacket(lines)).finally(()=>setTimeout(done,1000));
}
async function open(next, id, remember=true) {
  if (loading) return;
  if (!gateway?.token && next !== "login") return;
  if (gateway?.role==="platform_admin" && !["home","staff","settings","login"].includes(next)) next="home";
  if (next==="staff" && gateway?.role!=="platform_admin") return;
  if (next==="callbacks" && gateway?.role!=="client") return;
  if (next==="rules" && gateway?.role!=="client") return;
  if (next==="pin" && gateway?.role!=="client") return;
  if (next==="confirmCancel" && (gateway?.role!=="client" || !id)) return;
  if (next==="receipt" && (gateway?.role!=="client" || !id)) return;
  if(product && remember && page!==next && page!=="login") {
    if(["home","history","analytics","settings","cases","safety","socAnalytics","staff"].includes(next))backStack=[];
    else backStack.push({page,id:page==="case"||page==="reportDetail"?data?.id:selectedId});
  }
  if (webWallet && remember && page!=="login" && next!==page) {
    const key = next==="detail" || next==="confirmCancel" ? "operation" : next==="reportDetail" ? "report" : null;
    const url=new URL(location.pathname,location.origin);
    if(key && id)url.searchParams.set(key,id);
    history.pushState({wallet:true,page:next,id:id||null,scope:ownerScope,depth:(history.state?.depth||0)+1}, "", url);
  }
  const samePage=page===next;
  if(next==="mule" && !samePage)mule=emptyMule();
  workspaceRead=null;
  receiptPacket=null;
  participantView = null; interviewHref = "";
  dispute = certificate = certificateCheck = null;
  lastRead={page:next,id};
  if (next==="confirmCancel") evaluation = null;
  page = next;
  privateMatches=null; attachedTo=null; sharedScan=null;
  if (!["reports","reportDetail"].includes(next)) signalChoices=[];
  if(!samePage || !["home","cases","staff"].includes(next))data=null;
  if(next==="home" && !samePage)summary=null;
  callbackView=queueSnapshot=null;
  if (next==="home") {
    awaitingReplyCount=nextCallbackCheck=nextHomeInboxRead=0;
    homeNotices=[];homeInboxUnavailable=false;
  }
  error = "";
  scanResult = null;
  if (id && !["graph","case","reportDetail","incoming"].includes(next)) selectedId = id;
  if (next !== "questionnaire") {
    answers = {};
    step = 0;
  }
  if(product && (next==="home" || next==="staff" || next==="cases" && gateway.role==="admin")) {
    window.scrollTo(0,0);
    const ready=readWorkspace(next);
    if(next==="home" && gateway?.role==="client") void refreshHomeInbox();
    await ready;
    return;
  }
  await perform(async () => {
    if (next==="cash") data=await gateway.request("/wallet/cash");
    else if (next==="rules") {
      const [rules,lock]=await Promise.all([gateway.request("/protection/rules"),gateway.request("/protection/credit-lock")]);
      data={rules,lock};
    }
    else if (next==="pin") data=await gateway.request("/protection/pin");
    else if (next==="mule") {
      const [incoming,mine]=await Promise.all([gateway.request("/wallet/mule-report/incoming"),
        gateway.request("/wallet/mule-report").catch(e=>{if(e.status===401)throw e;return {items:[]};})]);
      data={incoming:incoming.items||[],mine:mine.items||[]};
    }
    else if (next==="brandReports") data=await gateway.request("/wallet/brand-reports");
    else if (next==="home" && gateway.role==="platform_admin") data=await gateway.request("/admin/metrics");
    else if (next==="staff") data=await gateway.request("/admin/staff");
    else if (next==="callbacks") data=await gateway.request("/callbacks");
    else if (next==="approvals") {
      const [session,pending,approved,rejected,chain]=await Promise.all([gateway.request("/session"),api("soc/approvals"),
        api("soc/approvals?state=approved&limit=5"),api("soc/approvals?state=rejected&limit=5"),api("audit/verify")]);
      const decided=[...approved,...rejected].sort((a,b)=>String(b.decided_at).localeCompare(String(a.decided_at))).slice(0,6);
      data={me:session.officer||"",pending,decided,chain};
    }
    else if (next === "home" || next === "history") {
      if(product && gateway.role==="client") {
        const params=new URLSearchParams({offset:String(offset),limit:"20"});
        for(const [k,v] of Object.entries(ledgerFilter))if(v)params.set(k,v);
        data=await gateway.request("/wallet/operations?"+params);
      }else if (gateway.role === "admin") {
        if(product)summary=await gateway.request("/wallet/soc?days="+socDays);
        data = await api(
          `soc/feed?limit=20&offset=${offset}${filter ? `&status=${filter}` : ""}${query ? `&q=${encodeURIComponent(query)}` : ""}${feedOrder === "risk" ? "&order=risk" : ""}`,
        );
      } else {
        data = await gateway.request(`/transfers?limit=20&offset=${offset}`);
        if (product && next === "home") account = await gateway.request("/account");
      }
    } else if(next==="analytics") data=await gateway.request("/wallet/analytics?days="+walletDays);
    else if(next==="socAnalytics")data=await socAnalyticsRead(gateway);
    else if(next==="incoming"){
      data=await gateway.request("/wallet/incoming/"+id);
      participantView=await gateway.request("/wallet/participant-statements/"+id).catch(e=>{if(e.status!==404)throw e;return null;});
      if (juryWallet) dispute = await gateway.request("/wallet/disputes/"+id).catch(e => {
        if (e.status === 404) return null; throw e;
      });
    }
    else if(product && next==="safety") [account,circle,summary]=await Promise.all([gateway.request("/account"),api("trusted-contacts"),
      summary ? Promise.resolve(summary) : gateway.request("/wallet/analytics?days=7").catch(e=>{if(e.status===401)throw e;return null;})]);
    else if (next === "family") {
      const [family, second] = await Promise.all([
        gateway.request("/protection/family"),
        gateway.request("/protection/second-confirmation").catch(error => {
          if (error.status === 404) return null;
          throw error;
        }),
      ]);
      data = {...family, second};
    }
    else if (next === "receipt") {
      try { data = await gateway.request("/wallet/transfers/"+selectedId+"/receipt"); }
      catch (e) {
        if (e.status === 404) data = {unavailable:true};
        else if (e.status === 409) data = {unverifiable:true};
        else throw e;
      }
    }
    else if (next === "guard" || next === "packet") {
      data = await gateway.request("/protection/"+selectedId+(next === "guard"?"/check":"/packet"));
      guardReceived=Date.now();
    } else if (product && next === "transfer") {
      account = await gateway.request("/account");
    } else if (next === "review" && draft) {
      const reviewed = draft;
      // A server without this route has no PINs; the transfer itself still enforces them.
      const [pins, check] = await Promise.all([
        gateway.role === "client" ? gateway.request("/protection/pin")
          .catch(e => { if (e.status === 401) throw e; return null; }) : null,
        product && reviewed.payee ? checkPayee(reviewed, api, account?.recipients, account?.supports_call_question) : null,
      ]);
      reviewed.pinNeeded = pins?.configured === true;
      if (check && page === "review" && draft === reviewed) data = check;
    } else if (next === "detail") {
      const g = gateway, id = selectedId, rev = viewRevision;
      const current = () => gateway === g && page === "detail" && selectedId === id && viewRevision === rev;
      const detail = await g.api("transfers/"+id);
      if (!current()) return;
      accept(detail);
      void g.request("/wallet/participant-statements/"+id).then(value=>{
        if(current()){participantView=value;render();}
      }).catch(e=>{if(current() && e.status!==404){error=errText(e.status);render();}});
      if (juryWallet && g.role === "admin") {
        void g.request("/wallet/disputes/"+id).then(value => {
          if (current()) { dispute=value; render(); }
        }).catch(() => {});
      }
      if (juryWallet && (g.role === "admin" || account?.transfer_key_enrolled)) {
        void g.request("/protection/transfer-key/receipts/"+id).then(proof => {
          if (current()) { deviceReceipt = {id, ...proof}; render(); }
        }).catch(() => {});
      }
      if (product && g.role === "client") {
        void g.request("/protection/"+id+"/packet").then(packet => {
          if (current() && packet.transaction_id === id) { receiptPacket=packet; render(); }
        }).catch(() => {
          if (current()) {receiptPacket={unavailable:true}; render();}
        });
      }
      if(product && gateway.role==="client" && evaluation.status==="cooling_off") data=await gateway.request("/protection/"+selectedId+"/check");
    } else if (next === "confirmCancel") {
      const current = await api(`transfers/${id}`);
      if (current.transaction_id !== id) throw new Error("transaction_mismatch");
      accept(current);
      if (current.status !== "cooling_off") page = "detail";
    } else if (next === "graph") { data = await api(`soc/graph/${id}?depth=2`); graphSubject = id; }
    else if (next === "timeline")
      data = await api(
        `integrations/soc/transactions/${selectedId}/timeline?limit=50`,
      );
    else if (next === "enrichment")
      data = await api(`integrations/soc/transactions/${selectedId}`);
    else if (next === "system") data = await api("integrations/health/details");
    else if (next === "contacts") data = await api("trusted-contacts");
    else if (next === "inbox") data = await gateway.request("/inbox");
    else if (next === "reportDetail") {
      [data,reportHistory,requests,callbackView]=await readReport(gateway,id);
    }
    else if (next === "reports")
      data = await api("integrations/guardian/reports");
    else if(product && next==="cases") {
      data=await gateway.request(caseListPath());
      queueSnapshot=await api("integrations/guardian/soc/cases/analytics");
    }
    else if (next === "cases")
      data = await api(
        `integrations/guardian/soc/cases?limit=20${casePageCursor ? `&cursor=${encodeURIComponent(casePageCursor)}` : ""}`,
      );
    else if (next === "case") {
      caseEvidence=null;caseEvents=[];caseTransaction=null;caseNetwork=null;selfReport=null;
      const g=gateway, rev=viewRevision;
      const current=()=>gateway===g && g.role==="admin" && viewRevision===rev && page==="case" && lastRead?.id===id;
      const record=await g.api(`integrations/guardian/soc/cases/${id}`);
      if(!current() || record.id!==id)return;
      data=record;
      render();
      const path="integrations/guardian/soc/cases/"+id;
      const [historyRows,evidence,callback,own]=await Promise.all([
        g.api(path+"/history"), product ? g.api(path+"/evidence") : null,
        product && ["owner_demo","guardian_timeout","guardian_signal","self_reported"].includes(record.source) ? readCallback(g,"/cases/"+id+"/callback") : null,
        record.source==="self_reported" ? g.request("/self-reports/"+id).catch(e=>{if(e.status===401)throw e;return null;}) : null
      ]);
      selfReport=own;
      if(!current() || (evidence?.case_id && evidence.case_id!==id))return;
      caseEvents=historyRows.items;
      if(product){
        caseEvidence=evidence;callbackView=callback;
        if(caseEvidence?.transaction_id){
          try{
            const tx=await g.api("transfers/"+evidence.transaction_id);
            if(!current() || tx.transaction_id!==evidence.transaction_id)return;
            caseTransaction=tx;
            const statements=await g.request("/wallet/participant-statements/"+tx.transaction_id).catch(e=>{if(e.status!==404)throw e;return null;});
            if(!current())return;
            participantView=statements;
            const graph=await g.api("soc/graph/"+tx.recipient.id+"?depth=1");
            if(current())caseNetwork=graph;
          }catch(e){if(e.status===401)throw e;}
        }
      }
    }
    else if (next === "notifications")
      data = await api(
        `trusted-contacts/transactions/${selectedId}/notifications`,
      );
  });
  window.scrollTo(0, 0);
  if (next==="home" && product && gateway?.role==="client") void refreshHomeInbox();
}
async function readCallback(session,path) {
  try {return await session.request(path);}
  catch(e) {if (e.status===404) return null; throw e;}
}
async function submitCallback(path, body) {
  const operation=JSON.stringify([path,body]);
  if (callbackAttempt?.operation!==operation) callbackAttempt={operation,key:newRequestId()};
  const result=await gateway.request(path,"POST",body,callbackAttempt.key);
  callbackAttempt=null;
  return result;
}
async function readReport(session,id) {
  const path="integrations/guardian/reports/"+id;
  const questions=product && session.role==="client"
    ? session.api(path+"/information-requests").catch(e=>{if(e.status!==404)throw e;return [];})
    : [];
  const callback=product && session.role==="client" ? readCallback(session,"/reports/"+id+"/callback") : null;
  return Promise.all([session.api(path),session.api(path+"/history"),questions,callback]);
}
function loginView() {
  if (product && webWallet) {
    const place = juryWallet ? T("Комната жюри", "Қазылар бөлмесі") : T("Кошелёк команды", "Команда әмияны");
    const otherEntrance = juryWallet
      ? '<a class="access-switch" href="/jury#accounts">'+T("Данные для входа","Кіру деректері")+' <span aria-hidden="true">↗</span></a>'
      : '<a class="access-switch" href="https://saq-bol-jury.up.railway.app/">'+T("Вход для жюри","Қазылар кабинеті")+' <span aria-hidden="true">↗</span></a>';
    return `<section class="wallet-access">
    <div class="access-art"><div class="access-card" aria-hidden="true"><img class="access-card-mark" src="mark.svg" alt=""><span class="access-card-chip"></span><span class="access-card-name">Saq Bol</span><span class="access-card-number">•••• 4821</span></div>
    <p class="access-caption">${juryWallet ? T("Комната жюри","Қазылар бөлмесі") : T("Защита переводов","Аударымдарды қорғау")}</p></div>
    <div class="access-panel"><header class="access-heading"><small>${place}</small><h1>${T("Вход в кабинет","Кабинетке кіру")}</h1></header>
    <p class="access-hint">${juryWallet ? T("Введите логин и пароль для комнаты жюри.", "Қазылар бөлмесіне арналған логин мен құпиясөзді енгізіңіз.") : T("Используйте логин и пароль, выданные команде.", "Командаға берілген логин мен құпиясөзді енгізіңіз.")}</p>
    ${otherEntrance}
    ${restoreFailed ? button("restore-access",T("Восстановить сессию","Сессияны қалпына келтіру"),"secondary") : ""}
    <form id="personal-login" class="form-stack">
    ${feedbackView()}
    ${input("login",T("Логин","Логин"),loginName, "text",'autocomplete="username" required maxlength="64" autocapitalize="none" spellcheck="false"')}
    <label>${T("Пароль","Құпиясөз")}<span class="password-field"><input type="password" name="password" required minlength="1" maxlength="128" autocomplete="current-password">
    <button type="button" data-action="show-password" aria-pressed="false">${T("Показать","Көрсету")}</button></span></label>
    <label class="remember-choice"><input type="checkbox" name="remember" ${rememberLogin?"checked":""}><span>${T("Запомнить меня","Мені есте сақтау")}</span></label>
    <button class="primary" type="submit" ${loading ? "disabled" : ""}>${T("Войти","Кіру")}</button></form>
    <div class="access-footer">${webWallet && document.documentElement.hasAttribute("data-install")?'<a href="install/">'+T("Установить на Android","Android жүйесіне орнату")+'</a>':""}${webWallet ? '<a href="https://saq-bol-bcc.zerdeliportald.workers.dev/">'+T("На главную Saq Bol","Saq Bol басты беті")+'</a>' : button("web-client",T("Веб-клиент","Веб-клиент"),"text-button")+button("offline",T("Офлайн-обзор","Офлайн шолу"),"text-button")}</div></div></section>`;
  }
  if (product) return `<section class="sign-hero"><p class="sign-brand"><img src="mark.svg" alt="">Saq Bol × BCC</p></section>
    <section class="entry sign-in"><div class="sign-heading"><div><h1>${T("Вход в Saq Bol","Saq Bol-ға кіру")}</h1><small>${T("Введите логин и пароль учебного аккаунта.","Оқу аккаунтының логині мен құпиясөзін енгізіңіз.")}</small></div></div>
    <div class="sign-points" aria-hidden="true"><img src="img3d/shield.webp" width="384" height="384" alt="" loading="lazy" decoding="async"><ul><li>${T("Пауза перед рискованным переводом","Тәуекелді аударым алдында үзіліс")}</li><li>${T("Возврат ошибочного перевода","Қате аударымды қайтару")}</li><li>${T("Проверка звонков и сообщений","Қоңырау мен хабарламаны тексеру")}</li></ul></div>
    ${restoreFailed ? button("restore-access",T("Восстановить сессию","Сессияны қалпына келтіру"),"secondary") : ""}
    <form id="personal-login" class="form-stack">
    ${feedbackView()}
    <label><span class="field-label">${T("Логин","Логин")}</span><input name="login" type="text" value="${E(loginName)}" autocomplete="username" required maxlength="64" autocapitalize="none" spellcheck="false"></label>
    <label><span class="field-label">${T("Пароль","Құпиясөз")}</span><span class="password-field"><input type="password" name="password" required minlength="1" maxlength="128" autocomplete="current-password">
    <button type="button" data-action="show-password" aria-pressed="false">${T("Показать","Көрсету")}</button></span></label>
    <label class="remember-choice"><input type="checkbox" name="remember" ${rememberLogin?"checked":""}><span>${T("Запомнить меня","Мені есте сақтау")}</span></label>
    <button class="primary" type="submit" ${loading ? "disabled" : ""}>${T("Войти","Кіру")}</button></form>
    ${webWallet && document.documentElement.hasAttribute("data-install")?'<a class="install-link" href="install/">'+T("Установить на Android","Android жүйесіне орнату")+'</a>':""}<div class="sign-footer"><p class="sign-or">${T("Другие способы","Басқа тәсілдер")}</p>${button("web-client",T("Веб-клиент","Веб-клиент"),"secondary")}${button("offline",T("Офлайн-обзор","Офлайн шолу"),"secondary")}<a class="access-switch secondary" href="https://saq-bol-jury.up.railway.app/">${T("Вход для жюри","Қазылар кабинеті")}</a></div></section>
    <p class="screen-foot">${T("Учебный прототип · Только синтетические данные","Оқу прототипі · Тек синтетикалық деректер")}</p>`;
  return `${title(T("Всё начинается с тебя", "Бәрі сенен басталады"), T("Выбери свою роль и войди на тестовый стенд.", "Рөліңді таңдап, тест стендіне кір."))}<div class="role-choice"><button data-role="client" aria-pressed="${chosenRole === "client"}">${T("Клиент", "Клиент")}<small>${T("Свои переводы и защита", "Өз аударымдарың мен қорғаныс")}</small></button><button data-role="admin" aria-pressed="${chosenRole === "admin"}">${T("Сотрудник SOC", "SOC қызметкері")}<small>${T("Мониторинг и расследования", "Мониторинг пен тексеру")}</small></button><button data-role="platform_admin" aria-pressed="${chosenRole === "platform_admin"}">${T("Администратор платформы","Платформа әкімшісі")}<small>${T("Доступ сотрудников и нагрузка","Қызметкерлер рұқсаты мен жүктеме")}</small></button></div><section class="paper login-card"><form id="login-form" class="form-stack" autocomplete="off">${input("origin", T("Адрес тестового сервера", "Тест серверінің мекенжайы"), loginOrigin, "text", 'required inputmode="url" placeholder="127.0.0.1:18001"')}${input("code", T("Код доступа твоей роли", "Өз рөліңнің кіру коды"), "", "password", 'required minlength="24" maxlength="128" autocomplete="off" spellcheck="false"')}<button class="primary" type="submit" ${loading ? "disabled" : ""}>${T("Войти", "Кіру")} →</button></form><p class="fine">${T("Код выдаёт владелец тестового стенда. Роль проверяет сервер. Это отдельный тестовый код, не пароль банка.", "Кодты тест стендінің иесі береді. Рөлді сервер тексереді. Бұл банк құпиясөзі емес, бөлек тест коды.")}</p></section>${button("offline", T("Попробовать без сервера", "Серверсіз байқап көру"), "secondary")}`;
}
function transactionRows(items, soc = false) {
  if (!items?.length)
    return `<div class="empty"><h3>${T("Пока нет операций", "Әзірге әрекеттер жоқ")}</h3><p>${T("Здесь появятся сохранённые сервером транзакции.", "Серверде сақталған транзакциялар осында көрінеді.")}</p></div>`;
  return items
    .map(
      (item) =>
        `<button class="live-row" data-detail="${E(item.transaction_id)}"><div><strong>${amount(item.amount)}</strong><span class="status-pill ${E(item.status)}">${E(status(item.status))}</span></div>${soc ? `<p>${E(item.sender?.full_name)} → ${E(item.recipient?.full_name)}</p>` : ""}<div><small>${when(item.created_at)}</small><span class="score">${T("Риск", "Тәуекел")} ${Number(item.risk_score)}/100</span></div></button>`,
    )
    .join("");
}
function feedParticipants(items) {
  const people = new Map();
  for (const row of items || []) {
    for (const party of [row.sender, row.recipient]) {
      if (party?.id) people.set(party.id, party.full_name);
    }
  }
  if (!people.size) return "";
  const links = [...people].map(([id, name]) =>
    '<button class="secondary" data-graph="'+E(id)+'">'+E(name)+'</button>').join("");
  return '<details class="paper"><summary>'+T("Клиенты в этой ленте", "Осы тізімдегі клиенттер")+
    ' · '+people.size+'</summary><div class="action-list">'+links+'</div></details>';
}
function balanceHidden() {
  return getLocal("qadam.mask."+ownerScope,"0")==="1";
}
function historyView() {
  if(product && gateway.role==="client")return page==="history"?wallet.history(data,ledgerFilter):wallet.home(account,data,summary,balanceHidden(),pending)+button("cash-open",T("Учебный банкомат","Оқу банкоматы"),"secondary");
  if(product && gateway.role==="admin")return wallet.soc(summary)+feedParticipants(data?.items)+title(T("Лента операций","Операциялар тізімі"))+
    '<div class="filter-row">'+["","approved","cooling_off","blocked","cancelled"].map(k=>'<button data-filter="'+k+'" aria-pressed="'+(k===filter)+'">'+(k?E(status(k)):T("Все","Барлығы"))+'</button>').join("")+'</div><form id="search-form"><input name="q" maxlength="128" value="'+E(query)+'" aria-label="'+T("Имя или ID","Аты немесе ID")+'" placeholder="'+T("Имя или ID","Аты немесе ID")+'"></form>'+transactionRows(data?.items,true)+(offset?button("prev",T("Назад","Артқа"),"secondary"):"")+(data?.pagination?.has_more?button("next",T("Ещё","Тағы"),"secondary"):"");
  const admin = gateway.role === "admin",
    stats = data?.stats;
  return `${title(admin ? T("Пульс безопасности", "Қауіпсіздік көрінісі") : page === "home" ? T("Твой следующий шаг", "Келесі қадамың") : T("Мои транзакции", "Менің транзакцияларым"), admin ? T("Общая лента из PostgreSQL. Обновление по запросу.", "PostgreSQL-дегі жалпы тізім. Сұрау бойынша жаңартылады.") : T("Только твои операции. Решения принимает существующий antifraud.", "Тек өз әрекеттерің. Шешімді қолданыстағы antifraud қабылдайды."))}${
    admin && stats
      ? `<div class="metrics">${[
          [stats.total, T("Все транзакции", "Барлық транзакция")],
          [stats.cooling_off, T("На паузе", "Үзілісте")],
          [stats.blocked, T("Отклонено", "Қабылданбады")],
          [stats.blocked_hubs, T("Сигналы сети", "Желі белгілері")],
        ]
          .map(
            ([v, k]) =>
              `<div class="metric"><b>${Number(v)}</b><small>${k}</small></div>`,
          )
          .join("")}</div>`
      : ""
  }${!admin ? `<section class="balance-card"><span class="small-label">SAQ BOL · ${T("Учебный счёт","Оқу шоты")}</span><h2>${T("Безопасный перевод начинается с проверки", "Қауіпсіз аударым тексеруден басталады")}</h2><p>${T("Синтетический стенд · реальные деньги не используются", "Жасанды деректер стенді · нақты ақша қолданылмайды")}</p></section><div class="inline-actions">${button("transfer", T("Новый перевод", "Жаңа аударым"), "secondary")}${button("safety", T("Моя защита", "Менің қорғанысым"), "secondary")}</div>${pending ? `<p class="error-banner">${T("Есть запрос с неизвестным результатом. Новая отправка отключена до проверки.", "Нәтижесі белгісіз сұрау бар. Тексерілгенше жаңа аударым өшірулі.")}</p>${button("recover", T("Проверить сохранённый запрос", "Сақталған сұрауды тексеру"), "secondary")}${button("abandon", T("Безопасно закрыть запрос", "Сұрауды қауіпсіз жабу"), "secondary")}` : ""}` : `<div class="filter-row">${["", "approved", "cooling_off", "blocked", "cancelled"].map((s) => `<button data-filter="${s}" aria-pressed="${filter === s}">${s ? E(status(s)) : T("Все", "Барлығы")}</button>`).join("")}</div><form id="search-form"><input class="filter-input" name="q" value="${E(query)}" maxlength="128" placeholder="${T("Имя или ID транзакции", "Аты немесе транзакция ID")}" aria-label="${T("Поиск транзакций", "Транзакция іздеу")}"></form>`}<div class="section-title"><h2>${T("Транзакции", "Транзакциялар")}</h2><button class="text-button" data-action="refresh">${T("Обновить", "Жаңарту")}</button></div>${transactionRows(data?.items, admin)}<div class="list-footer">${offset > 0 ? button("prev", T("Назад", "Артқа"), "secondary") : ""}${data?.has_more || data?.pagination?.has_more ? button("next", T("Ещё", "Тағы"), "secondary") : ""}</div>`;
}
const presetValues = {
  normal: {
    recipient_phone: "+77010000002",
    amount: "25000",
    context: {
      active_call: false,
      from_deposit: false,
      is_new_recipient: false,
    },
  },
  scam: {
    recipient_phone: "+77010000003",
    amount: "900000",
    context: { active_call: true, from_deposit: true, is_new_recipient: true },
  },
  hub: {
    recipient_phone: "+77010000004",
    amount: "250000",
    context: {
      active_call: false,
      from_deposit: false,
      is_new_recipient: true,
    },
  },
};
function transferSteps(review=false) {
  return `<ol class="transfer-steps"><li ${review ? 'class="done"' : 'aria-current="step"'}><b>01</b> ${T("Реквизиты", "Деректемелер")}</li><li ${review ? 'aria-current="step"' : ""}><b>02</b> ${T("Проверка", "Тексеру")}</li><li><b>03</b> ${T("Результат", "Нәтиже")}</li></ol>`;
}
function readTransferDraft(fields) {
  const manual = fields.get("recipient_phone") === "manual";
  const personal = product && !presetMode;
  return {
    recipient_phone: String(fields.get(manual ? "manual_phone" : "recipient_phone") || ""),
    amount: String(fields.get("amount") || ""),
    ...(personal ? {payee: {
      manual,
      bank: String(fields.get("payee_bank") || "bcc"),
      expectedName: String(fields.get("payee_name") || ""),
    }} : {}),
    context: {
      active_call: fields.has("active_call"),
      from_deposit: fields.has("from_deposit"),
      ...(personal ? {} : {is_new_recipient: fields.has("is_new_recipient")}),
    },
  };
}
// On-screen amount keypad. A trailing decimal point is kept aside because a number input drops it.
function pressAmountKey(key) {
  const field = key.form?.elements.namedItem("amount");
  if (!field) return;
  const typed = field.dataset.typed;
  let text = typed && typed.replace(/\.$/, "") === field.value ? typed : field.value;
  const k = key.dataset.key;
  if (k === "back") text = text.slice(0, -1);
  else if (k === ".") { if (!text.includes(".")) text = (text || "0") + "."; }
  else {
    const [whole, fraction] = text.split(".");
    if (fraction !== undefined ? fraction.length >= 2 : whole.length >= 9) return;
    text = text === "0" ? k : text + k;
  }
  field.dataset.typed = text;
  field.value = text.endsWith(".") ? text.slice(0, -1) : text;
  field.dispatchEvent(new Event("input", { bubbles: true }));
}
function transferView() {
  if (pending)
    return `${title(T("Сначала проверьте предыдущий запрос", "Алдымен алдыңғы сұрауды тексеріңіз"))}${button("recover", T("Проверить статус", "Күйін тексеру"))}${button("abandon", T("Безопасно закрыть запрос", "Сұрауды қауіпсіз жабу"), "secondary")}`;
  const hidden = balanceHidden();
  if (product && !presetMode) {
    const chosen = account?.recipients?.find(r => !draft?.payee?.manual && r.phone === draft?.recipient_phone);
    const letters = chosen ? String(chosen.name).trim().split(/\s+/).slice(0, 2).map(w => Array.from(w)[0] || "").join("").toUpperCase() : "";
    // Keys are input buttons so the form keeps a single submit button.
    const keys = ["1","2","3","4","5","6","7","8","9",",","0","⌫"].map(k => `<input type="button" data-key="${k === "," ? "." : k === "⌫" ? "back" : k}" value="${k}" aria-label="${k === "⌫" ? T("Стереть","Өшіру") : k === "," ? T("Запятая","Үтір") : k}">`).join("");
    return title(T("Новый перевод","Жаңа аударым")) + transferSteps() + `<form id="transfer-form" class="form-stack transfer-sheet">
    <div class="recipient-card"><i class="person" aria-hidden="true">${E(letters)}</i><label>${T("Получатель","Алушы")}<select required name="recipient_phone"><option value="">${T("Выберите получателя","Алушыны таңдаңыз")}</option>
    ${(account?.recipients ?? []).map(r => `<option value="${E(r.phone)}" ${!draft?.payee?.manual && draft?.recipient_phone === r.phone ? "selected" : ""}>${E(r.name)}</option>`).join("")}
    <option value="manual" ${draft?.payee?.manual ? "selected" : ""}>${T("Ввести номер телефона", "Телефон нөмірін енгізу")}</option></select></label></div>
    ${manualPhoneField(draft,T,E)}
    <label class="amount-field"><span>${T("Сумма","Сома")}</span><input name="amount" type="number" value="${E(draft?.amount ?? "")}" placeholder="0" required min="0.01" max="999999999" step="0.01" inputmode="decimal"></label>
    <div class="amount-choices" role="group" aria-label="${T("Выбрать сумму перевода", "Аударым сомасын таңдау")}">${[5000, 10000, 25000].map(value => `<input type="button" data-quick-amount="${value}" value="${amount(value)}">`).join("")}</div>
    <p class="field-caption">${T("Со счёта","Шоттан")}</p><div class="from-account">${cardThumbnail}<span><strong>${T("Карта Saq Bol","Saq Bol картасы")} · ${hidden ? "••••" : E(account?.card_last4 || "••••")}</strong><small>${hidden ? "•••••• ₸" : account ? amount(account.balance) : "—"}</small></span></div>
    ${payeeDetailFields(draft,T,E)}
    <label class="tick-field"><input type="checkbox" name="active_call" ${draft?.context?.active_call ? "checked" : ""}>${T("Мне сейчас по телефону говорят перевести деньги","Маған телефон арқылы ақша аударуды айтып жатыр")}</label>
    <p class="safe-hint"><i class="art art-lock" aria-hidden="true"></i>${T("Проверим перевод до отправки","Аударымды жібермес бұрын тексереміз")}</p>
    <div class="keypad" role="group" aria-label="${T("Ввод суммы","Соманы енгізу")}">${keys}</div>
    <button class="primary">${T("Проверить реквизиты","Деректемелерді тексеру")}</button></form>
    <p class="screen-foot">${T("Учебный перевод · Деньги не списываются","Оқу аударымы · Ақша шешілмейді")}</p>${button("presets",T("Демонстрационные сценарии","Демонстрациялық сценарийлер"),"secondary")}`;
  }
  const value = draft ?? presetValues.normal;
  return `${title(T("Новый тестовый перевод", "Жаңа тест аударымы"), T("Сумму и признаки анализирует сервер: ML, частота операций и связи получателя.", "Сома мен белгілерді сервер талдайды: ML, әрекет жиілігі және алушы байланыстары."))}<div class="filter-row">${Object.keys(
    presetValues,
  )
    .map(
      (p, i) =>
        `<button data-preset="${p}">${[T("Обычный", "Қалыпты"), T("Социнженерия", "Әлеуметтік инженерия"), T("Дроп-сеть", "Дроп-желі")][i]}</button>`,
    )
    .join(
      "",
    )}</div><section class="paper"><form id="transfer-form" class="form-stack"><label>${T("Тестовый получатель", "Тест алушысы")}<select name="recipient_phone">${Object.values(
    presetValues,
  )
    .map(
      (v, i) =>
        `<option value="${v.recipient_phone}" ${value.recipient_phone === v.recipient_phone ? "selected" : ""}>${["A. Demo", "B. Demo", "C. Demo"][i]} · ${v.recipient_phone}</option>`,
    )
    .join(
      "",
    )}</select></label>${input("amount", T("Сумма, ₸", "Сома, ₸"), value.amount, "number", 'min="0.01" max="1000000000" step="0.01" required inputmode="decimal"')}${[
    [
      "active_call",
      T("Идёт подозрительный звонок", "Күдікті қоңырау жүріп жатыр"),
    ],
    ["from_deposit", T("Деньги сняты с депозита", "Ақша депозиттен алынған")],
    ["is_new_recipient", T("Новый получатель", "Жаңа алушы")],
  ]
    .map(
      ([key, label]) =>
        `<label class="tick-field"><input type="checkbox" name="${key}" ${value.context[key] ? "checked" : ""}>${label}</label>`,
    )
    .join(
      "",
    )}<button type="submit" class="primary">${T("Проверить детали", "Мәліметті тексеру")} →</button></form></section>`;
}
async function back() {
  if(webWallet && history.state?.scope===ownerScope && history.state.depth>0){history.back();return;}
  const previous = backStack.pop();
  await open(previous?.page || "home", previous?.id, false);
}
const callAnswers = {
  on_call: ["Да, разговор ещё идёт", "Иә, әлі сөйлесіп жатырмын"],
  after_call: ["Да, звонок уже закончился", "Иә, қоңырау аяқталды"],
  no_request: ["Нет, меня не просили", "Жоқ, ешкім сұраған жоқ"],
};
function callQuestion() {
  return `<fieldset class="call-question choice-cards"><legend>${T("Вас по телефону попросили сделать именно этот перевод?", "Осы аударымды жасауды сізден телефон арқылы сұрады ма?")}</legend>
    ${Object.entries(callAnswers).map(([value, labels]) => `<label class="tick-field"><input type="radio" name="call_pressure_answer" value="${value}" ${draft.callAnswer === value ? "checked" : ""}>${T(...labels)}</label>`).join("")}</fieldset>`;
}
// What the client told us before sending. The server makes the actual decision after submission.
function preliminaryRisk() {
  const signals = [];
  if (draft.context.active_call || draft.context.payment_requested_after_call || ["on_call", "after_call"].includes(draft.callAnswer))
    signals.push(T("Вы сообщили о звонке", "Сіз қоңырау туралы хабарладыңыз"));
  if (draft.payee?.manual) signals.push(T("Номер введён вручную", "Нөмір қолмен енгізілді"));
  if (["close", "mismatch"].includes(data?.status)) signals.push(T("Имя совпало не полностью", "Аты толық сәйкес емес"));
  const level = Math.min(2, signals.length);
  const names = [T("Низкий", "Төмен"), T("Средний", "Орташа"), T("Высокий", "Жоғары")];
  return `<section class="risk-card level-${level}"><header><b>${T("Риск перевода", "Аударым тәуекелі")}</b><strong>${names[level]}</strong></header>
    <div class="risk-scale" aria-hidden="true"><i></i><i></i><i></i></div><div class="risk-labels" aria-hidden="true">${names.map(n => `<span>${n}</span>`).join("")}</div>
    ${signals.length ? `<ul class="risk-chips">${signals.map(x => `<li>${E(x)}</li>`).join("")}</ul>` : `<p>${T("Особых сигналов нет", "Ерекше белгілер жоқ")}</p>`}
    <small>${T("Предварительно. Итоговое решение примет сервер.", "Алдын ала. Түпкі шешімді сервер қабылдайды.")}</small><i class="art art-warning" aria-hidden="true"></i></section>`;
}
function reviewView() {
  const ask = needsCallAnswer(draft, data, account?.supports_call_question);
  const callRequest = ask ? callQuestion() : draft.context.active_call ? "" : `<label class="tick-field">${'<input type="checkbox" name="payment_requested_after_call" ' + (draft.context.payment_requested_after_call ? "checked" : "") + ">"}${T("В только что завершившемся звонке меня попросили сделать этот перевод","Жаңа ғана аяқталған қоңырауда менен осы аударымды жасауды сұрады")}</label>`;
  const checked = draft.payee ? payeeVerdict(data,draft.payee.bank,T,E) : "";
  const name = draft.payee ? data?.display_name : account?.recipients?.find(r => r.phone === draft.recipient_phone)?.name;
  const disabled = (draft.payee && !canConfirmPayee(data)) || (ask && !draft.callAnswer);
  const bank = draft.payee?.bank === "other" ? T("Другой банк", "Басқа банк") : "Bank CenterCredit";
  const last4 = balanceHidden() ? "••••" : E(account?.card_last4 || "••••");
  return `${title(T("Проверка перевода", "Аударымды тексеру"))}${transferSteps(true)}${product ? preliminaryRisk() : ""}<section class="paper transfer-review"><i class="art art-transfer" aria-hidden="true"></i><h2>${E(name || draft.recipient_phone)}</h2><small>${bank} · ${E(draft.recipient_phone)}</small><div class="amount">${amount(draft.amount)}</div><p>${T("Комиссия 0 ₸", "Комиссия 0 ₸")} · ${T("С карты", "Картадан")} •••• ${last4}</p></section>${callRequest}${checked}${draft.pinNeeded ? `<section class="paper form-stack">${pinInput("confirm-pin", T("PIN подтверждения", "Растау PIN-і"), E)}</section>` : ""}<p class="fine">${T("Ответ поможет защитить вас от мошенников.", "Жауабыңыз сізді алаяқтардан қорғауға көмектеседі.")}</p>${button("submit-transfer", T("Подтвердить перевод", "Аударымды растау"),"primary",disabled ? "disabled" : "")}${button("edit-transfer",T("Изменить данные","Деректерді өзгерту"),"text-button")}<p class="screen-foot">${T("Учебный сценарий · Деньги не списываются", "Оқу сценарийі · Ақша шешілмейді")}</p>`;
}
const questions = [
  [
    "caller_claims_bank_or_police",
    "Звонящий представился банком или полицией?",
    "Қоңырау шалушы өзін банк не полиция қызметкері деп таныстырды ма?",
  ],
  [
    "asked_to_move_to_safe_account",
    "Просят перевести на «безопасный счёт»?",
    "«Қауіпсіз шотқа» аударуды сұрай ма?",
  ],
  [
    "asked_to_keep_secret_or_install_app",
    "Просят хранить секрет или установить приложение?",
    "Құпия ұстауды не қолданба орнатуды сұрай ма?",
  ],
  [
    "initiated_by_customer",
    "Вы сами решили сделать этот перевод?",
    "Бұл аударымды өзіңіз жасауды шештіңіз бе?",
  ],
  [
    "knows_recipient_personally",
    "Вы лично знаете получателя?",
    "Алушыны жеке танисыз ба?",
  ],
];
function savedAnswers(tx) {
  const saved = tx?.verification_answers;
  return questions.every(([key]) => typeof saved?.[key] === "boolean") ? saved : null;
}
function validClock(tx) {
  return Number.isFinite(Date.parse(tx?.cooling_off_until)) && Number.isFinite(Date.parse(tx?.server_time));
}
function readyToConfirm(tx) {
  return tx?.status === "cooling_off" && validClock(tx) && remainingSeconds(tx, receivedAt) === 0;
}
function familyCheck(tx) {
  return product && data?.transaction_id === tx.transaction_id ? data.second_confirmation : null;
}
let editingQuestion = false;
function questionnaireView() {
  if (step === questions.length) {
    const tx = evaluation;
    const family = familyCheck(tx);
    const expired = readyToConfirm(tx);
    const ready = expired && (!family || family.state === "confirmed");
    const unchanged = questions.every(([key]) => tx.verification_answers?.[key] === answers[key]);
    return title(T("Проверьте ответы", "Жауаптарыңызды тексеріңіз")) +
      `<section class="paper receipt"><strong class="amount">${amount(tx.amount)}</strong><p>${E(tx.recipient.display_name)} · ${E(tx.recipient.iban_masked)}</p><div class="timer" role="timer" id="countdown" data-expired="${expired}">${timerText()}</div></section>` +
      (family ? secondConfirmationView(family,T,when) + (unchanged ? button("refresh-detail",T("Обновить статус проверки","Тексеру күйін жаңарту"),"secondary") : "") : "") +
      `<section class="paper">${questions.map(([key, ru, kk], index) => `<div class="reason"><h3>${T(ru, kk)}</h3><strong>${answers[key] ? T("Да", "Иә") : T("Нет", "Жоқ")}</strong> ${button("edit-answer", T("Изменить ответ", "Жауапты өзгерту"), "secondary", `data-index="${index}"`)}</div>`).join("")}</section>` +
      `<p class="callout">${ready ? T("Пауза завершена. После вашего подтверждения сервер ещё раз проверит перевод.", "Кідіріс аяқталды. Растағаннан кейін сервер аударымды қайта тексереді.") :
        unchanged && expired ? T("Ответы сохранены. Для подтверждения перевода требуется согласие доверенного контакта.", "Жауаптар сақталды. Аударымды растау үшін сенімді адамның келісімі қажет.") :
        unchanged ? T("Ответы сохранены. По окончании паузы вернитесь сюда для подтверждения.", "Жауаптар сақталды. Кідіріс аяқталған соң растау үшін осында оралыңыз.") :
        T("Сохраните ответы. Средства останутся на счёте до отдельного подтверждения перевода.", "Жауаптарды сақтаңыз. Аударымды бөлек растағанша ақша шотта қалады.")}</p>` +
      (ready ? button("release-transfer", T("Подтвердить перевод", "Аударымды растау")) : button("submit-answers", T("Сохранить ответы", "Жауаптарды сақтау"), "primary", unchanged ? "disabled" : "")) +
      button("cancel-confirm", T("Отменить перевод", "Аударымды тоқтату"), "secondary");
  }
  return `${title(T("Проверка во время паузы", "Үзіліс кезіндегі тексеру"))}<div class="progress">${questions.map((_, i) => `<span class="${i <= step ? "filled" : ""}"></span>`).join("")}</div><span class="eyebrow">${step + 1} / 5</span><div class="question-card"><h2>${T(questions[step][1], questions[step][2])}</h2></div><div class="answer-grid">${button("answer-yes", T("Да", "Иә"))}${button("answer-no", T("Нет", "Жоқ"), "secondary")}</div>`;
}
const postponed = tx => (tx.reasons ?? []).some(r => r?.code === "CUSTOMER_POSTPONED");
function coolingReceipt(tx, admin, explain = true) {
  const saved = savedAnswers(tx);
  const family = familyCheck(tx);
  const canConfirm = readyToConfirm(tx) && (!family || family.state === "confirmed");
  const reviewLabel = saved
    ? canConfirm ? T("Перейти к подтверждению", "Растауға өту") : T("Проверить и изменить ответы", "Жауаптарды тексеру және өзгерту")
    : T("Пройти опрос", "Сауалнамадан өту");
  const coSign = family && !admin ? secondConfirmationView(family, T, when) : "";
  return `<section class="paper hold-card"><div class="pause-clock"><span class="eyebrow">${T("Осталось до повторной проверки", "Қайта тексеруге дейін")}</span><h2 class="sr-only">${T("Защитная пауза", "Қорғаныс кідірісі")}</h2>
    <div class="pause-ring"><div class="timer" id="countdown" role="timer">${timerText()}</div><small>${T("минут до проверки", "минут қалды")}</small><i class="art art-clock" aria-hidden="true"></i></div></div>
    ${product && !admin && data?.transaction_id===tx.transaction_id && data?.review_report_id ? `<button class="secondary" data-object="report" data-object-id="${E(data.review_report_id)}">${T("Открыть дело и переписку","Іс пен хат алмасуды ашу")}</button>` : product && !admin ? button("request-review",T("Это мой перевод · запросить проверку","Бұл менің аударымым · тексеруді сұрау"),"secondary") : ""}
    ${family?.state==="expired" ? "<p>"+T("Контакт не ответил вовремя. Деньги на счёте. Откройте обращение, чтобы увидеть ответ сотрудника.", "Сенімді адам уақытында жауап бермеді. Ақша шотта. Қызметкердің жауабын көру үшін өтінішті ашыңыз.")+"</p>" : ""}
    <div class="pause-next"><p class="pause-calm">${T("Не спешите. Мошенники всегда торопят", "Асықпаңыз. Алаяқтар әрқашан асықтырады")}</p><p>${T("По истечении таймера деньги останутся на счёте. Для перевода потребуется ваше подтверждение.", "Таймер аяқталғанда ақша шотта қалады. Аудару үшін сіздің растауыңыз қажет.")}</p>
    ${admin || !explain ? "" : pauseWhy(tx, T, E, lang)}
    ${saved && !admin ? `<details><summary>${T("Сохранённые ответы", "Сақталған жауаптар")}</summary>${questions.map(([key, ru, kk]) => `<p>${T(ru,kk)} <strong>${saved[key] ? T("Да","Иә") : T("Нет","Жоқ")}</strong></p>`).join("")}</details>` : ""}
    ${coSign}${admin ? "" : postponed(tx) ? `<p class="fine" role="status">${T("Перевод отложен на час. Сам он не отправится.", "Аударым бір сағатқа кейінге қалдырылды. Өзі жіберілмейді.")}</p>` : button("postpone-transfer",T("Отложить на час","Бір сағатқа кейінге қалдыру"),"text-button")}${admin ? "" : `<div class="inline-actions">${button("questionnaire",reviewLabel)}${button("cancel-confirm",T("Отменить перевод","Аударымды тоқтату"),"secondary")}</div>`}</div></section>`;
}
function moneyOutcome(state) {
  const wording={
    approved:["В учебном кошельке сумма списана у отправителя и зачислена получателю.","Оқу әмиянында сома жіберушіден алынып, алушыға түсті."],
    cooling_off:["Деньги остаются на счёте. Получателю ещё ничего не зачислено.","Ақша шотта. Алушыға әлі түскен жоқ."],
    cancelled:["Перевод отменён. Списания со счёта нет.","Аударым тоқтатылды. Шоттан ақша алынған жоқ."],
    blocked:["Перевод остановлен. Деньги остались на счёте.","Аударым тоқтатылды. Ақша шотта қалды."]
  };
  return wording[state]?T(...wording[state]):"";
}
function officerCallEvidence(tx) {
  const answer = tx.context?.call_pressure_answer;
  const statement = hasOwn(callAnswers, answer) ? T(...callAnswers[answer]) + " · " + when(tx.created_at)
    : T("Ответ на вопрос не зарегистрирован", "Сұраққа жауап тіркелмеген");
  const log = tx.bank_call_evidence;
  return `<section class="paper"><h2>${T("Ответ клиента об этом переводе","Аударым туралы клиенттің жауабы")}</h2>
    <p>${E(statement)}</p>${log ? `<p>${T("Журнал исходящих звонков банка","Банктің шығыс қоңыраулар журналы")} ·
      ${log.outbound_call_listed ? T("Запись найдена","Жазба бар") : T("Запись не найдена","Жазба жоқ")} · ${when(log.checked_at)}</p>` : ""}</section>`;
}
// 3D marker for a decision reason, chosen from its machine code.
function reasonArt(reason) {
  const code = String(reason?.code || "") + " " + String(reason?.layer || "");
  if (/call|phone|voice/i.test(code)) return "phone";
  if (/recipient|payee|new|first|graph|mule|hub/i.test(code)) return "search";
  if (/amount|avg|average|deviation|velocity|balance|deposit/i.test(code)) return "coins";
  if (/ml|model/i.test(code)) return "chart";
  if (/device|session|login|remote/i.test(code)) return "lock";
  return "warning";
}
// Remaining share of the protective pause, drawn by the CSS ring.
function paintPauseRing() {
  const ring = document.querySelector(".pause-ring");
  if (!ring || !validClock(evaluation)) return;
  const start = Date.parse(evaluation.created_at);
  const total = Math.max(60, Number.isFinite(start) ? (Date.parse(evaluation.cooling_off_until) - start) / 1000 : 900);
  ring.style.setProperty("--left", String(Math.max(0, Math.min(1, remainingSeconds(evaluation, receivedAt) / total))));
}
function detailView() {
  if (!evaluation) return "";
  const tx = evaluation,
    admin = gateway.role === "admin";
  const reasons = admin ? tx.reasons ?? [] : pauseReasons(tx),
    contributors = tx.ml_contributors ?? [];
  if(product && !admin) {
    const held=tx.status==="cooling_off";
    const hold=held?coolingReceipt(tx, admin, false):"";
    const contact=held?'<section class="paper"><h2>'+T("Доверенный контакт в Telegram","Telegram-дағы сенімді адам")+'</h2><p>'+(!data||data.transaction_id!==tx.transaction_id?T("Обновите статус для проверки доставки.","Жеткізу күйін жаңартыңыз."):data.contact_state?E(label(data.contact_state)):T("Уведомление для этой операции пока не зарегистрировано.","Бұл операцияның хабарламасы әлі тіркелмеген."))+'</p>'+button("notifications",T("История уведомлений","Хабарлама тарихы"),"secondary")+'</section>':"";
    const serviceState = receiptPacket?.unavailable ? T("Не удалось загрузить сведения об обращении.","Өтініш дерегін жүктеу мүмкін болмады.")
      : !receiptPacket ? T("Запрашиваем сведения об обращении…","Өтініш дерегі жүктелуде…")
      : !Array.isArray(receiptPacket.reports) ? T("Статус пока не получен. Обновите позже.","Күйі әлі алынған жоқ. Кейінірек жаңартыңыз.")
      : receiptPacket.reports.length ? receiptPacket.reports.map(r=>label(r.state)+" · №"+String(r.id).slice(0,8).toUpperCase()).join(", ")
      : T("Обращений по этому переводу нет.","Бұл аударым бойынша өтініш жоқ.");
    const service = '<section class="paper"><h2>'+T("Проверка в банке","Банктегі тексеру")+'</h2><p>'+E(serviceState)+'</p></section>';
    return '<section class="detail-hero">'+title(status(tx.status),tx[lang==="ru"?"headline_ru":"headline_kk"])+
      `<section class="paper receipt"><div class="receipt-status">${wallet.badge(tx.status)}</div><div class="amount">${amount(tx.amount)}</div><p class="receipt-to">${E(tx.recipient?.display_name)}</p><dl class="receipt-party"><dt>${T("Создан","Жасалған уақыты")}</dt><dd>${E(when(tx.created_at))}</dd><dt>${T("Получатель", "Алушы")}</dt><dd><strong>${E(tx.recipient?.display_name)}</strong><span>${E(tx.recipient?.iban_masked)}</span></dd></dl><p class="funds-outcome"><strong>${T("Состояние денег","Қаражат күйі")}</strong><br>${E(moneyOutcome(tx.status))}</p></section></section>`+
      (held?'<section class="paper why-list why-paused"><h2>'+T("Почему пауза?","Неге кідіріс?")+'</h2>'+
         '<p class="why-lead">'+T("Мы остановили перевод, чтобы вы спокойно всё проверили. Деньги на вашем счёте.","Бәрін асықпай тексеруіңіз үшін аударымды тоқтаттық. Ақша шотыңызда.")+'</p>'+
         reasons.map(r=>'<div class="why"><i class="art art-'+reasonArt(r)+'" aria-hidden="true"></i><span>'+E(r[lang==="ru"?"reason_ru":"reason_kk"])+'</span><b class="tick" aria-hidden="true"></b></div>').join("")+
         pauseWhy(tx,T,E,lang,false,T("Оценка и сравнение","Баға және салыстыру"))+
         '<p class="why-tip">'+T("Банк никогда не просит переводить деньги на «безопасный счёт» и не спрашивает коды.","Банк ешқашан ақшаны «қауіпсіз шотқа» аударуды сұрамайды және кодтарды сұрамайды.")+'</p></section>'
       :reasons.length?(["cancelled","blocked"].includes(tx.status)?pauseWhy(tx,T,E,lang,true):'<section class="paper why-list"><h2>'+T("Что учла проверка","Тексеруде ескерілген белгілер")+'</h2>'+reasons.map(r=>'<div class="why"><i class="art art-'+reasonArt(r)+'" aria-hidden="true"></i><span>'+E(r[lang==="ru"?"reason_ru":"reason_kk"])+'</span><b class="tick" aria-hidden="true"></b></div>').join("")+'</section>'):"")+hold+
      contact+service+
      '<p class="op-number"><span>'+T("Номер операции","Операция нөмірі")+'</span><span class="break-id">'+E(tx.transaction_id)+'</span></p>'+
      (hasReceipt(tx)?button("receipt",T("Квитанция","Түбіртек"),"secondary"):"")+button("refresh-detail",T("Обновить статус","Күйін жаңарту"),"secondary")+
      (held?'<p class="screen-foot">'+T("Деньги ещё не отправлены · Учебный режим","Ақша әлі жіберілген жоқ · Оқу режимі")+'</p>':"");
  }
  return `${title(status(tx.status), tx[lang === "ru" ? "headline_ru" : "headline_kk"])}<section class="paper"><div class="amount">${amount(tx.amount)}</div><p>${E(tx.recipient?.display_name)} · ${E(tx.recipient?.iban_masked)}</p><div class="risk-meter"><progress max="100" value="${Number(tx.risk_score)}" aria-label="${T("Оценка риска", "Тәуекел бағасы")}"></progress></div><div class="analysis-grid"><dl><dt>${T("Риск", "Тәуекел")}</dt><dd>${Number(tx.risk_score)} / 100</dd></dl><dl><dt>ML</dt><dd>${tx.ml_score == null ? "—" : Number(tx.ml_score).toFixed(1)} / 100</dd></dl></div><p class="fine">${T("Это оценки модели, не вероятность доказанного мошенничества.", "Бұл модель бағасы, дәлелденген алаяқтық ықтималдығы емес.")}</p></section>${tx.status === "cooling_off" ? coolingReceipt(tx, admin) : ""}<section class="paper"><h2>${T("Почему такое решение", "Шешім себептері")}</h2>${reasons.length ? reasons.map((r) => `<div class="reason"><h3>${E(r[lang === "ru" ? "reason_ru" : "reason_kk"])}</h3><p>${E(r.layer)} · ${E(r.code)} · ${Number(r.score_delta) >= 0 ? "+" : ""}${Number(r.score_delta)}</p></div>`).join("") : `<p>${T("Дополнительные правила не сработали.", "Қосымша ережелер іске қосылған жоқ.")}</p>`}</section><section class="paper"><h2>${T("Как объясняет модель", "Модель түсіндірмесі")}</h2><p class="fine">${E(tx.ml_model_version)} · ${E(tx.ml_explanation_method)}</p>${contributors
    .slice(0, 8)
    .map(
      (c) =>
        `<div class="reason"><h3>${E(c[lang === "ru" ? "label_ru" : "label_kk"])}</h3><p>${T("Значение", "Мәні")}: ${Number(c.value).toFixed(2)} · ${T("Вклад", "Үлес")}: ${Number(c.contribution).toFixed(2)}</p></div>`,
    )
    .join(
      "",
    )}</section>${admin ? `<div class="action-list"><button data-graph="${E(tx.recipient.id)}">${T("Связи получателя и дроп-сеть", "Алушының байланыстары және дроп-желі")}</button><button data-action="timeline">${T("Хронология операции","Операция хронологиясы")}</button><button data-action="enrichment">${T("Проверки и уведомления", "Тексерулер мен хабарламалар")}</button></div>` : button("notifications", T("Уведомления контакту", "Сенімді адамға хабарламалар"), "secondary")}<p class="break-id">${E(tx.transaction_id)}</p>${button("refresh-detail", T("Обновить статус", "Күйін жаңарту"), "secondary")}`;
}
function timerText() {
  if (!validClock(evaluation)) return "—";
  const s = remainingSeconds(evaluation, receivedAt);
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}
function safetyView() {
  const cards = [
    ...(product ? [["callbacks", T("Связь с сотрудником","Қызметкермен байланыс"), T("Приглашения по вашим делам","Істеріңіз бойынша шақырулар")]] : []),
    [
      "scan",
      T("Проверить сообщение", "Хабарламаны тексеру"),
      T(
        "Узнать признаки обмана в тексте или на скриншоте",
        "Мәтін мен скриншоттағы алаяқтық белгілері",
      ),
    ],
    [
      "call",
      T("Банк мне звонит?", "Банк маған қоңырау шалып жатыр ма?"),
      T(
        "Проверить журнал тестовых звонков",
        "Тест қоңыраулары журналын тексеру",
      ),
    ],
    [
      "contacts",
      T("Круг доверия", "Сенім шеңбері"),
      T("Согласие, статусы и отзыв", "Келісім, күйлер және қайтарып алу"),
    ],
    [
      "report",
      T("Сообщить о подозрении", "Күдік туралы хабарлау"),
      T(
        "Передать ситуацию сотруднику безопасности",
        "Жағдайды қауіпсіздік қызметіне хабарлау",
      ),
    ],
    [
      "reports",
      T("Мои обращения", "Менің өтініштерім"),
      T("История и отметка оператора", "Тарих пен оператор белгісі"),
    ],
    [
      "gateway",
      T("Проверить получателя", "Алушыны тексеру"),
      T(
        "Только синтетические идентификаторы; не НБК",
        "Тек жасанды идентификаторлар; ҰБ емес",
      ),
    ],
  ];
  if(product){
    const p = wallet.protection(summary, account);
    const verified = (circle?.contacts || []).filter(c => c.state === "CONTACT_VERIFIED").length;
    const live = account?.active_pause
      ? `<button class="live-banner" data-detail="${E(account.active_pause)}"><i class="pulse" aria-hidden="true"></i><b>${T("Перевод на паузе — не спешите","Аударым кідіртілді — асықпаңыз")}</b><small>${T("Не сообщайте коды и пароли","Кодтар мен құпиясөздерді айтпаңыз")}</small></button>`
      : account?.pending_call
      ? `<button class="live-banner" data-call-id="${E(account.pending_call)}"><i class="pulse" aria-hidden="true"></i><b>${T("Был звонок — проверьте перевод","Қоңырау болды — аударымды тексеріңіз")}</b><small>${T("Не сообщайте коды и пароли","Кодтар мен құпиясөздерді айтпаңыз")}</small></button>`
      : "";
    const tools = [
      ["call", "phone", T("Звонок","Қоңырау"), T("Банк мне звонит? Журнал звонков","Банк қоңырау шалды ма? Журнал")],
      ["scan", "chat", T("Сообщение","Хабарлама"), T("Ссылка, текст или скриншот","Сілтеме, мәтін не скриншот")],
      ["gateway", "search", T("Получатель","Алушы"), T("Проверьте до отправки денег","Ақша жібермес бұрын тексеріңіз")],
      ["family", "family", T("Семейный щит","Отбасы қорғанысы"), T("Поддержка близких в один шаг","Жақындардың қолдауы бір қадамда")],
      ["contacts", "plane", "Telegram", T("Круг доверия","Сенім шеңбері") + (circle ? " · " + verified + " / " + (account?.contact_limit ?? "—") : "")],
      ["report", "warning", T("Сообщить об обмане","Алаяқтықты хабарлау"), T("Расскажите, что произошло","Не болғанын айтыңыз")],
      ["mule", "coins", T("Просят принять деньги?","Ақша қабылдауды сұрай ма?"), T("Заморозить и сообщить","Тоқтатып, хабарлау")],
    ];
    const service = [
      ["pin", "shield", T("PIN и тревожный PIN","PIN және дабыл PIN-і"), T("Тихий сигнал, если заставляют перевести","Мәжбүрлесе, үнсіз дабыл")],
      ["rules", "shield", T("Мои правила","Менің ережелерім"), T("Лимит, ночные переводы, запрет кредитов","Лимит, түнгі аударым, кредитке тыйым")],
      ["callbacks", "phone", T("Связь с сотрудником","Қызметкермен байланыс"), T("Приглашения по вашим делам","Істеріңіз бойынша шақырулар")],
      ["reports", "clock", T("Мои обращения","Менің өтініштерім"), T("История и отметка оператора","Тарих пен оператор белгісі")],
      ["call-transfer", "transfer", T("Перевод во время звонка","Қоңырау кезіндегі аударым"), T("Перевод с отметкой о звонке","Қоңырау белгісі бар аударым")],
    ];
    const keyCard = !account?.supports_transfer_key ? "" :
      '<section class="paper"><h2>' + T("Ключ устройства", "Құрылғы кілті") + '</h2><p>' +
      (account.transfer_key_enrolled
        ? T("Подключён. Каждый перевод в этой комнате требует подтверждения суммы и получателя ключом.", "Қосылды. Осы бөлмедегі әр аударымның сомасы мен алушысын кілтпен растау қажет.")
        : T("Подключите ключ для своей учебной комнаты. Перед отправкой перевода браузер запросит PIN или биометрию устройства.", "Оқу бөлмеңізге кілтті қосыңыз. Аударымды жіберерде браузер құрылғының PIN кодын немесе биометриясын сұрайды.")) + '</p>' +
      (account.transfer_key_enrolled ? "" : canUseTransferKey()
        ? button("enroll-transfer-key", T("Подключить ключ", "Кілтті қосу"), "secondary")
        : '<small>' + T("Откройте комнату в браузере с поддержкой ключей доступа.", "Бөлмені кіру кілттерін қолдайтын браузерде ашыңыз.") + '</small>') + '</section>';
    return `<section class="safety-hero"><h1 tabindex="-1">${T("Защита","Қорғаныс")}</h1><p>${T("Спокойствие — под контролем","Тыныштық — бақылауда")}</p>` +
      `<strong>${E(p.title)}</strong>${p.checks ? `<span>${E(p.checks)}</span>` : ""}<i class="art art-shield" aria-hidden="true"></i></section>` +
      live + keyCard + `<h2 class="section-title">${T("Инструменты защиты","Қорғаныс құралдары")}</h2><div class="tool-grid">` +
      tools.map(([act, art, name, sub], i) => `<button class="tool t${i}" data-action="${act}"><i class="art art-${art}" aria-hidden="true"></i><b>${name}</b><small>${E(sub)}</small></button>`).join("") +
      `</div><section class="safety-list"><h2>${T("Связь с отделом безопасности","Қауіпсіздік бөлімімен байланыс")}</h2>` +
      service.map(([act, art, name, sub]) => `<button data-action="${act}"><i class="art art-${art}" aria-hidden="true"></i><span><strong>${name}</strong><small>${sub}</small></span>${icon("arrow")}</button>`).join("") +
      `</section><p class="screen-foot">${T("Учебные проверки · Без реальных данных","Оқу тексерулері · Нақты деректерсіз")}</p>`;
  }
  return `${title(T("Защита", "Қорғаныс"))}<div class="action-list">${cards.map(([key, label, sub]) => `<button data-action="${key}">${label}<small>${sub}</small></button>`).join("")}</div>`;
}
function scanView() {
  const review = scanResult?.alternate?.language === lang ? scanResult.alternate : scanResult;
  const verdict = scanResult?.status==="signals_detected" ? ["danger",T("Похоже на мошенничество","Алаяқтыққа ұқсайды")]
    : scanResult?.status==="no_known_signals" ? ["ok",T("Явных признаков обмана нет","Алаяқтықтың анық белгісі жоқ")]
    : scanResult?.status==="insufficient_context" ? ["",T("Мало текста для вывода","Қорытынды үшін мәтін аз")] : null;
  const marked = sharedScan && privateMatches?.length && sharedScan.text===scanText
    ? '<p class="marked-text" aria-label="'+T("Текст с отмеченными фразами","Белгіленген сөздері бар мәтін")+'">'+markPhrases(scanText,privateMatches.map(m=>m.phrase)).map(p=>p.marked?"<mark>"+E(p.text)+"</mark>":E(p.text)).join("")+"</p>" : "";
  const note = sharedScan ? '<p class="shared-note" role="status" id="share-status">'+E(sharedScan.status||T("Сообщение получено через «Поделиться». Проверяем…","Хабарлама «Бөлісу» арқылы алынды. Тексерілуде…"))+'</p>' : "";
  return `${title(T("Проверка сообщения","Хабарламаны тексеру"), T("Вставьте сообщение или выберите скриншот. Можно поделиться им из WhatsApp или Telegram.", "Хабарламаны енгізіңіз не скриншотты таңдаңыз. Оны WhatsApp не Telegram-нан бөлісуге болады."))}${note}${review||marked ? `<section class="paper scan-verdict ${verdict?.[0]||""}">${verdict?'<h3 class="verdict-title">'+E(verdict[1])+'</h3>':""}${marked}</section>`:""}<section class="paper"><form id="scan-form" class="form-stack"><label>${T("Текст сообщения", "Хабарлама мәтіні")}<textarea name="text" minlength="1" maxlength="2000" required autocomplete="off">${E(scanText)}</textarea></label><button class="primary" type="submit">${T("Проверить", "Тексеру")} →</button></form></section>${button("clear-scan",T("Очистить текст","Мәтінді тазарту"),"text-button")}${review ? `<section class="paper"><h2>${T("Результат", "Нәтиже")}</h2><p>${E(review.guidance)}</p>${(review.signals ?? []).map((s) => `<div class="reason"><p>${E(s.explanation)}</p></div>`).join("")}<p class="fine">${E(review.limitation)}</p></section>` : ""}`;
}
function privateFragments() {
  if (privateMatches === null) return "";
  if (!privateMatches.length) return "<p>"+T("Знакомые признаки не найдены.","Белгілі белгілер табылмады.")+"</p>";
  return "<ul>"+privateMatches.map(({code,phrase})=>"<li><mark>"+E(phrase)+"</mark><br>"+E(T(...signalText[code]))+"</li>").join("")+"</ul>";
}
function reportSignalView(id) {
  if (attachedTo===id) return "<p role='status'>"+T("Категория добавлена в это обращение.","Санат осы өтінішке қосылды.")+"</p>";
  return '<section class="paper"><h2>'+T("Признак подозрительного сообщения","Күдікті хабарламаның белгісі")+'</h2>'+
    '<form id="private-scan" class="form-stack"><label>'+T("Проверить текст на этом устройстве","Мәтінді осы құрылғыда тексеру")+
    '<textarea name="text" required maxlength="2000" autocomplete="off"></textarea></label><button>'+T("Найти подозрительные фразы","Күдікті сөздерді табу")+
    '</button></form>'+privateFragments()+(signalChoices.length?'<form id="attach-message-signal" class="form-stack"><label>'+T("Категория для сотрудника","Қызметкерге жіберілетін санат")+
    '<select name="category">'+signalChoices.map(c=>'<option value="'+c+'">'+E(T(...signalText[c]))+'</option>').join("")+
    '</select></label><label><input type="checkbox" name="consent" required>'+T("Согласен передать в это обращение только категорию. Текст останется на устройстве.","Осы өтінішке тек санатты жіберуге келісемін. Мәтін құрылғыда қалады.")+
    '</label><button>'+T("Добавить в обращение","Өтінішке қосу")+'</button></form>':"")+'</section>';
}
function reportView() {
  if (reportChoice) return title(T("Выберите черновик","Нобайды таңдаңыз")) +
    '<section class="paper"><p>'+reportContext(drafts.byOperation[drafts.last]?.transaction_id)+'</p>'+
    button("report-previous",T("Продолжить прежний черновик","Алдыңғы нобайды жалғастыру"),"secondary")+
    '<p>'+reportContext(reportTx)+'</p>'+button("report-current",T("Открыть форму для этой операции","Осы операцияның нысанын ашу"))+'</section>';
  return `${title(T("Сообщить о подозрении", "Күдік туралы хабарлау"))}<section class="paper"><p class="report-context">${reportContext(reportTx)}</p><form id="report-form" class="form-stack"><label>${T("Категория", "Санат")}<select name="category"><option value="impersonation">${T("Представился банком", "Банк атынан танысты")}</option><option value="safe_account">${T("«Безопасный счёт»", "«Қауіпсіз шот»")}</option><option value="remote_access">${T("Удалённый доступ", "Қашықтан кіру")}</option><option value="other">${T("Другое", "Басқа")}</option></select></label><label>${T("Что произошло", "Не болды")}<textarea name="description" minlength="10" maxlength="500" required autocomplete="off"></textarea></label><label class="tick-field"><input type="checkbox" name="consent" required>${T("Подтверждаю отправку в демо-SOC. В тексте нет настоящих личных данных.", "Демо-SOC-қа жіберуді растаймын. Мәтінде нақты жеке деректер жоқ.")}</label><button class="primary" type="submit">${T("Отправить в демо-SOC", "Демо-SOC-қа жіберу")} →</button></form></section>`;
}
function reportsView() {
  return `${title(T("Обращения", "Өтініштер"))}${!data?.length ? `<p class="empty">${T("Обращений нет", "Өтініштер жоқ")}</p>` : data.map((r) => `<section class="paper"><span class="status-pill">${E(label(r.state))}</span><p>${E(r.description)}</p><p class="fine">${E(label(r.category))} · ${when(r.created_at)}</p><small>${E(r.id)}</small><button class="text-button" data-object="report" data-object-id="${E(r.id)}">${T("Открыть квитанцию","Түбіртекті ашу")}</button>${gateway.role === "admin" ? `<div class="inline-actions"><button data-ack="${E(r.id)}">${T("Отметить", "Белгілеу")}</button><button data-open-case="${E(r.id)}">${T("Открыть дело", "Іс ашу")}</button></div>` : ""}</section>`).join("")}${button("reports", T("Обновить", "Жаңарту"), "secondary")}`;
}
const labels = {
  MESSAGE_SIGNAL_BANK_CLAIM: signalText.bankClaim,
  MESSAGE_SIGNAL_SAFE_ACCOUNT: signalText.safeAccount,
  MESSAGE_SIGNAL_SECRECY: signalText.secrecy,
  MESSAGE_SIGNAL_CODE_REQUEST: signalText.codeRequest,
  CASE_INFORMATION_REQUIRED:["Сотрудник запросил сведения по обращению","Қызметкер өтініш бойынша қосымша мәлімет сұрады"],
  CASE_REVIEW_CLOSED:["Рассмотрение обращения завершено","Өтінішті қарау аяқталды"],
  CASE_REVIEW_REOPENED:["Рассмотрение обращения возобновлено","Өтініш қайта қаралуда"],
  FAMILY_APPROVAL_RECORDED:["Доверенный человек подтвердил сумму и получателя","Сенімді адам сома мен алушыны растады"],
  database:["База данных","Дерекқор"], redis:["Redis","Redis"], worker:["Обработчик уведомлений","Хабарламаларды өңдеу қызметі"],
  telegram:["Telegram","Telegram"], gateway:["Учебный реестр","Оқу тізілімі"],
  core:["Платёжное ядро","Төлем жүйесі"], contact:["Доверенный контакт","Сенімді адам"], orchestration:["Обработка запроса","Сұрауды өңдеу"],
  ok:["Доступно","Қолжетімді"], unavailable:["Недоступно","Қолжетімсіз"], unknown:["Нет данных","Дерек жоқ"],
  not_seen:["Сигнал ещё не получен","Әзірге белгі түспеді"], disabled:["Выключено","Өшірулі"],
  fake_enabled:["Учебная доставка","Оқу жеткізілімі"], test_enabled:["Доставка участникам теста","Сынақ қатысушыларына жеткізу"],
  mock_ready:["Реестр готов","Тізілім дайын"], CLEAR:["Без сигналов","Белгі жоқ"], INDICATORS:["Есть сигналы риска","Қауіп белгілері бар"],
  UNKNOWN:["Сведения не найдены","Мәлімет табылмады"], UNAVAILABLE:["Проверка недоступна","Тексеру қолжетімсіз"],
  mule:["Дроп-счёт","Дроп-шот"], hub:["Узел сети дропов","Дроптар желісінің түйіні"], victim:["Возможная жертва","Ықтимал жәбірленуші"],
  device:["Устройство","Құрылғы"], shared_device:["Общее устройство","Ортақ құрылғы"], account:["Счёт","Шот"], normal:["Обычный счёт","Қалыпты шот"],
  GUARDIAN_REPORT_SUBMITTED:["Обращение принято","Өтініш қабылданды"],GUARDIAN_REPORT_DEMO_ACKNOWLEDGED:["Оператор отметил обращение","Оператор өтінішті белгіледі"],
  CONTACT_VERIFIED:["Согласие получено","Келісім берілді"],CONTACT_PENDING_CONSENT:["Ожидаем согласия","Келісім күтілуде"],
  CONTACT_REVOKED:["Согласие отозвано","Келісім қайтарылды"],NOTIFICATION_QUEUED:["В очереди","Кезекте"],
  NOTIFICATION_SENT:["Принято адаптером","Адаптер қабылдады"],CONTACT_ACKNOWLEDGED:["Контакт подтвердил получение","Сенімді адам қабылдағанын растады"],
  SUSPICION_REPORTED:["Сообщено о подозрении","Күдік туралы хабарланды"],DELIVERY_FAILED:["Ошибка доставки","Жеткізу қатесі"],
  NOTIFICATION_EXPIRED:["Срок истёк","Мерзімі өтті"],SUBMITTED:["Передано на рассмотрение","Қарауға берілді"],
  DEMO_ACKNOWLEDGED:["Отмечено оператором","Оператор белгіледі"],impersonation:["Выдача себя за другого","Басқа адам болып танысу"],
  safe_account:["Безопасный счёт","Қауіпсіз шот"],remote_access:["Удалённый доступ","Қашықтан кіру"],money_mule:["Просили принять или переслать деньги","Ақша қабылдауды не аударуды сұрады"],duress:["Перевод под давлением (тревожный PIN)","Қысыммен аударым (дабыл PIN)"],self_reported:["Клиент сообщил сам","Клиент өзі хабарлады"],other:["Другое","Басқа"]
};
const label = key => labels[key] ? T(...labels[key]) : T("Статус уточняется","Күйі нақтылануда");
const inboxActions = {
  CASE_INFORMATION_REQUIRED: ["report", "Ответить на вопрос", "Сұраққа жауап беру"],
  CASE_REVIEW_CLOSED: ["report", "Посмотреть заключение", "Қорытындыны көру"],
  CASE_REVIEW_REOPENED: ["report", "Открыть обращение", "Өтінішті ашу"],
  FAMILY_APPROVAL_RECORDED: ["transfer", "Проверить статус перевода", "Аударым күйін тексеру"],
};
function inboxRow(event) {
  const action=hasOwn(inboxActions,event.state) ? inboxActions[event.state] : null;
  const text=hasOwn(statuses,event.state) ? status(event.state) : label(event.state);
  const cta=action?.[0]===event.kind ? '<span class="notice-action">'+T(action[1],action[2])+'</span>' : "";
  const reference=cta ? T(event.kind==="report" ? "Обращение" : "Перевод", event.kind==="report" ? "Өтініш" : "Аударым")+
    " · "+String(event.object_id).slice(-8)+" · " : "";
  return `<button class="live-row security-notice" data-inbox-state="${E(event.state)}" data-object="${E(event.kind)}" data-object-id="${E(event.object_id)}">
    <strong>${E(text)}</strong><small>${E(reference+when(event.time))}</small>${cta}</button>`;
}
function homeInboxView(expanded) {
  if (!homeInboxUnavailable && !homeNotices.length) return "";
  const heading=T("Сообщения безопасности","Қауіпсіздік хабарламалары");
  const more = homeNotices.slice(3);
  const overflow = more.length ? `<details class="more-security" ${expanded ? "open" : ""}>
    <summary>${T("Ещё сообщения","Қалған хабарламалар")} · ${more.length}</summary>${more.map(inboxRow).join("")}</details>` : "";
  return `<section class="wallet-section home-security" aria-label="${heading}"><div class="w-heading">
    <h2>${heading}</h2><button data-action="inbox">${T("Все сообщения","Барлық хабарлама")}</button></div>
    ${homeInboxUnavailable ? '<p>'+T("Не удалось загрузить сообщения.","Хабарламаларды жүктеу мүмкін болмады.")+'</p>' : homeNotices.slice(0,3).map(inboxRow).join("")+overflow}</section>`;
}
async function refreshHomeInbox() {
  if (page!=="home" || loading || document.hidden || Date.now()<nextHomeInboxRead || gateway?.role!=="client") return;
  const session=gateway, revision=viewRevision;
  const current=()=>gateway===session && viewRevision===revision && page==="home";
  nextHomeInboxRead=Date.now()+30000;
  let notices=[], unavailable=false;
  try {
    const response = await session.request("/inbox?view=actions");
    const seen = new Set();
    for (const event of response.items) {
      const key = event.kind + "/" + event.object_id;
      if (seen.has(key) || inboxActions[event.state]?.[0] !== event.kind) continue;
      seen.add(key);
      notices.push(event);
    }
  } catch(e) {
    if (!current()) return;
    if (e.status===401) {
      clearVisible();await identity.write("session",null);error=errText(401);render();return;
    }
    unavailable=true;
    if(e.status===429) nextHomeInboxRead=Date.now()+Math.max(30,Number(e.retryAfter)||60)*1000;
  }
  if (!current() || homeInboxUnavailable===unavailable && JSON.stringify(homeNotices)===JSON.stringify(notices)) return;
  homeNotices=notices;homeInboxUnavailable=unavailable;render();
}
function contactsView() {
  return `${title(T("Круг доверия", "Сенім шеңбері"), T("Близкий может сообщить о подозрении. Для подтверждения крупных переводов выберите его в настройках семейной защиты после того, как он примет приглашение.", "Жақыныңыз күдік туралы хабарлай алады. Ірі аударымдарды растау үшін, ол шақыруды қабылдаған соң оны отбасылық қорғау баптауларынан таңдаңыз."))}<section class="paper">${(data?.contacts ?? []).map((c) => `<div class="contact"><strong>${E(c.alias || T("Контакт", "Контакт"))}</strong><p>${E(label(c.state))}</p><small>${E(c.language === "kk" ? "Қазақша" : "Русский")}</small>${c.state !== "CONTACT_REVOKED" ? `<button class="text-button" data-revoke="${E(c.id)}">${T("Отозвать согласие", "Келісімді қайтарып алу")}</button>` : ""}</div>`).join("") || `<p>${T("Контакты не подключены.", "Контактілер қосылмаған.")}</p>`}</section><p class="callout">${account?.telegram_mode === "test" ? T("Уведомления отправляются согласившимся участникам теста в Telegram.", "Telegram хабарламалары келісім берген сынақ қатысушыларына жіберіледі.") : T("Учебная доставка сохраняет уведомления на сервере.", "Оқу режимінде хабарламалар серверде сақталады.")}</p>${button("invite-confirm", T("Пригласить близкого", "Жақын адамды шақыру"), "secondary")}`;
}
function graphView(graph=data, compact=false) {
  const nodes = graph?.nodes ?? [],
    edges = graph?.edges ?? [],
    visible = nodes.slice(0, 30);
  const {points:coords,box}=layoutNetwork(visible);
  const diagram=`<svg class="graph" tabindex="0" viewBox="${box.join(" ")}" role="img" aria-label="${T("Граф связей", "Байланыстар графы")}">${edges
    .filter((e) => coords.has(e.source) && coords.has(e.target))
    .map(
      (e) =>
        `<line data-edge="${E(e.id)}" class="${e.data?.highlight ? "evidence-edge" : ""}" x1="${coords.get(e.source).x}" y1="${coords.get(e.source).y}" x2="${coords.get(e.target).x}" y2="${coords.get(e.target).y}"/>`,
    )
    .join(
      "",
    )}${visible.map((n, i) => `<g class="${["mule", "hub"].includes(n.data.role) ? n.data.role : "normal"}"><circle cx="${coords.get(n.id).x}" cy="${coords.get(n.id).y}" r="15"/><text x="${coords.get(n.id).x}" y="${coords.get(n.id).y + 4}" text-anchor="middle">${i + 1}</text></g>`).join("")}</svg>`;
  if(compact)return diagram;
  return `${title(T("Связи получателя", "Алушының байланыстары"), T("Признаки дроп-сети — основание для проверки, а не доказательство вины.", "Дроп-желі белгілері — тексеруге негіз, кінәнің дәлелі емес."))}${diagram}<p class="fine">${T("Схема показывает до 30 узлов; полный ответ ограничен сервером.", "Сызба 30 түйінге дейін көрсетеді; толық жауапты сервер шектейді.")}</p><div class="node-list">${nodes.map((n, i) => `<div><strong>${i + 1}. ${E(n.data.label)}</strong><small>${E(label(n.data.role))} · ${T("входящие / исходящие", "кіріс / шығыс")}: ${Number(n.data.in_degree)} / ${Number(n.data.out_degree)}</small><small>${T("Подозрение на транзит", "Транзит күдігі")}: ${n.data.suspected_mule ? T("да", "иә") : T("нет", "жоқ")} · ${T("общие устройства", "ортақ құрылғылар")}: ${Number(n.data.shared_device_accounts)}</small></div>`).join("")}</div>`;
}
function timelineView() {
  return `${title(T("Хронология операции","Операция хронологиясы"))}<section class="paper"><ol class="timeline">${(data?.events ?? []).map((e) => `<li><strong>${E(e[lang === "ru" ? "description_ru" : "description_kk"])}</strong><small>${when(e.timestamp)} · ${E(label(e.category))}</small></li>`).join("")}</ol></section>${data?.next_cursor ? button("timeline-more", T("Следующие события", "Келесі оқиғалар"), "secondary") : ""}`;
}
function systemView() {
  return `${title(T("Состояние интеграций", "Интеграциялар күйі"))}<section class="paper">${["database", "redis", "worker", "telegram", "gateway"].map((k) => `<div class="connection"><strong>${E(label(k))}</strong><small>${E(label(data?.[k]))}</small></div>`).join("")}<p>${T("В очереди", "Кезекте")}: ${Number(data?.queue?.notifications_queued ?? 0)}</p><p>${T("Ошибок доставки", "Жеткізу қатесі")}: ${Number(data?.queue?.notifications_failed ?? 0)}</p><p class="fine">${when(data?.checked_at)} · ${T("Настоящие провайдеры не опрашиваются", "Нақты провайдерлер сұралмайды")}</p></section>${button("system", T("Обновить", "Жаңарту"), "secondary")}`;
}
const caseStates={NEW:["Новое","Жаңа"],IN_REVIEW:["В работе","Қарастырылуда"],NEEDS_INFORMATION:["Ждём уточнения","Жауап күтілуде"],ESCALATED:["Передано старшему","Аға маманға берілді"],RESOLVED:["Разбор завершён","Талдау аяқталды"],CLOSED:["Закрыто","Жабылды"]};
const caseState=k=>caseStates[k]?T(...caseStates[k]):E(k);
function firstActionLabel(record, sample) {
  if (!record.reported_at || !sample) return "";
  const start = Date.parse(record.reported_at);
  const first = Date.parse(record.first_staff_action_at);
  if (Number.isFinite(first)) {
    const minutes = Math.max(0, Math.floor((first - start) / 60000));
    return T("Первое действие через " + minutes + " мин", "Алғашқы әрекет " + minutes + " мин өткенде жасалды");
  }
  if (["CLOSED", "RESOLVED"].includes(record.state)) return T("Действие сотрудника в журнале отсутствует", "Журналда қызметкердің әрекеті жоқ");
  const remaining = Date.parse(record.first_action_due_at) - Date.parse(sample);
  if (remaining <= 0) return T("Первый час истёк · ждёт сотрудника", "Бір сағат өтті · қызметкердің әрекеті күтілуде");
  const minutes = Math.ceil(remaining / 60000);
  return T("До конца первого часа " + minutes + " мин", "Бірінші сағаттың аяқталуына " + minutes + " мин қалды");
}
function firstActionPanel() {
  return (data?.sampled_at ? '<section class="paper"><h2>'+T("Первый час после обращения","Өтініш түскеннен кейінгі алғашқы сағат")+'</h2><p>'+
      T("Учебная цель — первое действие сотрудника в течение 60 минут с момента обращения.","Оқу мақсаты — өтініш түскеннен кейін 60 минут ішінде қызметкердің алғашқы әрекетін тіркеу.")+'</p>'+
      '<button class="secondary" data-action="first-action-filter" aria-pressed="'+awaitingFirstAction+'">'+
      (awaitingFirstAction ? T("Показать все дела","Барлық істі көрсету") : T("Ждут сотрудника · сначала давние","Қызметкерді күткендер · ерте түскені алдымен"))+'</button></section>' : "");
}
function disputePanel() {
  return (!juryWallet || !disputeQueue?.items?.length ? "" :
    '<section class="paper"><h2>'+T("Спорные зачисления на проверке", "Тексеріліп жатқан даулы түсімдер")+'</h2>'+
    disputeQueue.items.map(r=>'<button class="graph-record" data-detail="'+E(r.id)+'"><strong>'+amount(r.amount)+'</strong><small>'+E(when(r.at))+' · '+E(r.id.slice(-8))+'</small></button>').join("")+
    (disputeQueue.has_more?'<small>'+T("Последние 25 обращений", "Соңғы 25 өтініш")+'</small>':"")+'</section>');
}
function deviceReceiptPanel() {
  return (deviceReceipt?.id === selectedId && deviceReceipt?.verified
    ? '<section class="paper"><strong>' + T("Клиент подтвердил перевод ключом устройства", "Клиент аударымды құрылғы кілтімен растады") + '</strong><p>' +
      E(ledgerTime(deviceReceipt.verified_at)) + " · " + amount(deviceReceipt.amount) + '</p></section>' : "");
}
function casesView() {
  if(product)return title(T("Дела SOC","SOC істері"))+desk.queue(queueSnapshot)+button("reports",T("Обращения клиентов","Клиент өтініштері"),"secondary")+
    '<form id="case-filter" class="ledger-filter"><label>'+T("Статус дела","Істің күйі")+'<select name="state"><option value="">'+T("Все дела","Барлық істер")+'</option>'+Object.keys(caseStates).map(k=>'<option value="'+k+'" '+(caseFilter===k?'selected':'')+'>'+caseState(k)+'</option>').join("")+'</select></label><button class="secondary">'+T("Применить","Қолдану")+'</button></form>'+
    firstActionPanel()+
    ((data?.items||[]).map(c=>'<button class="live-row" data-case="'+E(c.id)+'"><div><strong>'+E(label(c.category))+'</strong><span class="status-pill">'+caseState(c.state)+'</span></div><small>'+when(c.reported_at ?? c.created_at)+'</small>'+
      (data.sampled_at ? '<small>'+E(firstActionLabel(c,data.sampled_at))+'</small>' : "")+'</button>').join("")||'<p class="empty">'+T("По этому фильтру дел нет.","Бұл сүзгі бойынша іс жоқ.")+'</p>')+
    (caseOffset?button("case-prev",T("Назад","Артқа"),"secondary"):"")+(data?.has_more?button("case-next",T("Ещё","Тағы"),"secondary"):"");
  return `${title(T("Дела SOC", "SOC істері"))}<div class="inline-actions">${button("reports", T("Обращения", "Өтініштер"), "secondary")}</div>${(data?.items ?? []).map((c) => `<button class="live-row" data-case="${E(c.id)}"><div><strong>${E(label(c.category))}</strong><span class="status-pill">${E(caseState(c.state))}</span></div><small>${when(c.created_at)} · v${Number(c.version)}</small></button>`).join("") || `<p class="empty">${T("Дел пока нет", "Істер әзірге жоқ")}</p>`}${data?.next_cursor ? button("cases-more", T("Ещё", "Тағы"), "secondary") : ""}`;
}
function caseView() {
  return data
    ? `${title(T("Работа с делом", "Іспен жұмыс"))}<section class="paper case-summary"><small>SOC · ${when(data.created_at)}</small><h2>${E(label(data.category))}</h2><p>${caseState(data.state)} · v${Number(data.version)}</p><p class="fine">${E(data.assignee ?? T("Не назначено", "Тағайындалмаған"))}</p><p class="break-id">${E(data.id)}</p></section>${data.state === "NEW" ? button("case-review", T("Взять в рассмотрение", "Қарауға алу")) : ""}${desk.closeCase(data)}<p class="fine">${T("Действия фиксируются в журнале. Это не решение банка.", "Әрекеттер журналда сақталады. Бұл банк шешімі емес.")}</p>`
    : "";
}
function partnerSignalView() {
  const result = partnerSignal?.id === data.id && partnerSignal.caseVersion === data.version ? partnerSignal : null;
  const states = {
    review: T("Партнёру предложена ручная проверка", "Серіктеске қолмен тексеру ұсынылды"),
    withdrawn: T("Предыдущее предупреждение отозвано", "Алдыңғы ескерту қайтарылды"),
    expired: T("Срок предупреждения истёк", "Ескертудің мерзімі аяқталды"),
    no_signal: T("По этому делу нет подтверждённого сигнала", "Осы іс бойынша расталған белгі жоқ"),
    unlinked: T("Для сверки нужно дело, связанное с переводом", "Салыстыру үшін аударымға байланысты іс қажет"),
  };
  const expired = result?.expires_at && Date.parse(result.expires_at) <= Date.now();
  return '<section class="paper"><h2>'+T("Проверка в банке-партнёре", "Серіктес банкте тексеру")+'</h2><p>'+
    T("Два учебных банка сверяют статус этого дела. Банк Б проверяет подпись ответа и срок его действия.", "Екі оқу банкі осы істің күйін салыстырады. Б банкі жауаптың қолтаңбасы мен жарамдылық мерзімін тексереді.")+'</p>'+
    (result ? '<p role="status"><strong>'+E(expired ? T("Обновите ответ", "Жауапты жаңартыңыз") : states[result.state])+'</strong>'+
      (result.reference ? '<br><small>Ed25519 · '+E(result.reference)+' · '+T("действует до ", "жарамды уақыты ")+E(when(result.expires_at))+'</small>' : "")+'</p>' : "")+
    button("query-partner-signal", T("Проверить статус", "Күйін тексеру"), "secondary")+'</section>';
}
function enrichmentView() {
  return `${title(T("Доказательства интеграций", "Интеграция деректері"))}<section class="paper"><h2>${T("Учебный реестр получателей","Алушылардың оқу тізілімі")}</h2>${(data?.external_checks ?? []).map((c) => `<p>${E(c[lang === "ru" ? "description_ru" : "description_kk"] ?? label(c.result?.status))}</p>`).join("") || `<p>${T("Проверок нет", "Тексерулер жоқ")}</p>`}<h2>${T("Уведомления", "Хабарламалар")}</h2>${(data?.notifications ?? []).map((n) => `<p>${E(label(n.state))}</p>`).join("") || `<p>${T("Отправок нет", "Жіберілімдер жоқ")}</p>`}</section>`;
}
function gatewayView() {
  return `${title(T("Проверить получателя","Алушыны тексеру"), T("Проверка по учебному справочнику.", "Оқу анықтамалығы бойынша тексеру."))}<section class="paper"><form id="gateway-form" class="form-stack"><label>${T("Синтетический идентификатор", "Жасанды идентификатор")}<select name="identifier"><option value="SYN-CLEAR-001">${T("Без сигналов","Белгі жоқ")}</option><option value="SYN-REVIEW-001">${T("Требует проверки","Тексеруді қажет етеді")}</option><option value="SYN-NETWORK-001">${T("Связь с сетью дропов","Дроптар желісімен байланыс")}</option></select></label><button type="submit" class="primary">${T("Проверить", "Тексеру")} →</button></form>${data ? `<p>${E(data[lang === "ru" ? "description_ru" : "description_kk"])}</p><p class="fine">${E(label(data.result?.status))} · ${T("Учебный реестр","Оқу тізілімі")}</p>` : ""}</section>`;
}
function roleTitle() {
  if (gateway.role==="platform_admin") return T("Администратор платформы","Платформа әкімшісі");
  if (gateway.role==="admin") return T("Сотрудник SOC","SOC қызметкері");
  return E(account?.display_name || T("Клиент","Клиент"));
}
function settingsRow(action, art, label, trailing = "", attributes = "") {
  return `<button class="settings-row" data-action="${action}" ${attributes} ${loading ? "disabled" : ""}><i class="art art-${art}" aria-hidden="true"></i><span>${E(label)}</span>${trailing || '<b class="chevron" aria-hidden="true"></b>'}</button>`;
}
let appInfo = null;
void installedBuild().then(info => {
  appInfo = info;
  if (info && page === "settings") render();
}).catch(() => {});

function settingsView() {
  const edition = appInfo ? E(appInfo.version) + " · " + T("Сборка", "Жинақ") + " " + E(appInfo.build) : "2.9";
  if (product && gateway.role === "client") {
    const name = account?.display_name || T("Клиент","Клиент");
    const letters = String(name).trim().split(/\s+/).slice(0, 2).map(w => Array.from(w)[0] || "").join("").toUpperCase();
    const dark = currentTheme() === "dark";
    const toggle = `<b class="switch" aria-hidden="true"></b>`;
    return `<section class="profile-hero"><h1 tabindex="-1">${T("Профиль","Профиль")}</h1><span class="profile-avatar" aria-hidden="true">${E(letters)}<i></i></span><h2>${E(name)}</h2><p class="profile-pill"><b>saq bol</b> · ${T("Учебный счёт","Оқу шоты")}</p></section>` +
      `<section class="settings-group"><h2>${T("Безопасность","Қауіпсіздік")}</h2>` +
      settingsRow("remember-settings", "lock", gateway.remember ? T("Сохранённый вход включён","Сақталған кіру қосулы") : T("Сохранённый вход выключен","Сақталған кіру өшірулі")) +
      settingsRow("contacts", "family", T("Мои согласия","Келісімдерім")) +
      settingsRow("inbox", "shield", T("Сообщения безопасности","Қауіпсіздік хабарламалары")) + `</section>` +
      `<section class="settings-group"><h2>${T("Приложение","Қолданба")}</h2>` +
      settingsRow("language", "lang", T("Язык · Русский / ҚАЗ","Тіл · Қазақша / РУС")) +
      settingsRow("theme", "moon", T("Тёмная тема","Қараңғы тақырып"), toggle, `role="switch" aria-checked="${dark}"`) +
      settingsRow("open-guardian", "plane", T("Открыть Telegram-бот","Telegram-ботты ашу")) + `</section>` +
      button("logout",T("Выйти","Шығу"),"secondary") +
      `<p class="screen-foot">Saq Bol × BCC ${edition} · ${T("Учебный стенд","Оқу стенді")}</p>`;
  }
  if (product) return title(T("Профиль","Профиль")) + `<section class="profile-sheet"><i>${icon("settings")}</i><div><h2>${roleTitle()}</h2>${gateway.role==="client"?"<p>"+accountLabel()+"</p>":""}<small>Saq Bol × BCC ${edition} · ${T("Учебный стенд","Оқу стенді")}</small></div></section>` +
    button("remember-settings",gateway.remember ? T("Сохранённый вход включён · Изменить","Сақталған кіру қосулы · Өзгерту") : T("Сохранённый вход выключен · Изменить","Сақталған кіру өшірулі · Өзгерту"),"secondary") +
    button("language",T("Язык · Русский","Тіл · Қазақша"),"secondary") +
    (gateway.role === "client" ? button("contacts",T("Мои согласия","Келісімдерім"),"secondary")+button("open-guardian",T("Открыть Telegram-бот","Telegram-ботты ашу"),"secondary") : "") + button("logout",T("Выйти","Шығу"));
  return `${title(T("Профиль доступа", "Кіру профилі"))}<section class="paper"><h2>${roleTitle()}</h2><p>${T("Роль назначена сервером. Сессия действует 30 минут, затем нужен повторный вход.", "Рөлді сервер тағайындады. Сессия 30 минутқа жарамды, содан кейін қайта кіру қажет.")}</p><p class="fine">${E(gateway.origin)}</p></section>${button("logout", T("Выйти из аккаунта", "Аккаунттан шығу"), "secondary")}`;
}
function sampleView() {
  const item = SAMPLE.items.find((row) => row.id === sampleId);
  const intro = T(
    "Снимок тестового стенда. Доступен офлайн, только для просмотра.",
    "Тест стендінің сақталған деректері. Офлайн көруге болады.",
  );
  if (!item)
    return (
      title(T("Примеры работы SOC", "SOC жұмыс мысалдары"), intro) +
      SAMPLE.items
        .map(
          (row) =>
            `<button class="live-row" data-sample="${E(row.id)}"><div><strong>${amount(row.amount)}</strong><span>${E(status(row.status))}</span></div><p>ML ${E(row.ml ?? "—")} / 100</p></button>`,
        )
        .join("")
    );
  return (
    title(status(item.status), intro) +
    `<section class="paper"><h2>${amount(item.amount)}</h2><p>ML ${E(item.ml ?? "—")} / 100 · ${E(item.model)}</p>${item.reasons.map((reason) => `<p>${E(reason[lang === "ru" ? "reason_ru" : "reason_kk"])}</p>`).join("")}</section><section class="paper"><h2>${T("Граф получателя", "Алушы графы")}</h2><p>${T("Узлы", "Түйіндер")} ${item.nodes} · ${T("Связи", "Байланыстар")} ${item.edges}</p><p>${T("Узлы для проверки", "Тексерілетін түйіндер")} ${item.suspects}</p></section>`
  );
}
const wallet=walletUI({T,E,amount,when,button,status});
const desk=serviceDesk({T,E,when,title,button,amount,status});
function callLogView() {
  const heading = title(T("Банк мне звонит?", "Банк маған қоңырау шалып жатыр ма?"));
  const intro = '<p class="callout">' + T("Сверьте звонок с учебным журналом исходящих звонков.", "Қоңырауды оқу стендінің шығыс қоңыраулар журналымен салыстырыңыз.") + '</p>';
  const check = button("check-call", T("Проверить тестовый журнал", "Тест журналын тексеру"));
  let result = "";
  if (data && typeof data.verified === "boolean") {
    const state = data.verified ? T("В журнале есть исходящий звонок", "Журналда шығыс қоңырауы бар") : T("В журнале нет исходящего звонка", "Журналда шығыс қоңырауы жоқ");
    result = '<section class="paper" role="status"><strong>' + state + '</strong>';
    if (data.verified && data.employee_name) result += '<p>' + T("Сотрудник в записи", "Журналдағы қызметкер") + ' · ' + E(data.employee_name) + '</p>';
    if (data.verified && data.started_at) result += '<p>' + T("Начало звонка", "Қоңырау басталған уақыт") + ' · ' + E(when(data.started_at)) + '</p>';
    if (data.checked_at) result += '<p>' + T("Время проверки", "Тексеру уақыты") + ' · ' + E(when(data.checked_at)) + '</p>';
    result += '</section>';
  } else if (failureState) {
    result = '<p role="status">' + T("Журнал недоступен. Проверить звонок пока не удалось.", "Журнал қолжетімсіз. Қоңырауды тексеру әзірге мүмкін болмады.") + '</p>';
  }
  return heading + intro + check + result + '<section class="paper"><p>' + T("Если просят перевести деньги на «безопасный счёт», завершите разговор и сами позвоните в банк.", "Ақшаны «қауіпсіз шотқа» аударуды сұраса, әңгімені аяқтап, банкке өзіңіз қоңырау шалыңыз.") + '</p><a class="text-button" href="tel:505">' + T("Позвонить в BCC · 505", "BCC-ге қоңырау шалу · 505") + '</a></section>';
}

const screens = {
  rules:()=>rulesView(data,{T,E,amount,when,button}),
  pin:()=>pinView(data,{T,E}),
  mule:()=>muleView(mule,data,{T,E,amount,when,button}),
  cash:()=>cashWindow(data,{T,E,amount,when,button}),
  brandReports:()=>brandReports(data,T,E),
  staff:()=>desk.staff(data),
  callbacks:()=>desk.callbacks(data),
  analytics:()=>wallet.analytics(data,selectedDay),
  socAnalytics:()=>wallet.soc(data,true),
  incoming:()=>data?'<h1>'+T("Входящий перевод","Кіріс аударым")+'</h1><section class="paper"><h2>+'+amount(data.amount)+'</h2><p>'+E(data.counterparty)+'</p>'+wallet.badge(data.status)+'<p>'+when(data.created_at)+'</p><small>'+E(data.transaction_id)+'</small></section>'+
    disputeView(dispute,"client",certificate,certificateCheck,T,E,amount,button)+participantStatements(participantView,T,E,button,juryWallet,interviewHref):"",
  family: () => familyView(data,T,button,when) + secondSettingsView(data?.second,T,button,when,amount,E,webWallet),
  guard: () => checkView(data,T,button,when,label),
  packet: () => data ? packetView(packetContent(data,T,when,status),E)+button("print-packet",T("Скачать пакет инцидента · PDF","Оқиға құжаттарын жүктеу · PDF")) : "",
  sample: sampleView,
  login: loginView,
  home: ()=>gateway?.role==="platform_admin" ? desk.metrics(data) : historyView(),
  inbox: () => title(T("Сообщения безопасности","Қауіпсіздік хабарламалары")) +
    (gateway?.role==="client" ? button("callbacks",T("Запросы на связь","Хабарласу сұраулары"),"secondary") : "")+
    ((data?.items ?? []).map(inboxRow).join("") || (error || loading ? "" : T("Пока нет сообщений","Әзірге хабарлама жоқ"))),
  reportDetail: () => title(T("Квитанция обращения","Өтініш түбіртегі")) + (data ? `<section class="paper"><strong>${E(label(data.state))}</strong><p>${E(data.description)}</p><small>${E(data.id)} · ${when(data.created_at)}</small></section>` : ""),
  history: historyView,
  transfer: transferView,
  review: reviewView,
  detail: () => detailView() + deviceReceiptPanel() +
    participantStatements(participantView,T,E,button,juryWallet,interviewHref)+(evaluation && gateway?.role === "admin" ? officerCallEvidence(evaluation)+disputeView(dispute,"admin",certificate,certificateCheck,T,E,amount,button) : ""),
  questionnaire: questionnaireView,
  receipt: () => receiptView(data, {T, E, amount, lang, button, origin: gateway?.origin || location.origin}),
  safety: safetyView,
  scan: scanView,
  report: reportView,
  reports: reportsView,
  contacts: contactsView,
  graph: graphView,
  timeline: timelineView,
  system: systemView,
  cases: () => casesView() + disputePanel(),
  case: () => caseView() + (juryWallet && data?.id ? partnerSignalView() : ""),
  enrichment: enrichmentView,
  gateway: gatewayView,
  settings: settingsView,
  call: callLogView,
  notifications: () =>
    `${title(T("Уведомления", "Хабарламалар"))}<section class="paper">${data?.length ? data.map((n) => `<p>${E(label(n.state))} · ${when(n.expires_at)}</p>`).join("") : T("По этому переводу пока нет уведомлений.", "Бұл аударым бойынша әзірге хабарлама жоқ.")}</section>`,
  confirmCancel: () =>
    title(T("Отменить перевод?", "Аударым тоқтатылсын ба?")) +
      (evaluation?.transaction_id === selectedId && evaluation?.status === "cooling_off"
        ? `<section class="paper receipt"><strong class="amount">${amount(evaluation.amount)}</strong><p>${E(evaluation.recipient.display_name)} · ${E(evaluation.recipient.iban_masked)}</p></section>` +
          `<p class="callout">${T("После отмены деньги останутся на счёте. Для нового перевода потребуется отдельное поручение.", "Аударым тоқтатылғаннан кейін ақша шотта қалады. Қайта аудару үшін жаңа аударым жасау керек.")}</p>` +
          button("cancel-transfer", T("Да, отменить", "Иә, тоқтату"), "primary", `data-transaction="${E(selectedId)}"`) : "") +
      button("refresh-detail", T("Вернуться к переводу", "Аударымға оралу"), "secondary"),
  invite: () =>
    `${title(T("Тестовое приглашение", "Тест шақыруы"))}<p class="callout">${T("Создайте приглашение для близкого. Уведомления доступны только после его личного согласия.", "Жақын адамыңызға шақыру жасаңыз. Хабарламалар оның жеке келісімінен кейін ғана қолжетімді.")}</p>${button("create-invite", T("Подтверждаю", "Растаймын"))}`,
};
function feedbackView() {
  const alert = error ? `<div class="error-banner" role="alert">${E(error)}</div>` : "";
  if (!loading) return alert;
  const message = page === "login"
    ? T("Подключаемся. Первый вход после перерыва может занять до двух минут.", "Қосылып жатырмыз. Үзілістен кейінгі алғашқы кіру екі минутқа дейін созылуы мүмкін.")
    : T("Получаем данные…", "Деректер алынуда…");
  return alert + `<div class="busy-banner" role="status"><span class="spinner"></span>${message}</div>`;
}

function socGraphControls() {
  const svg=root.querySelector(".graph");
  camera=graphCamera(svg);
  const nodes=data.nodes ?? [], edges=data.edges ?? [];
  const level=root.querySelector("#graph-zoom-level");
  const showZoom=()=>{if(level)level.textContent=Math.round(camera.level()*100)+" %";};
  camera.onchange=showZoom;showZoom();
  let selection=0;
  const sourceRows=async(node,recipient,position=0)=>{
    const target=root.querySelector("#graph-records"), ticket=++selection;
    target.replaceChildren();if(!node)return;
    target.textContent=T("Загружаем операции…","Операциялар жүктелуде…");
    try{
      const q=new URLSearchParams({node,offset:String(position)});
      if(recipient)q.set("recipient",recipient);
      const batch=await gateway.request("/wallet/graph-operations?"+q);
      if(ticket!==selection||!target.isConnected)return;
      target.innerHTML='<h3>'+T("Операции в журнале","Журналдағы операциялар")+'</h3>'+
        (batch.items.map(tx=>'<button class="graph-record" data-detail="'+E(tx.transaction_id)+'"><strong>'+amount(tx.amount)+'</strong><span>'+E(status(tx.status))+' · '+E(when(tx.created_at))+'</span></button>').join("")||'<p>'+T("Для этой связи операций в журнале нет.","Бұл байланыс бойынша журналда операциялар жоқ.")+'</p>');
      for(const [show,next,text] of [[position>0,position-20,T("Назад","Артқа")],[batch.has_more,position+20,T("Далее","Әрі қарай")]]){
        if(show){const b=document.createElement("button");b.className="secondary";b.textContent=text;b.onclick=()=>sourceRows(node,recipient,next);target.append(b);}
      }
    }catch(e){if(ticket===selection && target.isConnected)target.textContent=errText(e.status);}
  };
  const selectNode=i=>{
    const n=nodes[i];
    void sourceRows(n?.id);
    camera.focus(root.querySelectorAll(".graph circle")[i]);
    [...root.querySelectorAll(".graph g")].forEach((g,j)=>g.classList.toggle("focused-node",String(j)===String(i)));
    root.querySelectorAll("[data-node-index]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.nodeIndex===String(i))));
    root.querySelector("#node-detail").textContent=n?T("Выбран","Таңдалды")+": "+n.data.label+' · '+T("входящие / исходящие","кіріс / шығыс")+' '+n.data.in_degree+' / '+n.data.out_degree:'';
  };
  root.querySelectorAll(".graph g").forEach((g,i)=>g.onclick=()=>selectNode(i));
  root.querySelectorAll("[data-node-index]").forEach(b=>b.onclick=e=>{e.stopPropagation();selectNode(Number(b.dataset.nodeIndex));});
  root.querySelector("#edge-focus").onchange=e=>{
    const edge=edges.find(v=>v.id===e.target.value);
    void sourceRows(edge?.data.edge_type==="transfer"?edge.source:null,edge?.target);
    for(const l of root.querySelectorAll(".graph line")) l.classList.toggle("selected-edge", l.dataset.edge===edge?.id);
    root.querySelector("#edge-detail").textContent=edge?(edge.data.edge_type==="transfer"?T("Переводы","Аударымдар"):T("Общее устройство","Ортақ құрылғы"))+" · "+edge.data.tx_count:"";
  };
}
// SOC workspace (staff role "admin"): redesigned screens. Client and platform roles keep their views.
const soc=socUI({T,E,amount,status,label,caseState,lang:()=>lang,loading:()=>loading,days:()=>socDays,moneyOutcome});
const socMode=()=>product && ["admin","platform_admin"].includes(gateway?.role) && !!gateway?.token;
const platformMode=()=>socMode() && gateway.role==="platform_admin";
let socCasesAt="";
{
  const legacy={...screens};
  const own={
    brandReports:()=>brandReports(data,T,E),
    home:()=>soc.home({summary,feed:data,filter,query,offset,projector,order:feedOrder})+button("brand-reports",T("Сообщения о подделках","Жалған ресурстар туралы хабарламалар"),"secondary"),
    detail:()=>evaluation?soc.detail(evaluation,{timer:timerText(),callEvidence:officerCallEvidence(evaluation)})+deviceReceiptPanel()+participantStatements(participantView,T,E,button,juryWallet,interviewHref)+(gateway.role==="admin"?disputeView(dispute,"admin",certificate,certificateCheck,T,E,amount,button):""):"",
    cases:()=>soc.cases({data,queue:queueSnapshot,filter:caseFilter,offset:caseOffset,caseState,states:caseStates,updated:socCasesAt})+firstActionPanel()+disputePanel(),
    graph:()=>data?soc.graph(data,{subject:gateway?.role==="admin"?graphSubject:""}):"",
    approvals:()=>soc.approvals(data),
    socAnalytics:()=>soc.analytics(data),
    system:()=>soc.system(data),
    settings:()=>soc.profile({remember:gateway.remember,dark:currentTheme()==="dark",origin:gateway.origin,edition:appInfo ? appInfo.version+" · "+T("Сборка","Жинақ")+" "+appInfo.build : "2.9"}),
    case:()=>{
      if(!data)return "";
      const open=!["RESOLVED","CLOSED"].includes(data.state);
      const actions=(open?`<form id="case-note" class="form-stack"><label>${T("Заметка аналитика","Талдаушы жазбасы")}<textarea name="note" required minlength="10" maxlength="500"></textarea></label><button>${T("Сохранить заметку","Жазбаны сақтау")}</button></form>`:"")+
        (["owner_demo","guardian_timeout","guardian_signal","self_reported"].includes(data.source) && ["IN_REVIEW","ESCALATED"].includes(data.state)?button("case-information",T("Спросить, что требовал звонящий","Қоңырау шалушының талабын сұрау"),"secondary"):"")+
        (data.assignee!=="demo_analyst_a" && open?button("case-assign",T("Назначить на себя","Өзіме тағайындау"),"secondary"):"")+
        (caseEvidence?.transaction_id && !(caseTransaction && caseTransaction.transaction_id===caseEvidence.transaction_id)?'<button class="secondary" data-detail="'+E(caseEvidence.transaction_id)+'">'+T("Связанная операция","Байланысты операция")+'</button>':"");
      const linked=caseTransaction && caseTransaction.transaction_id===caseEvidence?.transaction_id;
      return soc.caseView({data,events:caseEvents.map(e=>({...e,outcome:desk.outcomeLabel(e.reason)})),
        tx:linked?caseTransaction:null,evidence:linked?caseEvidence:null,network:linked?caseNetwork:null,
        actions,closeForm:desk.closeCase(data),callback:desk.officerCallback(data,callbackView),selfReport:selfReport?.case_id===data.id?selfReport:null})+(juryWallet&&data.id?partnerSignalView():"")+participantStatements(participantView,T,E,button,juryWallet,interviewHref);
    },
  };
  // SOC-only screens (approvals) have no legacy view: wrap every key, or they fall back to the login form.
  for(const key of new Set([...Object.keys(screens),...Object.keys(own)])){
    screens[key]=()=>{
      if(!socMode())return (legacy[key]??loginView)();
      if(platformMode()){
        if(key==="home")return soc.metrics(data);
        if(key==="staff")return soc.staff(data);
        if(key==="settings")return soc.profile({remember:gateway.remember,dark:currentTheme()==="dark",origin:gateway.origin,platform:true,edition:appInfo ? appInfo.version+" · "+T("Сборка","Жинақ")+" "+appInfo.build : "2.9"});
        return soc.plain((legacy[key]??loginView)());
      }
      return own[key]?own[key]():soc.plain((legacy[key]??loginView)());
    };
  }
}
function render() {
  const homeNoticesExpanded = page === "home" && root.querySelector(".more-security")?.open;
  document.documentElement.lang = lang;
  root.classList.toggle("projector",projector && gateway?.role==="admin");
  root.dataset.screen=page;root.dataset.actor=gateway?.role||"guest";
  const nav =
    gateway?.role === "admin"
      ? [
          ["home", "◫", T("Лента", "Тізім")],
          ["cases", "▤", T("Дела", "Істер")],
          ["system", "◎", T("Система", "Жүйе")],
          ["settings", "◉", T("Профиль", "Профиль")],
        ]
      : [
          ["home", "⌂", T("Главная", "Басты")],
          ["history", "◷", T("История", "Тарих")],
          ["safety", "◇", T("Защита", "Қорғаныс")],
          ["settings", "◉", T("Профиль", "Профиль")],
        ];
  if(product && gateway?.role==="admin")nav.splice(0,nav.length,["home","",T("Обзор","Шолу")],["cases","",T("Дела","Істер")],["approvals","",T("Решения","Шешімдер")],["socAnalytics","",T("Аналитика","Талдау")],["system","",T("Система","Жүйе")],["settings","",T("Профиль","Профиль")]);
  if (product && gateway?.role === "client") nav.splice(0, nav.length,
    ["home","",T("Главная","Басты")],["history","",T("Операции","Амалдар")],["safety","",T("Защита","Қорғаныс")],["analytics","",T("Аналитика","Талдау")],["settings","",T("Профиль","Профиль")]);
  if (gateway?.role === "platform_admin") nav.splice(0, nav.length,["home","",T("Нагрузка","Жүктеме")],["staff","",T("Доступ","Рұқсат")],["settings","",T("Профиль","Профиль")]);
  const navPage=nav.some(([key])=>key===page)?page:
    (gateway?.role==="admin"?({case:"cases",reports:"cases",reportDetail:"cases",gateway:"system"}[page]||"home"):
    ({detail:"history",incoming:"history",callbacks:"safety",contacts:"safety",scan:"safety",call:"safety",family:"safety",guard:"safety",report:"safety",reports:"safety",reportDetail:"safety",invite:"safety",questionnaire:"history",confirmCancel:"history",mule:"safety"}[page]||"home"));
  if(socMode()){
    const cs=summary?.case_states||{};
    const openCases=platformMode()?0:page==="cases"&&queueSnapshot?.by_state?["NEW","IN_REVIEW","NEEDS_INFORMATION","ESCALATED"].reduce((a,k)=>a+(queueSnapshot.by_state[k]||0),0):
      Object.entries(cs).filter(([k])=>!["RESOLVED","CLOSED"].includes(k)).reduce((a,[,v])=>a+v,0);
    const banners=`${error ? `<div class="error-banner" role="alert">${E(error)}</div>` : ""}${loading ? `<div class="busy-banner" role="status"><span class="spinner"></span>${T("Получаем данные…", "Деректер алынуда…")}</div>` : ""}`;
    root.innerHTML=soc.shell({page,navPage,nav,body:(screens[page] ?? loginView)(),banners,openCases,dark:currentTheme()==="dark",back:backStack.length>0,platform:platformMode()});
  } else
  root.innerHTML = `<div class="shell"><header class="topbar"><button class="back" data-action="back" aria-label="${T("Назад", "Артқа")}">←</button><div class="wordmark"><img src="mark.svg" alt=""><span>${product && page === "login" ? "Saq Bol × BCC" : "saq bol"}</span></div><span class="role-tag">${gateway?.role ? roleTitle() : "Android"}</span><button class="text-button" data-action="language">${lang === "ru" ? "ҚАЗ" : "РУС"}</button></header><div class="demo-strip ${gateway?.token ? "connected-strip" : ""}">${gateway?.token ? T("Учебный сервер · синтетические данные", "Оқу сервері · синтетикалық деректер") : T("Saq Bol × BCC · Клиент и SOC","Saq Bol × BCC · Клиент және SOC")}</div><main>${gateway?.ephemeralStore && page === "settings" ? `<p class="hint">${T("После перезапуска учебного сервера история и сеансы сбрасываются.", "Оқу сервері қайта іске қосылғанда тарих пен кіру сеанстары тазартылады.")}</p>` : ""}${product && page === "login" ? "" : feedbackView()}${(screens[page] ?? loginView)()}</main>${gateway?.token ? `<nav class="bottom-nav connected-nav" aria-label="${T("Навигация", "Навигация")}">${nav.map(([key, mark, label]) => `<button data-nav="${key}" aria-current="${(product?navPage:page) === key ? "page" : "false"}" ${loading ? "disabled" : ""}><b aria-hidden="true">${product ? icon(key==="socAnalytics"?"analytics":key==="history"&&gateway?.role==="client"?"transfer":key) : mark}</b><span>${label}</span></button>`).join("")}</nav>` : ""}</div>`;
  paintPauseRing();
  if (product && gateway?.role === "client" && gateway.token) {
    watchDecoys(gateway);
    if (decoyReveal) root.insertAdjacentHTML("beforeend", revealView(decoyReveal, {T, E, lang}));
  }
  if (page === "login" && sharedItem) root.querySelector("main")?.insertAdjacentHTML("afterbegin",
    '<p class="shared-note" role="status">'+T("Войдите, и мы проверим сообщение, которым вы поделились.","Кіріңіз — бөліскен хабарламаңызды тексереміз.")+'</p>');
  if (product) {
    if(workspaceRead?.pending.size && ["home","staff","cases"].includes(page)) {
      const marker=document.createElement("p");
      marker.className="sync-note";marker.setAttribute("role","status");
      marker.textContent=T("Обновляем данные…","Деректер жаңартылуда…");
      root.querySelector("main").append(marker);
      for(const [part,action] of [["summary","retry-summary"],["account","retry-home"]]){
        if(workspaceRead.pending.has(part))root.querySelector('[data-action="'+action+'"]')?.setAttribute("hidden","");
      }
    }
    if(workspaceRead?.updatedAt && !workspaceRead.pending.size) {
      const meta=document.createElement("small");
      meta.className="sync-note";
      meta.textContent=T("Данные получены","Деректер алынды")+" · "+workspaceRead.updatedAt.toLocaleTimeString(lang==="ru"?"ru-RU":"kk-KZ");
      root.querySelector("main").append(meta);
    }
    if (gateway?.role==="client" && page==="home")
      root.querySelector(".wallet-overview")?.insertAdjacentHTML("afterend",homeInboxView(homeNoticesExpanded));
    if (gateway?.role==="client" && page==="home" && awaitingReplyCount>0)
      root.querySelector("main").insertAdjacentHTML("afterbegin",button("callbacks",
        T("Отдел антифрода ждёт ответа","Антифрод бөлімі жауап күтуде")+" · "+awaitingReplyCount,"secondary"));
    if(error && lastRead?.page===page && gateway?.token && !loading)root.querySelector(".error-banner")?.insertAdjacentHTML("beforeend",button("reload-screen",T("Обновить экран","Экранды жаңарту"),"secondary"));
    if (gateway?.role==="admin" && page==="home" && !socMode()) root.querySelector("main").insertAdjacentHTML("afterbegin",button("projector",projector?T("Обычный вид","Қалыпты көрініс"):T("Режим проектора","Проектор режимі"),"projector-switch",'aria-pressed="'+projector+'"'));
    root.querySelector(".demo-strip")?.remove();
    root.querySelector(".role-tag")?.remove();
    const back = root.querySelector(".back");
    // Main tabs are reached from the bottom navigation, so they show no back arrow or profile shortcut.
    if (["login","home","history","safety","analytics"].includes(page)) back.remove();
    // Clients reach the profile from the bottom navigation; staff roles keep the shortcut.
    if (gateway?.token && gateway.role !== "client" && !socMode() && !["home","settings"].includes(page)) root.querySelector(".topbar").insertAdjacentHTML("beforeend",
      `<button data-action="settings" class="profile-button" aria-label="${T("Профиль","Профиль")}">${icon("settings")}</button>`);

    if (page === "scan") {
      const form=root.querySelector("#scan-form");
      form.querySelector("button[type=submit]").textContent=T("Отправить учебный текст на сервер для расширенной проверки","Оқу мәтінін кеңейтілген тексеруге серверге жіберу");
      form.querySelector("button[type=submit]").insertAdjacentHTML("beforebegin",button("private-check",T("Проверить фразы на устройстве","Сөздерді құрылғыда тексеру"),"secondary",'type="button"'));
      if (privateMatches!==null) form.parentElement.insertAdjacentHTML("afterend",'<section class="paper">'+privateFragments()+
        (signalChoices.length?button("reports",T("Выбрать моё обращение","Өтінішімді таңдау"),"secondary"):"")+'</section>');
      form.insertAdjacentHTML("afterbegin",'<label>'+T("Прочитать скриншот","Скриншотты оқу")+'<input class="ocr-input" type="file" accept="image/png,image/jpeg"></label><p class="hint" role="status" id="ocr-status">'+T("Изображение остаётся на телефоне. Перед проверкой можно исправить текст.","Сурет телефонда қалады. Тексерер алдында мәтінді түзете аласыз.")+'</p>');
      form.querySelector("input[type=file]").onchange = async e => {
        const file=e.target.files[0], message=form.querySelector("#ocr-status"), submit=form.querySelector("[type=submit]");
        if(!file) return;
        e.target.disabled=submit.disabled=true;
        message.textContent=T("Распознаём на устройстве…","Құрылғыда мәтін танылуда…");
        try {const text=await readScreenshot(file); if(text && form.isConnected){scanText=text;form.elements.text.value=text;scanResult=null;}
          message.textContent=text?T("Проверьте распознанный текст.","Танылған мәтінді тексеріңіз."):T("Не удалось прочитать текст. Введите его вручную.","Мәтін оқылмады. Қолмен енгізіңіз.");}
        catch{message.textContent=T("Не удалось открыть изображение. Выберите PNG/JPEG до 8 МБ или введите текст.","Сурет ашылмады. 8 МБ дейінгі PNG/JPEG таңдаңыз немесе мәтінді енгізіңіз.");}
        finally {e.target.disabled=submit.disabled=false;e.target.value="";}
      };
    }
    if (page === "call") root.querySelector("main").insertAdjacentHTML("beforeend",
      button("report",T("Сообщить о звонке","Қоңырау туралы хабарлау"),"secondary"));
    if (page === "contacts") {
      if(account?.contact_limit && (data?.contacts||[]).filter(c=>c.state!=="CONTACT_REVOKED").length>=account.contact_limit){
        const invite=root.querySelector('[data-action="invite-confirm"]');if(invite){invite.disabled=true;invite.textContent=T("Достигнут лимит контактов","Контактілер саны шегіне жетті")+" · "+account.contact_limit;}
      }
      if (account?.telegram_bot) root.querySelector(".callout")?.remove();
      for (const [i,c] of (data?.contacts ?? []).entries()) {
        const saved = invitation?.[c.id];
        const card = root.querySelectorAll(".contact")[i];
        if(c.state==="CONTACT_VERIFIED" && (c.revoke_at || c.mute_at)){
          // The server applies the owner's removal or silencing only after 24 hours.
          card?.querySelector("[data-revoke]")?.remove();
          card?.insertAdjacentHTML("beforeend",'<p class="contact-pending">'+E(c.revoke_at
            ? T("Будет отключён ","Ажыратылады: ")+when(c.revoke_at)+T(". До этого близкий получает уведомления, мы уже сообщили ему об изменении.",". Оған дейін жақыныңызға хабарламалар келеді, біз оған өзгеріс туралы хабарладық.")
            : T("Уведомления выключатся ","Хабарламалар өшеді: ")+when(c.mute_at)+T(". Мы уже сообщили об этом близкому.",". Бұл туралы жақыныңызға хабарладық."))+'</p><button class="secondary" data-keep="'+E(c.id)+'">'+(c.revoke_at?T("Оставить близкого","Жақынды қалдыру"):T("Не выключать уведомления","Хабарламаларды өшірмеу"))+'</button>');
        }
        else if(c.state==="CONTACT_VERIFIED") card?.insertAdjacentHTML("beforeend",'<button class="secondary" data-pref="'+E(c.id)+'">'+(c.notifications_enabled?T("Выключить уведомления","Хабарламаларды өшіру"):T("Включить уведомления","Хабарламаларды қосу"))+'</button>');
        if (saved && c.state === "CONTACT_PENDING_CONSENT") {
          const el = root.querySelectorAll(".contact")[i];
          const active = Date.parse(saved.expires) > Date.now();
          el.insertAdjacentHTML("beforeend", `<p>${active ? T("Действует до","Жарамды мерзімі") + " " + when(saved.expires) : T("Приглашение истекло. Отзовите его и создайте новое.","Шақыру мерзімі өтті. Оны қайтарып алып, жаңасын жасаңыз.")}</p>`);
          if(active && !account?.telegram_bot)el.insertAdjacentHTML("beforeend",'<button class="secondary" data-copy-invite="'+E(c.id)+'">'+T("Скопировать код для тестового адаптера","Тест адаптері үшін кодты көшіру")+'</button>');
          if (active && account?.telegram_bot) el.insertAdjacentHTML("beforeend", `<button class="secondary" data-share="${E(c.id)}">${T("Поделиться приглашением","Шақыруды бөлісу")}</button>`);
        }
      }
    }
    if(page==="reportDetail" && data) {
      if (gateway.role==="client") root.querySelector("main").insertAdjacentHTML("beforeend",reportSignalView(data.id));
      if(data.transaction_id) root.querySelector("main").insertAdjacentHTML("beforeend",
        '<button class="linked-receipt" data-detail="'+E(data.transaction_id)+'"><span>'+T("Связанная квитанция","Байланысты түбіртек")+'</span><small>'+E(data.transaction_id)+'</small></button>');
      const log=reportHistory.map(e=>'<p>'+E(label(e.event))+' · '+when(e.created_at)+'</p>').join("");
      if (gateway.role==="client") root.querySelector("main").insertAdjacentHTML("beforeend",desk.resolution(callbackView)+desk.reportCallback(callbackView));
      root.querySelector("main").insertAdjacentHTML("beforeend",'<section class="paper"><h2>'+T("История обращения","Өтініш тарихы")+'</h2>'+log+'</section>'+
        requests.map(r=>'<section class="paper"><h3>'+E(r[lang==="ru"?"description_ru":"description_kk"])+'</h3>'+(r.answered?T("Ответ получен","Жауап алынды"):'<form class="form-stack" id="request-answer" data-id="'+E(r.id)+'"><label>'+T("Ответ для демо-SOC","Демо-SOC үшін жауап")+'<textarea name="body" minlength="10" maxlength="500" required></textarea></label><button>'+T("Отправить ответ","Жауапты жіберу")+'</button></form>')+'</section>').join(""));
    }
    if (page === "report" && !reportChoice && reportDraft) {
      const form = root.querySelector("#report-form");
      form.elements.category.value = reportDraft.category;
      form.elements.description.value = reportDraft.description;
      form.elements.consent.checked = reportDraft.consent;
    }
    if (page === "graph" && data && socMode()) socGraphControls();
    if (page === "graph" && data && !socMode()) {
      camera=graphCamera(root.querySelector(".graph"));
      const nodes = data.nodes ?? [], edges = data.edges ?? [];
      const controls = `<div class="inline-actions">${button("graph-zoom",T("Увеличить","Үлкейту"),"secondary")}${button("graph-fit",T("Вместить","Сыйғызу"),"secondary")}${button("graph-full",T("На весь экран","Толық экран"),"secondary")}</div>
        <p>${T("Зелёная линия — связь, отмеченная анализатором. Красные узлы требуют проверки.","Жасыл сызық — талдаушы жүйе белгілеген байланыс. Қызыл түйіндер тексеруді қажет етеді.")}</p>
        <label>${T("Выбрать связь","Байланысты таңдау")}<select id="edge-focus"><option value="">—</option>${edges.filter(e=>nodes.slice(0,30).some(n=>n.id===e.source)&&nodes.slice(0,30).some(n=>n.id===e.target)).map(e =>
          `<option value="${E(e.id)}">${E(nodes.find(n=>n.id===e.source)?.data.label)} → ${E(nodes.find(n=>n.id===e.target)?.data.label)}</option>`).join("")}</select></label><p id="edge-detail" aria-live="polite"></p>`;
      root.querySelector(".graph")?.insertAdjacentHTML("afterend",controls);
      const menu=root.querySelector("#edge-focus").parentElement;
      menu.insertAdjacentHTML("beforebegin",'<label>'+T("Выбрать узел","Түйінді таңдау")+'<select id="node-focus"><option value="">—</option>'+nodes.slice(0,30).map((n,i)=>'<option value="'+i+'">'+(i+1)+'. '+E(n.data.label)+'</option>').join("")+'</select></label><p id="node-detail" aria-live="polite"></p>');
      let selection=0;
      const sourceRows=async(node,recipient,position=0)=>{
        const target=root.querySelector("#graph-records"), ticket=++selection;
        target.replaceChildren();if(!node)return;
        target.textContent=T("Загружаем операции…","Операциялар жүктелуде…");
        try{
          if (graphAnchor && recipient && [node,recipient].includes(data.center)) {
            const q = new URLSearchParams({source:node, target:recipient});
            const evidence = await api("soc/transfers/"+graphAnchor+"/edge-receipts?"+q);
            if(ticket!==selection || !target.isConnected) return;
            target.innerHTML = '<h3>'+T("Зачисления за 24 часа до решения", "Шешімге дейінгі 24 сағатта түскен аударымдар")+'</h3>'+
              (evidence.items.map(tx=>'<button class="graph-record" data-detail="'+E(tx.transaction_id)+'"><strong>'+amount(tx.amount)+'</strong><span>'+E(when(tx.settled_at))+'</span></button>').join("") ||
              '<p>'+T("Зачислений в этом направлении нет.", "Осы бағытта түскен аударым жоқ.")+'</p>')+
              (evidence.has_more ? '<small>'+T("Показаны последние 12 операций.", "Соңғы 12 операция көрсетілді.")+'</small>' : "");
            return;
          }
          const q=new URLSearchParams({node,offset:String(position)});
          if(recipient)q.set("recipient",recipient);
          const batch=await gateway.request("/wallet/graph-operations?"+q);
          if(ticket!==selection||!target.isConnected)return;
          target.innerHTML='<h3>'+T("Операции в журнале","Журналдағы операциялар")+'</h3>'+
            (batch.items.map(tx=>'<button class="graph-record" data-detail="'+E(tx.transaction_id)+'"><strong>'+amount(tx.amount)+'</strong><span>'+E(status(tx.status))+' · '+E(when(tx.created_at))+'</span></button>').join("")||'<p>'+T("Для этой связи операций в журнале нет.","Бұл байланыс бойынша журналда операциялар жоқ.")+'</p>');
          for(const [show,next,text] of [[position>0,position-20,T("Назад","Артқа")],[batch.has_more,position+20,T("Далее","Әрі қарай")]]){
            if(show){const b=document.createElement("button");b.className="secondary";b.textContent=text;b.onclick=()=>sourceRows(node,recipient,next);target.append(b);}
          }
        }catch(e){if(ticket===selection && target.isConnected)target.textContent=errText(e.status);}
      };
      root.querySelector("#edge-detail").insertAdjacentHTML("afterend",'<section class="paper" id="graph-records" aria-live="polite"></section>');
      const selectNode=i=>{
        const n=nodes[i];
        void sourceRows(n?.id);
        camera.focus(root.querySelectorAll(".graph circle")[i]);
        root.querySelector("#node-focus").value=i;
        [...(root.querySelectorAll(".graph g"))].forEach((g,j)=>g.classList.toggle("focused-node",String(j)===String(i)));
        root.querySelector("#node-detail").textContent=n? n.data.label+' · '+T("Входящие / исходящие","Кіріс / шығыс")+' '+n.data.in_degree+' / '+n.data.out_degree:'';
      };
      root.querySelector("#node-focus").onchange=e=>selectNode(e.target.value);
      root.querySelectorAll(".graph g").forEach((g,i)=>g.onclick=()=>selectNode(i));
      root.querySelector("#edge-focus").onchange = e => {
        const edge = edges.find(v=>v.id===e.target.value);
        void sourceRows(edge?.data.edge_type==="transfer"?edge.source:null,edge?.target);
        for(const l of root.querySelectorAll(".graph line")) l.classList.toggle("selected-edge", l.dataset.edge===edge?.id);
        root.querySelector("#edge-detail").textContent = edge ? (edge.data.edge_type==="transfer" ? T("Переводы","Аударымдар") : T("Общее устройство","Ортақ құрылғы"))+" · "+edge.data.tx_count : "";
      };
    }
    if(page==="case" && gateway?.role==="admin" && caseEvidence?.message_signals?.length) {
      root.querySelector("main").insertAdjacentHTML("beforeend",'<section class="paper"><h2>'+T("Категории от клиента","Клиент жіберген санаттар")+
        '</h2><ul>'+caseEvidence.message_signals.filter(code=>hasOwn(signalText,code)).map(code=>'<li>'+E(T(...signalText[code]))+'</li>').join("")+'</ul></section>');
    }
  if(page==="case" && gateway?.role==="admin" && !socMode() && data?.id && caseTransaction && caseTransaction.transaction_id===caseEvidence?.transaction_id){
      const panel=document.createElement("section");
      panel.className="paper case-investigation";
      panel.innerHTML='<div><h2>'+T("Операция по делу","Іске қатысты операция")+'</h2><strong class="amount">'+amount(caseTransaction.amount)+'</strong><p>'+E(caseTransaction.recipient.display_name)+'</p>'+wallet.badge(caseTransaction.status)+'<p>'+E(moneyOutcome(caseTransaction.status))+'</p></div>'+
        caseEvidenceView(caseTransaction,T,E,when)+
        caseLedgerView(caseEvidence.recipient_ledger,T,E,when)+
        (caseNetwork?'<div>'+graphView(caseNetwork,true)+'<button class="secondary" data-graph="'+E(caseTransaction.recipient.id)+'">'+T("Исследовать связи","Байланыстарды зерттеу")+'</button></div>':"");
      root.querySelector("main .paper")?.after(panel);
    }
    if (page === "cases" && socMode()) {
      const field=root.querySelector("[data-case-search]");
      if(field)field.oninput=()=>{const q=field.value.trim().toLowerCase();for(const c of root.querySelectorAll(".sx-case"))c.hidden=!!q&&!c.dataset.search.includes(q);};
    }
    if (page === "case" && data && !socMode()) root.querySelector("main").insertAdjacentHTML("beforeend",
      `<section class="paper case-rail"><h2>${T("История дела","Іс тарихы")}</h2>${caseEvents.map(e => `<p>${E(e[lang === "ru" ? "description_ru" : "description_kk"])} · ${when(e.timestamp)} ${desk.outcomeLabel(e.reason)}</p>`).join("")}</section>` +
      (!["RESOLVED","CLOSED"].includes(data.state) ? `<form id="case-note" class="form-stack paper"><label>${T("Заметка аналитика","Талдаушы жазбасы")}<textarea name="note" required minlength="10" maxlength="500"></textarea></label><button>${T("Сохранить","Сақтау")}</button></form>` : "") +
      (caseEvidence?.transaction_id?'<button class="secondary" data-detail="'+E(caseEvidence.transaction_id)+'">'+T("Связанная операция","Байланысты операция")+'</button>':"") +
      (["owner_demo","guardian_timeout","guardian_signal","self_reported"].includes(data.source) && ["IN_REVIEW","ESCALATED"].includes(data.state)?button("case-information",T("Спросить, что требовал звонящий","Қоңырау шалушының талабын сұрау"),"secondary"):"") +
      (data.assignee!=="demo_analyst_a" && !["RESOLVED","CLOSED"].includes(data.state) ? button("case-assign",T("Назначить на себя","Өзіме тағайындау"),"secondary") : "")+desk.officerCallback(data,callbackView));
    if (page === "detail" && gateway?.role === "client" && evaluation) {
      root.querySelector(".paper")?.insertAdjacentHTML("afterbegin", `<small>${accountLabel()}</small>`);
      root.querySelector("main").insertAdjacentHTML("beforeend",
        (evaluation.context?.active_call || evaluation.status==="cooling_off" ? button("guard",T("Проверка после звонка","Қоңыраудан кейінгі тексеру"),"secondary") : "")+
        button("packet",T("Хронология и заявление","Хронология мен өтініш"),"secondary"));
      root.querySelector("main").insertAdjacentHTML("beforeend",button("report",T("Сообщить о мошенничестве","Алаяқтық туралы хабарлау"),"secondary"));
    }
  }
  if(page==="analytics")revealChartSelection(root);
  const locked = loading || (initializingAccount && page === "login");
  root.querySelector("main").setAttribute("aria-busy", String(locked));
  if (locked) {
    for (const field of root.querySelectorAll("main input, main select, main textarea, main button")) {
      field.disabled = true;
    }
  }

}
root.addEventListener("click", async (event) => {
  if (event.target.closest('a[href="tel:505"]') && identity.hasNativeDialer) {
    event.preventDefault();
    await perform(identity.openBankDialer);
    return;
  }
  const b = event.target.closest("button, input[data-quick-amount], input[data-key]");
  if (!b || loading) return;
  if (b.dataset.quickAmount && page === "transfer") {
    const field = b.form?.elements.namedItem("amount");
    if (field) {
      field.value = b.dataset.quickAmount;
      field.dispatchEvent(new Event("input", { bubbles: true }));
    }
    return;
  }
  if (b.dataset.key && page === "transfer") { pressAmountKey(b); return; }
  if(b.dataset.days){const value=Number(b.dataset.days);if(gateway.role==="admin")socDays=value;else walletDays=value;selectedDay=null;await open(page);return;}
  if(b.dataset.chartStep){stepChart(root,Number(b.dataset.chartStep));return;}
  if(b.dataset.chartDay){selectedDay=data.series.findIndex(v=>v.day===b.dataset.chartDay);render();root.querySelector('[data-chart-day="'+b.dataset.chartDay+'"]')?.focus({preventScroll:true});return;}
  if(b.hasAttribute("data-drill-status")||b.dataset.drillDay){ledgerFilter={...defaultLedger(),days:String(walletDays),status:b.dataset.drillStatus||"",day:b.dataset.drillDay||"",through:b.dataset.through||""};offset=0;await open("history");return;}
  if(b.dataset.payee){presetMode=false;draft={recipient_phone:b.dataset.payee,amount:"",context:{}};await open("transfer");return;}
  if(b.dataset.incoming){await open("incoming",b.dataset.incoming);return;}
  if (b.dataset.callId) { await open("guard",b.dataset.callId); return; }
  if (b.dataset.object) {
    const kind = b.dataset.object;
    await open(kind === "contact" ? "contacts" : kind === "report" ? "reportDetail" : "detail", b.dataset.objectId);
    if (kind === "contact") root.querySelector(`[data-revoke="${CSS.escape(b.dataset.objectId)}"]`)?.focus();
    return;
  }
  if(b.dataset.copyInvite){
    const saved=invitation?.[b.dataset.copyInvite];
    if(saved && Date.parse(saved.expires)>Date.now()){
      try {await navigator.clipboard.writeText(saved.token);b.textContent=T("Код скопирован","Код көшірілді");}
      catch {b.textContent=T("Копирование недоступно","Көшіру мүмкін емес");}
    }
    return;
  }
  if(b.dataset.pref){
    const c=data?.contacts?.find(v=>v.id===b.dataset.pref);
    if(c){await perform(()=>api("trusted-contacts/"+c.id+"/preferences","PATCH",{alias:c.alias,language:c.language,notifications_enabled:!c.notifications_enabled},newRequestId()));if(!error)await open("contacts");}
    return;
  }
  if (b.dataset.share) {
    const saved = invitation?.[b.dataset.share];
    if (account?.telegram_bot && saved && Date.parse(saved.expires) > Date.now())
      await perform(() => identity.shareInvite("https://t.me/" + account.telegram_bot + "?start=" + saved.token));
    return;
  }
  if (b.dataset.role) {
    chosenRole = b.dataset.role;
    render();
    return;
  }
  if (b.dataset.nav) {
    offset = 0;
    casePageCursor = null;
    if(b.dataset.nav==="history")ledgerFilter=defaultLedger();
    if (b.dataset.nav === "transfer") { presetMode = false; draft = null; }
    await open(b.dataset.nav);
    return;
  }
  if (b.dataset.detail) {
    await open("detail", b.dataset.detail);
    return;
  }
  if (b.dataset.caseCancel) {
    const verdict = callbackView?.resolution;
    if (page === "reportDetail" && gateway?.role === "client" && callbackView?.case_state === "CLOSED" &&
        verdict?.outcome === "confirmed_fraud" && verdict.operation?.status === "cooling_off" &&
        verdict.operation.transaction_id === b.dataset.caseCancel) {
      await open("confirmCancel", verdict.operation.transaction_id);
    }
    return;
  }
  if (b.dataset.graph) {
    const anchor = page === "detail" ? evaluation : page === "case" ? caseTransaction : null;
    graphAnchor = anchor?.recipient?.id === b.dataset.graph ? anchor.transaction_id : null;
    await open("graph", b.dataset.graph);
    return;
  }
  if (b.dataset.case) {
    await open("case", b.dataset.case);
    return;
  }
  if (b.hasAttribute("data-case-state") && socMode()) {caseFilter=b.dataset.caseState;caseOffset=0;await open("cases");return;}
  if (b.dataset.nodeIndex!==undefined) return;
  if (b.hasAttribute("data-filter")) {
    filter = b.dataset.filter;
    offset = 0;
    await open("home");
    return;
  }
  if (b.dataset.preset) {
    draft = copyDraftData(presetValues[b.dataset.preset]);
    render();
    return;
  }
  if (b.dataset.keep) {
    await perform(() => api(`trusted-contacts/${b.dataset.keep}/keep`, "POST", {}));
    if (!error) await open("contacts");
    return;
  }
  if (b.dataset.revoke) {
    const verified = data?.contacts?.find((c) => c.id === b.dataset.revoke)?.state === "CONTACT_VERIFIED";
    if (confirm(verified
      ? T("Близкий будет отключён через 24 часа. Мы сразу сообщим ему об этом, а до отключения он продолжит получать уведомления. Отключить?", "Жақыныңыз 24 сағаттан кейін ажыратылады. Біз оған бірден хабарлаймыз, ал оған дейін хабарламалар келе береді. Ажырату керек пе?")
      : T("Отозвать это согласие?", "Осы келісім қайтарылсын ба?"))) {
      await perform(() =>
        api(`trusted-contacts/${b.dataset.revoke}`, "DELETE"),
      );
      if (!error) await open("contacts");
    }
    return;
  }
  if ((b.dataset.approve || b.dataset.reject) && page === "approvals" && gateway?.role === "admin") {
    const id = b.dataset.approve || b.dataset.reject;
    const verb = b.dataset.approve ? "approve" : "reject";
    if (verb === "reject" && !window.confirm(T("Отклонить предложение? Получатель не попадёт в стоп-лист.", "Ұсыныс қабылданбасын ба? Алушы тоқтату тізіміне кірмейді."))) return;
    await perform(() => api(`soc/approvals/${id}/${verb}`, "POST", {}));
    const problem = error;
    await open("approvals");
    if (problem && !error) { error = problem; render(); }
    return;
  }
  if (b.dataset.ack) {
    await perform(() =>
      api(
        `integrations/guardian/reports/${b.dataset.ack}/acknowledge`,
        "POST",
        {},
      ),
    );
    if (!error) await open("reports");
    return;
  }
  if (b.dataset.openCase) {
    const reportId=b.dataset.openCase;
    const lookup=async()=> {
      const list=await gateway.request("/wallet/cases?report_id="+encodeURIComponent(reportId));
      return list.items.find(row=>row.report_id===reportId);
    };
    let target;
    await perform(async () => {
      if(product)target=await lookup();
      if(target)return;
      try {
        target=await api("integrations/guardian/soc/cases","POST",{report_id:reportId},newRequestId());
      } catch(failure) {
        if(!product || failure.status!==409)throw failure;
        target=await lookup();
        if(!target)throw failure;
      }
    });
    if(target)await open("case",target.id);
    return;
  }
  if (b.dataset.sample) {
    sampleId = b.dataset.sample;
    render();
    return;
  }
  const act = b.dataset.action;
  if (act === "approvals") { await open("approvals"); return; }
  if (act === "rules" || act === "pin") { await open(act); window.scrollTo(0,0); return; }
  if ((act === "credit-lock-on" || act === "credit-lock-off") && page === "rules" && gateway?.role === "client") {
    await perform(async()=>{data={...data,lock:await gateway.request("/protection/credit-lock","POST",{action:act==="credit-lock-on"?"enable":"disable"})};});
    return;
  }
  if (act === "mule") { await open("mule"); window.scrollTo(0,0); return; }
  if (act === "mule-back") { mule={...mule,step:1}; render(); window.scrollTo(0,0); return; }
  if (act === "mule-freeze" && page==="mule" && mule.selected.length) {
    mule.requestId ||= newRequestId();
    await perform(async()=>{
      const receipt=await gateway.request("/wallet/mule-report","POST",muleBody(mule),mule.requestId);
      mule={...mule,step:3,receipt};
    });
    window.scrollTo(0,0);
    return;
  }
  if (act === "mule-copy" && mule.receipt?.code) {
    try { await navigator.clipboard.writeText(mule.receipt.code); b.textContent=T("Код скопирован","Код көшірілді"); }
    catch { b.textContent=mule.receipt.code; }
    return;
  }
  if (act === "cash-open") { await open("cash"); return; }
  if (page === "cash" && ["cash-confirm","cash-cancel"].includes(act) && data?.id) {
    const action = act === "cash-confirm" ? "confirm" : "cancel";
    await perform(async () => { data = await gateway.request("/wallet/cash/"+data.id+"/"+action, "POST"); });
    return;
  }
  if(act==="brand-reports" && gateway.role==="admin"){await open("brandReports");return;}
  if (act === "jury-interview" && juryWallet && gateway.role==="admin") {
    const transfer=page==="case"?caseTransaction?.transaction_id:evaluation?.transaction_id;
    if (!transfer) return;
    await perform(async()=>{
      const issue=await gateway.request("/wallet/participant-statements/"+transfer+"/jury-invite","POST",{});
      const url=new URL(issue.routing ? "/jury/interview/counterparty.html" : "/wallet/counterparty.html",location.origin);
      url.hash=issue.routing ? issue.routing+"."+issue.fragment : issue.fragment;
      interviewHref=url.href;
    });return;
  }
  if (act?.startsWith("statement-") && participantView && gateway.role === "client") {
    const answer=act.slice("statement-".length);
    await perform(async()=>{participantView=await gateway.request("/wallet/participant-statements/"+lastRead.id,"POST",{answer});}); return;
  }
  if (act==="callbacks" && gateway?.role==="client") { await open("callbacks"); return; }
  if (b.dataset.staff && page==="staff" && gateway?.role==="platform_admin") {
    const staff=data?.items?.find(s=>s.subject===b.dataset.staff);
    if(!staff || !confirm((staff.enabled ? T("Приостановить доступ? Текущие сеансы сотрудника завершатся.","Рұқсат тоқтатылсын ба? Қызметкердің ағымдағы сеанстары аяқталады.") :
      T("Восстановить доступ сотрудника?","Қызметкердің рұқсаты қалпына келтірілсін бе?"))+" · "+staff.login)) return;
    await perform(async()=>{
      await gateway.request("/admin/staff/"+encodeURIComponent(staff.subject),"PATCH",{enabled:!staff.enabled,expected_version:staff.version});
      data=await gateway.request("/admin/staff");
    });
    return;
  }
  if (act==="customer-callback" && page==="reportDetail" && gateway?.role==="client" && callbackView?.case_id) {
    const reportId=data.id;
    await perform(async()=>{callbackView={...callbackView,callback:await submitCallback("/reports/"+reportId+"/callback",{})};});
    return;
  }
  if (act==="officer-callback" && page==="case" && gateway?.role==="admin" && data?.assignee==="demo_analyst_a") {
    const c=data;
    await perform(async()=>{callbackView={callback:await submitCallback("/cases/"+c.id+"/callback",{expected_version:c.version})};});
    if (!error) await open("case",c.id,false);
    return;
  }
  if (b.dataset.callbackId && gateway?.role==="client" && ["accepted","declined"].includes(b.dataset.answer)) {
    const id=b.dataset.callbackId;
    const rows=page==="callbacks" ? data?.items : page==="reportDetail" ? [callbackView?.callback] : [];
    if (!rows?.some(r=>r?.id===id && r.status==="requested")) return;
    await perform(async()=>{
      const result=await submitCallback("/callbacks/"+id+"/answer",{answer:b.dataset.answer});
      if (page==="callbacks") data={...data,items:data.items.map(r=>r.id===result.id?result:r)};
      else callbackView={...callbackView,callback:result};
    });
    return;
  }
  if (product && ["family","guard","packet"].includes(act)) { await open(act); return; }
  if (act === "call-transfer") { presetMode=false; draft={context:{active_call:true}}; await open("transfer"); return; }
  if (act === "family-on" || act === "family-off") {
    await perform(async()=>{data={...data,...await gateway.request("/protection/family","POST",{action:act==="family-on"?"enable":"disable"})};}); return;
  }
  if ((act === "second-on" || act === "second-off") && page === "family" && gateway?.role === "client") {
    const contact = data?.second?.contact_id || root.querySelector('[name="approval-contact"]')?.value;
    const body = act === "second-on" ? {action:"enable",contact_id:contact} : {action:"disable"};
    await perform(async()=>{
      data = {...data, second:await gateway.request("/protection/second-confirmation","POST",body)};
    });
    return;
  }
  if (act === "guard-refresh") { await open("guard"); return; }
  if (["call-end","choice","pressure","notify-family"].includes(act)) {
    const path=act==="call-end"?"end":act==="notify-family"?"notify":"answer";
    await perform(async()=>{guardReceived=Date.now();data=await gateway.request("/protection/"+selectedId+"/"+path,"POST",
      path==="answer"?{answer:act==="choice"?"my_choice":"pressure"}:{});}); return;
  }
  if (act==="print-packet" && data) {await perform(()=>identity.printPacket(packetContent(data,T,when,status)));return;}
  if(act==="reload-screen" && lastRead){await open(lastRead.page,lastRead.id,false);return;}
  if (act==="retry-summary") {
    await perform(async()=>{summary=await gateway.request("/wallet/analytics?days=7");});
    return;
  }
  if(act==="retry-home"){await open("home",null,false);return;}
  if(act==="mask-balance"){const key="qadam.mask."+ownerScope;putLocal(key,getLocal(key,"0")==="1"?"0":"1");render();return;}
  if(act==="projector" && gateway.role==="admin"){projector=!projector;render();return;}
  // The model-ranked queue (GET /soc/feed?order=risk): the riskiest transfer first, for the jury.
  if(act==="feed-order" && gateway.role==="admin"){feedOrder=feedOrder==="risk"?"recent":"risk";offset=0;await open("home");return;}
  if(act==="sim-reset" && page==="socAnalytics"){simHold=CURRENT_HOLD;simBlock=CURRENT_BLOCK;await rerunSimulation();return;}
  if(act==="sim-print" && page==="socAnalytics"){await perform(()=>printSimulation());return;}
  if(act==="open-guardian"){if(account?.guardian_username)await perform(()=>identity.openGuardian(account.guardian_username));else await open("safety");return;}
  if(act==="clear-period"){ledgerFilter=defaultLedger();offset=0;await open("history");return;}
  if(act==="analytics"||act==="history"||act==="socAnalytics"){offset=0;if(act==="history")ledgerFilter=defaultLedger();await open(act);return;}
  if(act==="case-prev"||act==="case-next"){caseOffset=Math.max(0,caseOffset+(act==="case-prev"?-20:20));await open("cases");return;}
  if (act === "first-action-filter") {
    awaitingFirstAction = !awaitingFirstAction;
    caseOffset = 0;
    await open("cases");
    return;
  }
  if (act === "show-password") {
    const field = root.querySelector('[name=password]');
    const reveal = field.type === "password";
    field.type = reveal ? "text" : "password";
    b.setAttribute("aria-pressed",String(reveal));
    b.textContent = reveal ? T("Скрыть","Жасыру") : T("Показать","Көрсету");
    return;
  }
  if (act === "request-review" && gateway?.role === "client" && evaluation?.status === "cooling_off") {
    const g=gateway, id=evaluation.transaction_id;
    let reportId;
    await perform(async()=>{reportId=(await g.request("/protection/"+id+"/review","POST",{})).report_id;});
    if(reportId && gateway===g && selectedId===id) await open("reportDetail", reportId);
    return;
  }
  if (act === "report") {
    const requested = page === "detail" ? selectedId : null;
    selectReport(requested);
    reportChoice = product && drafts.last && drafts.last !== reportKey(requested) && !!drafts.byOperation[drafts.last];
  }
  if (act === "report-current" || act === "report-previous") {
    selectReport(act === "report-previous" ? drafts.byOperation[drafts.last]?.transaction_id : reportTx);
    render(); return;
  }
  if (act === "private-check") {
    privateMatches=messageMatches(root.querySelector("#scan-form textarea").value);
    signalChoices=privateMatches.map(item=>item.code);
    scanText=""; scanResult=null; error=""; render(); return;
  }
  if (act === "clear-scan") { scanText=""; scanResult=null; privateMatches=null; signalChoices=[]; sharedScan=null; error=""; render(); return; }
  if (act === "edit-transfer") { await back(); return; }
  if (act === "presets") { presetMode = true; render(); return; }
  if (
    [
      "home",
      "history",
      "inbox",
      "safety",
      "scan",
      "report",
      "reports",
      "contacts",
      "system",
      "cases",
      "gateway",
      "call",
      "settings",
      "timeline",
      "enrichment",
      "notifications",
    ].includes(act)
  ) {
    await open(act);
    return;
  }
  if (act === "theme") { toggleTheme(); render(); return; }
  if (act === "language") {
    const transferForm = root.querySelector("#transfer-form");
    if (page === "transfer" && transferForm) draft = readTransferDraft(new FormData(transferForm));
    lang = lang === "ru" ? "kk" : "ru";
    putLocal("qadam.language", lang);
    if(error && failureState)error=failureText(failureState);
    render();
    return;
  }
  if (act === "back" && page === "sample") {
    if (sampleId) sampleId = null;
    else page = "login";
    render();
    return;
  }
  if (act === "graph-shrink") { camera?.shrink(); return; }
  if (act === "graph-fit" || act === "graph-zoom") {
    if (act === "graph-fit") camera?.fit(); else camera?.enlarge(); return;
  }
  if (act === "graph-full") { const el=root.querySelector(".graph"); if (el?.requestFullscreen) await el.requestFullscreen().catch(()=>{}); return; }
  if (act === "back" && product) {await back();return;}
  if (act === "back") {
    if (page === "login") location.assign("index.html");
    else
      await open(
        page === "detail" || page === "settings" || page === "home"
          ? "home"
          : page === "questionnaire" || page === "confirmCancel"
            ? "detail"
            : "home",
      );
    return;
  }
  if (act === "web-client") { await openExternal(PUBLIC_DEMO); return; }
  if (act === "offline") {
    if (product) { location.assign("index.html?offline=1"); return; }
    if (chosenRole === "admin") {
      page = "sample";
      sampleId = null;
      render();
    } else location.assign("index.html?offline=1");
    return;
  }
  if (act === "restore-access") { await restoreSession(); return; }
  if (act === "remember-settings") {
    if (!window.confirm(T("Войти заново и изменить сохранение входа?", "Қайта кіріп, кіруді сақтау параметрін өзгерту керек пе?"))) return;
    rememberLogin = !gateway.remember;
  }
  if (act === "logout" || act === "remember-settings") {
    await perform(async () => {
      try { await gateway.logout(); } finally {
        if (product) await identity.write("session", null);
        clearVisible();
      }
      data = null;
      evaluation = null;
      page = "login";
    });
    if (!gateway?.token) {
      page = "login";
      render();
    }
    return;
  }
  if (act === "refresh") {
    await open(page);
    return;
  }
  if (act === "refresh-detail") {
    await open("detail", selectedId);
    return;
  }
  if (act === "receipt") {
    await open("receipt", selectedId);
    return;
  }
  if (act === "transfer" || act === "new-recipient") {
    presetMode = false; draft = product ? null : copyDraftData(presetValues.normal);
    await open("transfer");
    return;
  }
  if (act === "next" || act === "prev") {
    offset = Math.max(0, offset + (act === "next" ? 20 : -20));
    await open(page);
    return;
  }
  if (act === "cases-more") {
    casePageCursor = data.next_cursor;
    await open("cases");
    return;
  }
  if (act === "timeline-more") {
    const cursor = data.next_cursor;
    await perform(async () => {
      data = await api(
        `integrations/soc/transactions/${selectedId}/timeline?cursor=${encodeURIComponent(cursor)}`,
      );
    });
    return;
  }
  if (act?.startsWith("dispute-") && ["incoming","detail"].includes(page) && dispute?.statement) {
    const id = dispute.statement.original_id, base = "/wallet/disputes/"+id;
    await perform(async () => {
      if (act === "dispute-certificate") {
        certificate = await gateway.request(base+"/statement");
        certificateCheck = null;
        const href = URL.createObjectURL(new Blob([JSON.stringify(certificate,null,2)],{type:"application/json"}));
        const link = document.createElement("a");
        link.href=href; link.download="Saq-Bol-"+id+".json"; link.click();
        setTimeout(()=>URL.revokeObjectURL(href),1000);
      } else if (act === "dispute-verify" && certificate) {
        certificateCheck = await gateway.request(base+"/verify","POST",certificate);
      } else if (["dispute-clear","dispute-uphold"].includes(act) && gateway.role === "admin") {
        dispute = await gateway.request(base+"/review","POST",{decision:act==="dispute-clear"?"clear":"uphold",stage:dispute.stage,confirmed:true});
        certificateCheck = null;
      } else if (["dispute-report","dispute-appeal"].includes(act) && gateway.role === "client") {
        dispute=await gateway.request(base+"/report","POST",{action:act==="dispute-report"?"report_redirect":"appeal",confirmed:true});
        participantView=await gateway.request("/wallet/participant-statements/"+id);
        account=await gateway.request("/account"); certificateCheck=null;
      }
    });
    return;
  }
  if (act === "query-partner-signal" && page === "case" && gateway?.role === "admin") {
    const id = data.id;
    await perform(async () => {
      try {
        partnerSignal = {id, caseVersion:data.version, ...await gateway.request("/wallet/cases/"+id+"/partner-signal")};
      } catch (failure) {
        if (failure.status !== 404) throw failure;
        partnerSignal = {id, caseVersion:data.version, state:"unlinked"};
      }
    });
    return;
  }
  if (act === "enroll-transfer-key" && page === "safety" && account?.supports_transfer_key && !account.transfer_key_enrolled) {
    await perform(async () => {
      await verifyWithDevice(gateway, null);
      account = await gateway.request("/account");
    });
    return;
  }
  if (act === "decoy-ok") {
    decoyReveal = null;
    account = await gateway.request("/account").catch(() => account);
    await open(page === "detail" ? "history" : page);
    return;
  }
  if (act === "submit-transfer") {
    if (pending || !draft || (draft.payee && !canConfirmPayee(data))) return;
    if (needsCallAnswer(draft, data, account?.supports_call_question) && !draft.callAnswer) return;
    // Read before the screen re-renders; the PIN is held only until the request is sent.
    const pin = draft.pinNeeded ? root.querySelector("#confirm-pin")?.value ?? "" : "";
    if (draft.pinNeeded && !validPin(pin)) {
      failureState = {status:422, code:"pin_required"}; error = failureText(failureState); render(); return;
    }
    const context = {...submissionContext(draft, account?.supports_call_question), ...await deviceSignals()};
    const terms = {recipient_phone: draft.recipient_phone, amount: draft.amount, context, currency:"KZT"};
    await perform(async () => {
      const { request_id: id } = await gateway.request("/requests", "POST", {});
      const payment = {...terms, request_id:id};
      if (account?.transfer_key_enrolled) await verifyWithDevice(gateway, payment);
      await savePending(id);
      mutationOutcome = true;
      let value;
      try {
        value = await api("transfers/evaluate", "POST", pin ? {...payment, pin} : payment);
      } catch (failure) {
        if (failure.code?.startsWith("pin_")) draft.pinNeeded = true;
        if (failure.status === 428 || failure.code === "disputed_amount_reserved" || failure.code?.startsWith("pin_")) {
          mutationOutcome = false;
          await savePending("");
          account = await gateway.request("/account");
        }
        throw failure;
      }
      accept(value);
      if (account?.transfer_key_enrolled) {
        deviceReceipt = null;
        const proof = await gateway.request("/protection/transfer-key/receipts/"+value.transaction_id).catch(() => null);
        if (proof) deviceReceipt = {id:value.transaction_id, ...proof};
      }
      await savePending("");
      page = "detail"; backStack=[];
      const guarded=product && context.active_call && value.status==="cooling_off";
      draft = null;
      if (product && value.status==="cooling_off") {
        try { data=await gateway.request("/protection/"+selectedId+"/check"); if(guarded)page="guard"; }
        catch (failure) { if(failure.status!==404) throw failure; }
      }
    });
    return;
  }
  if (act === "recover") {
    await perform(async () => {
      accept(await api(`transfers/${pending}`));
      await savePending("");
      page = "detail";
    });
    return;
  }
  if (act === "abandon") {
    if (!pending) return;
    await perform(async () => {
      const result = await api(
        `transfers/requests/${pending}/abandon`,
        "POST",
        {},
      );
      if (result.evaluation) {
        accept(result.evaluation);
        page = "detail";
      } else page = "home";
      await savePending("");
    });
    if (!error && page === "home") await open("home");
    return;
  }
  if (act === "questionnaire") {
    if (evaluation?.status !== "cooling_off" || gateway?.role !== "client") return;
    const saved = savedAnswers(evaluation);
    answers = {...saved};
    step = saved ? questions.length : 0;
    editingQuestion = false;
    page = "questionnaire";
    render();
    return;
  }
  if (act === "edit-answer" && page === "questionnaire") {
    const index = Number(b.dataset.index);
    if (!Number.isInteger(index) || index < 0 || index >= questions.length) return;
    editingQuestion = true;
    step = index;
    render();
    return;
  }
  if (act === "answer-yes" || act === "answer-no") {
    if (step < questions.length) {
      answers[questions[step][0]] = act === "answer-yes";
      step = editingQuestion ? questions.length : step + 1;
      editingQuestion = false;
      render();
    }
    return;
  }
  if (act === "submit-answers" || act === "release-transfer") {
    if (page !== "questionnaire" || gateway?.role !== "client" || evaluation?.transaction_id !== selectedId ||
        !questions.every(([key]) => typeof answers[key] === "boolean") ||
        (act === "release-transfer" && !readyToConfirm(evaluation))) return;
    await perform(async () => {
      accept(
        await api(`transfers/${selectedId}/resolve-cooling`, "POST", {
          answers,
          save_only: act === "submit-answers",
        }),
      );
      page = "detail";
      answers = {};
      step = 0;
    });
    if(product && !error)await open("detail",selectedId,false);
    return;
  }
  if (act === "postpone-transfer") {
    const id = selectedId;
    if (gateway?.role !== "client" || !id || id !== evaluation?.transaction_id || evaluation.status !== "cooling_off") return;
    await perform(async () => {
      const updated = await api(`transfers/${id}/postpone`, "POST", {});
      if (updated.transaction_id !== id) throw new Error("transaction_mismatch");
      accept(updated);
    });
    return;
  }
  if (act === "cancel-confirm") {
    await open("confirmCancel", selectedId);
    return;
  }
  if (act === "cancel-transfer") {
    const id = b.dataset.transaction;
    if (page !== "confirmCancel" || gateway?.role !== "client" || !id ||
        id !== selectedId || id !== evaluation?.transaction_id || evaluation.status !== "cooling_off") return;
    await perform(async () => {
      let updated;
      try {
        updated = await api(`transfers/${id}/cancel`, "POST", {});
      } catch (failure) {
        if (failure.status !== 409 && failure.status !== 0 && !(failure.status >= 500)) throw failure;
        evaluation = null;
        updated = await api(`transfers/${id}`);
        if (updated.transaction_id === id && updated.status === "cooling_off") {
          accept(updated);
          throw failure;
        }
      }
      if (updated.transaction_id !== id) throw new Error("transaction_mismatch");
      accept(updated);
      page = "detail";
    });
    return;
  }
  if (act === "check-call") {
    data = null;
    await perform(async () => {
      data = await api("call-check", "POST", {});
    });
    return;
  }
  if (act === "invite-confirm") {
    page = "invite";
    render();
    return;
  }
  if (act === "create-invite") {
    await perform(async () => {
      const created = await api("trusted-contacts", "POST", {
        owner_consent: true,
        language: lang,
      });
      invitation = {...invitation, [created.contact.id]: {token: created.invitation_token, expires: created.expires_at}};
      if (product) await identity.write("invite." + ownerScope, invitation);
    });
    if (!error) await open("contacts");
    return;
  }
  if (["case-review","case-assign","case-information"].includes(act)) {
    const current = data;
    await perform(async () => {
      data = await api(
        `integrations/guardian/soc/cases/${current.id}/actions`,
        "POST",
        {
          ...(act==="case-information"?{action:"request_information",question:"caller_request"}:act === "case-assign" ? {action:"assign",assignee:"demo_analyst_a"} : {
          action: "transition",
          expected_version: current.version,
          state: "IN_REVIEW",
          reason: "review_started"}),
          expected_version: current.version,
        },
        newRequestId(),
      );
    });
    if(!error)await open("case",current.id,false);
    return;
  }
});
root.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (loading) return;
  const form = event.target,
    fields = new FormData(form);
  if (form.id === "pin-form") {
    const {body, error: problem} = pinSetup(String(fields.get("pin")), String(fields.get("pin_again")), String(fields.get("duress_pin")));
    if (!body) { data = {configured: data?.configured, error: problem}; render(); return; }
    await perform(async()=>{data={...await gateway.request("/protection/pin","PUT",body),saved:true};});
    return;
  }
  if (form.id === "rules-form") {
    const body = ruleChanges(data.rules, fields.get("limit"), fields.get("night") !== null);
    if (body === undefined) { data={...data,error:true}; render(); return; }
    if (!Object.keys(body).length) return;
    await perform(async()=>{data={...data,error:false,rules:await gateway.request("/protection/rules","POST",body)};});
    return;
  }
  if (form.id === "mule-form") { mule={...mule,step:2}; render(); window.scrollTo(0,0); return; }
  if (form.id === "personal-login") {
    if(initializingAccount)return;
    loginName=String(fields.get("login")).trim();
    initializingAccount=true;
    try {
      let result;
      await perform(async () => {
        rememberLogin=fields.has("remember");
        restoreFailed=false;
        result=await identity.signIn(String(fields.get("login")).trim(),String(fields.get("password")),rememberLogin);
      });
      if(result)await loadOwner(result.gateway,result.subject);
    } finally {initializingAccount=false;render();}
    return;
  }
  if(form.id==="ledger-filter"){ledgerFilter={...ledgerFilter,q:String(fields.get("q")||"").trim(),status:String(fields.get("status")||""),direction:String(fields.get("direction")||"")};offset=0;await open("history");return;}
  if(form.id==="case-filter"){caseFilter=String(fields.get("state")||"");caseOffset=0;await open("cases");return;}
  if(form.id==="request-answer"){const id=data.id;await perform(()=>api("integrations/guardian/reports/"+id+"/information-requests/"+form.dataset.id,"POST",{body:String(fields.get("body")),confirmed_demo_submission:true},newRequestId()));if(!error)await open("reportDetail",id);return;}
  if (form.id === "login-form") {
    const origin = gatewayOrigin(String(fields.get("origin") ?? ""));
    if (!origin) {
      error = T(
        "Для USB укажи 127.0.0.1:18001, для эмулятора — 10.0.2.2:18001. По Wi-Fi нужен HTTPS.",
        "USB үшін 127.0.0.1:18001, эмулятор үшін 10.0.2.2:18001 енгіз. Wi-Fi желісінде HTTPS қажет.",
      );
      render();
      return;
    }
    const code = String(fields.get("code"));
    form.querySelector('[name="code"]').value = "";
    loginOrigin = origin;
    await perform(async () => {
      const candidate = new Gateway(origin);
      await candidate.login(code);
      if (candidate.role !== chosenRole) {
        await candidate.logout();
        throw { status: 403 };
      }
      gateway = candidate;
      ownerScope = await identity.scopeKey(origin, candidate.role);
      pending = getLocal(pendingKey(), "");
      putLocal("qadam.gateway", origin);
      page = "home";
      offset = 0;
    });
    if (gateway?.token) await open("home");
    return;
  }
  if (form.id === "cash-window-form" && page === "cash") {
    const id = form.dataset.operation || (form.dataset.operation = uuidForCash());
    await perform(async () => {
      data = await gateway.request("/wallet/cash","POST",{id,amount_kzt:Number(fields.get("cashAmount")),caller_requested_cash:fields.get("cashCall")==="yes"});
    }); return;
  }
  if(form.id==="brand-report-form" && gateway.role==="admin") {
    await perform(async()=>{data=await gateway.request("/wallet/brand-reports","POST",{indicator:fields.get("indicator"),basis:fields.get("basis")});});
    return;
  }
  if (form.id === "transfer-form") {
    draft = readTransferDraft(fields);
    draft.recipient_phone = phoneNumber(draft.recipient_phone);
    if (draft.payee) draft.payee.expectedName = draft.payee.expectedName.trim();
    await open("review");
    return;
  }
  if (form.id === "stop-propose" && page === "graph" && gateway?.role === "admin") {
    const recipient = form.dataset.recipient;
    await perform(() => api("soc/stoplist/propose", "POST", {recipient_id: recipient, note: String(fields.get("note") || "").trim()}));
    if (!error) await open("approvals");
    return;
  }
  if (form.id === "case-note") {
    const id = data.id;
    await perform(() => api("integrations/guardian/soc/cases/"+id+"/actions","POST",{action:"note",body:fields.get("note"),expected_version:data.version},newRequestId()));
    if (!error) await open("case",id);
    return;
  }
  if (form.id === "case-close" && page === "case" && gateway?.role === "admin") {
    const current = data;
    const reason = String(fields.get("outcome") ?? "");
    if (!desk.outcomeLabel(reason)) return;
    await perform(() => api("integrations/guardian/soc/cases/"+current.id+"/actions","POST",{
      action:"transition", state:"CLOSED", reason, expected_version:current.version,
    },newRequestId()));
    if (!error) await open("case",current.id,false);
    return;
  }
  if (form.id === "search-form") {
    query = String(fields.get("q") ?? "");
    offset = 0;
    await open("home");
    return;
  }
  if (form.id === "private-scan" && page==="reportDetail") {
    privateMatches=messageMatches(String(fields.get("text")));
    signalChoices=privateMatches.map(item=>item.code); render(); return;
  }
  if (form.id==="attach-message-signal" && page==="reportDetail" && gateway?.role==="client") {
    const id=data.id, code=String(fields.get("category")), g=gateway;
    if(!fields.has("consent") || !signalChoices.includes(code))return;
    await perform(async()=>{
      const saved=await g.api("integrations/guardian/reports/"+id+"/message-signal","POST",{category:code,consent:true});
      if(gateway===g && page==="reportDetail" && data?.id===id && saved.report_id===id && saved.category===code){
        attachedTo=id; privateMatches=null; signalChoices=[];
      }
    }); return;
  }
  if (form.id === "scan-form") {
    const text = scanText = String(fields.get("text"));
    scanResult=null;
    await perform(async () => {
      scanResult = await api("integrations/guardian/scam-check", "POST", {
        text,
        language: lang,
      });
    });
    return;
  }
  if (form.id === "report-form") {
    const body = {
      ...(reportTx ? {transaction_id:reportTx} : {}),
      category: String(fields.get("category")),
      description: String(fields.get("description")),
      confirmed_demo_submission: true,
    };
    const key = reportDraft?.key || newRequestId();
    reportDraft = {...body, consent: fields.has("consent"), key};
    await perform(async () => {
      if (product) { drafts.byOperation[reportKey(reportTx)]=reportDraft; drafts.last=reportKey(reportTx); await persistDrafts(); }
      const receipt = await api("integrations/guardian/reports", "POST", body, key);
      if (product) { delete drafts.byOperation[reportKey(reportTx)]; drafts.last=null; await persistDrafts(); }
      reportDraft = null; reportTx = null; selectedId = receipt.id;
    });
    if (!error) await open(product ? "reportDetail" : "reports", selectedId);
    return;
  }
  if (form.id === "gateway-form") {
    await perform(async () => {
      data = await api(
        "external-checks",
        "POST",
        { identifier: String(fields.get("identifier")) },
        newRequestId(),
      );
    });
    return;
  }
});
installBackHandler(() => {
  if (loading) return true;
  if (product && page === "login") return false;
  if (page === "login") {
    location.assign("index.html");
    return true;
  }
  if (page !== "home") {
    if(product)void back();else void open("home",null,false);
    return true;
  }
  return false;
}).catch(() => {});
setInterval(() => {
  if (page==="guard" && data?.state==="waiting" && !loading && !document.hidden &&
      Date.now()-guardReceived >= Date.parse(data.ready_at)-Date.parse(data.server_time) && guardRefreshed!==data.ready_at) {
    guardRefreshed=data.ready_at; void open("guard"); return;
  }
  const timer = document.querySelector("#countdown");
  if (timer) {
    timer.textContent = timerText();
    paintPauseRing();
    if (timer.textContent === "00:00" && !loading) {
      if (page === "questionnaire" && step === questions.length && timer.dataset.expired === "false") render();
      if (product && page === "detail" && expiryChecked !== selectedId) {
        expiryChecked = selectedId; void open("detail",selectedId,false);
      }
    }
  }
}, 1000);
render();

async function restoreSession() {
  initializingAccount=true;
  restoreFailed=false;
  render();
  return identity.initialize(loadOwner, e => {
  restoreFailed=e.status!==401 && e.status!==403;
  error = e.status === 499 ? T("Вход отменён.","Кіру тоқтатылды.") : e.status === 401 ?
    T("Войдите снова, чтобы продолжить.","Жалғастыру үшін қайта кіріңіз.") : T("Сервис входа недоступен. Попробуйте позже.","Кіру қызметі қолжетімсіз. Кейінірек қайталаңыз.");
  render();
}).catch(() => { error = T("Защищённое хранилище недоступно.","Қорғалған қойма қолжетімсіз."); render(); }).finally(() => { initializingAccount=false;render(); });

}
if (product) void restoreSession();
// Share target: text, links and screenshots shared to Saq Bol open the message check.
async function deliverShared() {
  const item = sharedItem;
  if (!item || gateway?.role !== "client" || !gateway?.token) { if (item) render(); return; }
  sharedItem = null;
  await open("scan");
  sharedScan = {status:"", text:""};
  let text = "";
  if (item.kind === "image") {
    sharedScan.status = T("Читаем текст со скриншота на телефоне…","Скриншот мәтіні телефонда оқылуда…");
    render();
    try { text = await readScreenshot(item.file); }
    catch { text = ""; }
    if (!text) { sharedScan.status = T("Не удалось прочитать текст. Вставьте его вручную.","Мәтін оқылмады. Оны қолмен енгізіңіз."); render(); return; }
  } else text = item.text;
  scanText = text.slice(0, 2000);
  sharedScan = {text:scanText, status:item.kind==="image"
    ? T("Текст прочитан на телефоне. Скриншот никуда не отправлялся.","Мәтін телефонда оқылды. Скриншот ешқайда жіберілмеді.")
    : T("Сообщение получено через «Поделиться».","Хабарлама «Бөлісу» арқылы алынды.")};
  privateMatches = messageMatches(scanText);
  signalChoices = privateMatches.map(item => item.code);
  scanResult = null;
  if (page !== "scan") return;
  await perform(async () => {
    scanResult = await api("integrations/guardian/scam-check", "POST", { text: scanText, language: lang });
  });
}
function receiveShared(item) {
  if (!item) return;
  sharedItem = item;
  void deliverShared();
}
onShared(receiveShared);
void takeShared().then(receiveShared);
root.addEventListener("change", event => {
  if (page === "socAnalytics" && event.target.matches("[data-sim-range]")) {
    const next=clampThresholds(root.querySelector('[name="sim-hold"]')?.value,root.querySelector('[name="sim-block"]')?.value,event.target.name==="sim-block"?"block":"hold");
    simHold=next.hold;simBlock=next.block;
    void rerunSimulation(event.target.name).catch(()=>{});
    return;
  }
  if (page === "mule" && event.target.closest("#mule-form") && event.target.type === "radio") {
    mule={...mule,answers:{...mule.answers,[event.target.name]:event.target.value==="yes"}};
    const name=event.target.name, value=event.target.value;
    render();
    root.querySelector('#mule-form [name="'+name+'"][value="'+value+'"]')?.focus();
    return;
  }
  if (page === "mule" && event.target.name === "mule-payment") {
    const id=event.target.value, rest=mule.selected.filter(v=>v!==id);
    mule={...mule,selected:event.target.checked?rest.concat(id):rest};
    render();
    root.querySelector('[name="mule-payment"][value="'+CSS.escape(id)+'"]')?.focus();
    return;
  }

  if (event.target.name === "remember") rememberLogin=event.target.checked;
  if (event.target.name === "direction" && event.target.form?.id === "ledger-filter") event.target.form.requestSubmit();
  if (page === "transfer" && event.target.name === "recipient_phone") {
    const manualField = root.querySelector("[data-manual-phone]");
    if (manualField) {
      const manual = event.target.value === "manual";
      const phone = manualField.querySelector("input");
      manualField.hidden = !manual;
      phone.disabled = !manual;
      phone.required = manual;
      if (manual) phone.focus();
    }
  }
  if (page === "review" && draft && event.target.name === "payment_requested_after_call") {
    if (event.target.checked) draft.context.payment_requested_after_call = true;
    else delete draft.context.payment_requested_after_call;
  }
  if (page === "review" && draft && event.target.name === "call_pressure_answer" &&
      hasOwn(callAnswers, event.target.value) && needsCallAnswer(draft, data, account?.supports_call_question)) {
    draft.callAnswer = event.target.value;
    render();
    root.querySelector('[name="call_pressure_answer"]:checked')?.focus();
  }
});
root.addEventListener("input", event => {
  if (page === "socAnalytics" && event.target.matches("[data-sim-range]")) {
    const holdInput=root.querySelector('[name="sim-hold"]'),blockInput=root.querySelector('[name="sim-block"]');
    const next=clampThresholds(holdInput.value,blockInput.value,event.target.name==="sim-block"?"block":"hold");
    holdInput.value=String(next.hold);blockInput.value=String(next.block);
    for(const [name,value] of [["sim-hold",next.hold],["sim-block",next.block]]){const out=root.querySelector('[data-sim-out="'+name+'"]');if(out)out.textContent=String(value);}
    const line=root.querySelector("[data-sim-bands]");if(line)line.innerHTML=soc.simBands(next.hold,next.block);
    return;
  }
  if (event.target.matches('#personal-login [name="login"]')) loginName=event.target.value;
  if (event.target.matches("#scan-form textarea")) { scanText=event.target.value; scanResult=null; }
  const form = event.target.closest("#report-form");
  if (!form || !product || !ownerScope) return;
  const fields = new FormData(form);
  const draft = {category: fields.get("category"), description: fields.get("description"),
    consent: fields.has("consent"), transaction_id: reportTx, key:reportDraft?.key || newRequestId()};
  reportDraft = draft;
  drafts.byOperation[reportKey(reportTx)] = draft; drafts.last=reportKey(reportTx);
  persistDrafts().catch(() => {
    error = T("Не удалось сохранить черновик на устройстве.","Құрылғыға нобайды сақтау мүмкін болмады.");
  });
});
// Reconcile visible read models only. A form or an in-flight mutation always wins.
async function refreshVisible() {
  if (!product || !gateway?.token || loading || polling || document.hidden || !pollBackoff.ready(Date.now())) return;
  const editing=()=>{
    const search=root.querySelector("#search-form input");
    return document.activeElement?.matches("input,textarea,select") ||
      Array.from(root.querySelectorAll("#case-note textarea,#case-close select,#request-answer textarea")).some(field=>field.value) ||
      (search && search.value!==query);
  };
  if (editing() || workspaceRead?.pending.size) return;
  const g=gateway, rev=viewRevision, screen=page, id=selectedId;
  const here=()=>g===gateway && rev===viewRevision && page===screen && id===selectedId && !loading && !document.hidden && !editing();
  const same=(a,b)=>JSON.stringify(a,(k,v)=>["server_time","as_of"].includes(k)?undefined:v)===JSON.stringify(b,(k,v)=>["server_time","as_of"].includes(k)?undefined:v);
  const params=new URLSearchParams({offset:String(offset),limit:"20"});
  for(const [key,value] of Object.entries(ledgerFilter))if(value)params.set(key,value);
  let read;
  if(screen==="home" && g.role==="client")read=async()=>{
    void refreshHomeInbox();
    const [a,l]=await Promise.all([g.request("/account"),g.request("/wallet/operations?limit=3")]);
    if (!here()) return;
    const ledgerChanged=!same(a,account)||!same(l,data);
    let count=awaitingReplyCount;
    if (Date.now()>=nextCallbackCheck) {
      nextCallbackCheck=Date.now()+15000;
      const callbacks=await g.request("/callbacks").catch(e=>{
        if(e.status===401) throw e;
        if(e.status===429) nextCallbackCheck=Date.now()+Math.max(15,Number(e.retryAfter)||60)*1000;
        return null;
      });
      if (Array.isArray(callbacks?.items))
        count=callbacks.items.filter(r=>r.status==="requested" && r.demonstration_only===true).length;
    }
    if(!here() || !ledgerChanged && count===awaitingReplyCount) return;
    const weekly=ledgerChanged ? await g.request("/wallet/analytics?days=7").catch(e=>{if(e.status===401)throw e;return null;}) : summary;
    if(here()){account=a;data=l;summary=weekly;awaitingReplyCount=count;render();}
  };
  if(screen==="history" && g.role==="client")read=async()=>{
    const rows=await g.request("/wallet/operations?"+params);
    if(here() && !same(data,rows)){data=rows;render();}
  };
  if(screen==="detail" && id)read=async()=>{
    const tx=await g.api("transfers/"+id);
    const protection=g.role==="client" && tx.status==="cooling_off"?await g.request("/protection/"+id+"/check"):null;
    if(here() && (!same(tx,evaluation)||!same(data,protection))){accept(tx);data=protection;render();}
  };
  if(screen==="contacts" || screen==="safety")read=async()=>{
    const rows=await g.api("trusted-contacts");
    const old=screen==="safety"?circle:data;
    if(here() && !same(old,rows)){if(screen==="safety")circle=rows;else data=rows;render();}
  };
  if(screen==="home" && g.role==="admin")read=async()=>{
    const [metrics,feed]=await Promise.all([g.request("/wallet/soc?days="+socDays),g.api("soc/feed?limit=20&offset="+offset+(filter?"&status="+encodeURIComponent(filter):"")+(query?"&q="+encodeURIComponent(query):"")+(feedOrder==="risk"?"&order=risk":""))]);
    if(here() && (!same(summary,metrics)||!same(data,feed))){summary=metrics;data=feed;render();}
  };
  const reads={
    callbacks:()=>g.request("/callbacks"),
    staff:()=>g.request("/admin/staff"),
    inbox:()=>g.request("/inbox"),
    reports:()=>g.api("integrations/guardian/reports"),
    cases:()=>g.request(caseListPath()),
    notifications:()=>g.api("trusted-contacts/transactions/"+id+"/notifications"),
    timeline:()=>g.api("integrations/soc/transactions/"+id+"/timeline?limit=50"),
    analytics:()=>g.request("/wallet/analytics?days="+walletDays),
    socAnalytics:()=>socAnalyticsRead(g)
  };
  if(hasOwn(reads,screen))read=async()=>{
    const rows=await reads[screen]();
    if(here() && !same(data,rows)){data=rows;render();}
  };
  if(screen==="home" && g.role==="platform_admin")read=async()=>{
    const metrics=await g.request("/admin/metrics");
    if(here() && !same(data,metrics)){data=metrics;render();}
  };
  if(screen==="case" && g.role==="admin" && ["owner_demo","guardian_timeout","guardian_signal","self_reported"].includes(data?.source))read=async()=>{
    const casePath="integrations/guardian/soc/cases/"+data.id;
    const [state,current]=await Promise.all([readCallback(g,"/cases/"+data.id+"/callback"),g.api(casePath)]);
    if (!here() || Number(current.version)<Number(data.version) || same(callbackView,state) && same(current,data)) return;
    const history=await g.api(casePath+"/history");
    if(here()){data=current;caseEvents=history.items;callbackView=state;render();}
  };
  if(screen==="reportDetail" && data?.id)read=async()=>{
    const snapshot=await readReport(g,data.id);
    if(here() && !same([data,reportHistory,requests,callbackView],snapshot)){
      [data,reportHistory,requests,callbackView]=snapshot;render();
    }
  };
  if(!read)return;
  polling=true;
  try{await read();if(g===gateway){pollBackoff.success(Date.now(),pollInterval(screen));if(pollFailure && error===pollFailure){error="";pollFailure="";if(here())render();}}}
  catch(e){
    if(here() && e.status===401){clearVisible();await identity.write("session",null);error=errText(401);render();}
    if(g===gateway){
      pollBackoff.failure(Date.now(),e.status,e.retryAfter);
      if(here() && e.status!==401){pollFailure=T("Не удалось обновить данные. Показан последний полученный статус. Повторим автоматически.","Деректер жаңартылмады. Соңғы алынған күй көрсетілген. Автоматты түрде қайталаймыз.");error=pollFailure;render();}
    }
  }finally{polling=false;}
}
setInterval(refreshVisible,3000);
window.addEventListener("online",()=>{pollBackoff.reconnect();void refreshVisible();});
document.addEventListener("visibilitychange", () => {
  if (product && !document.hidden && !loading && page==="guard")void open(page,selectedId,false);
  else void refreshVisible();
});
if(webWallet)window.addEventListener("popstate",event=>{
  if(loading || !gateway?.token)return;
  const state=event.state;
  const route=state?.scope===ownerScope && hasOwn(screens,state.page) ? state.page : "home";
  void open(route==="review" && !draft ? "transfer" : route,state?.id,false);
});
