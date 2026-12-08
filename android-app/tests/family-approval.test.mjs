import assert from "node:assert/strict";
import test from "node:test";
import { countdown, secondConfirmationView, secondSettingsView } from "../www/guardian.mjs";

const ru = (russian) => russian;
const kk = (_, kazakh) => kazakh;
const escape = value => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const button = (action, label) => '<button data-action="' + action + '">' + label + '</button>';
const when = () => "15:30";
const money = value => value + " ₸";
const settings = {
  channel:"jury", threshold_kzt:"200000", default_limit_kzt:"200000", contact_id:null, disable_at:null,
  contacts:[{id:"contact", alias:"<Алия>"}],
};

test("family opt-in selects a verified contact and distinguishes the jury channel from Telegram", () => {
  const panel = secondSettingsView(settings, ru, button, when, money, escape, true);
  assert.match(panel, /учебном кабинете/);
  assert.match(panel, /value="200000" checked/);
  assert.match(panel, /100000 ₸/);
  assert.match(panel, /24 часа/);
  assert.match(panel, /&lt;Алия&gt;/);
  assert.match(panel, /name="approval-contact"/);
  assert.match(panel, /href="\/jury"/);
  assert.doesNotMatch(panel, /Telegram/);
  for (const channel of ["simulation","telegram"]) {
    const external = secondSettingsView({...settings,channel}, kk, button, when, money, escape, true);
    assert.doesNotMatch(external, /href="\/jury"/);
    assert.match(external, /Отбасылық қорғанысты қосу/);
  }
  const unbound = secondSettingsView({...settings,contacts:[]}, ru, button, when, money, escape, true);
  assert.doesNotMatch(unbound, /data-action="second-on"/);
});

test("scheduled deactivation retains the current contact and an explicit option to keep protection", () => {
  const active = {...settings,contact_id:"contact",disable_at:"2026-11-22T10:30:00Z"};
  const panel = secondSettingsView(active, ru, button, when, money, escape, true);
  assert.match(panel, /Выключится 15:30/);
  assert.match(panel, /Оставить защиту включённой/);
  assert.doesNotMatch(panel, /name="approval-contact"/);
});

test("receipt explains exact guardian outcome in both languages", () => {
  for (const [state, ruText, kkText] of [
    ["pending","Ждём подтверждения","Растауын күтеміз"],
    ["confirmed","Сумма и получатель подтверждены","Сома мен алушы расталды"],
    ["expired","24 часа прошли","24 сағат өтті"],
    ["unavailable","Подтверждение недоступно","Растау қолжетімсіз"],
    ["suspicious","сообщил о подозрении","күдіктенетінін хабарлады"],
  ]) {
    for (const [translate,label] of [[ru,ruText],[kk,kkText]]) {
      assert.ok(secondConfirmationView({state,expires_at:"2026-11-22T10:30:00Z"},translate,when).includes(label));
    }
  }
  assert.equal(secondConfirmationView(null,ru,when),"");
});

test("unavailable second confirmation says the case was handed to a bank officer", () => {
  const handed = {state:"unavailable",handed_to_officer:true,expires_at:"2026-11-22T10:30:00Z"};
  assert.ok(secondConfirmationView(handed,ru,when).includes("дело передано сотруднику банка"));
  assert.ok(secondConfirmationView(handed,kk,when).includes("іс банк қызметкеріне берілді"));
  const plain = secondConfirmationView({state:"unavailable",handed_to_officer:false},ru,when);
  assert.ok(!plain.includes("передано сотруднику"));
});

test("pending family protection names the person and counts down the 24 hours", () => {
  const until = new Date(Date.now() + (23 * 3600 + 59 * 60 + 12) * 1000 + 500).toISOString();
  const html = secondConfirmationView({state:"pending",expires_at:until,contact_alias:"Айдар"},ru,when,escape);
  assert.match(html, /Ждём подтверждения Айдар · или <b class="family-timer" data-countdown="[^"]+">23:59:1[12]<\/b>/);
  assert.match(html, /семейная защита/);
  assert.match(html, /Отменить можно в любой момент/);
  const kkHtml = secondConfirmationView({state:"pending",expires_at:until,contact_alias:"Айдар"},kk,when,escape);
  assert.match(kkHtml, /Растауын күтеміз: Айдар · немесе/);
  const offline = secondConfirmationView({state:"pending",expires_at:until},ru,when,escape,true);
  assert.match(offline, /Нет сети/);
  assert.equal(countdown(new Date(Date.now() - 5000).toISOString()), "00:00:00");
  assert.match(secondConfirmationView({state:"pending",expires_at:until,contact_alias:"<b>"},ru,when,escape), /&lt;b&gt;/);
});
