/* Calam · la pagina della finestra.
   Parla con Python attraverso window.pywebview.api (vedi ponte.py); Python risponde con calam.evento({...}).
   Aperta da file (o con ?prova nell'indirizzo) usa dati di prova, per vederla in un browser qualsiasi.
   Le scritte stanno in parole.js, in italiano e in inglese: qui si usano con t("chiave").
   La coda non si ridisegna da capo: ogni file ha i suoi elementi, che si aggiornano, così l'inchiostro scorre
   (le transizioni del CSS) e il fuoco della tastiera non si perde. */
"use strict";

const $ = (s, d = document) => d.querySelector(s);
const $$ = (s, d = document) => [...d.querySelectorAll(s)];
const el = (tag, attr = {}, ...figli) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attr)) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const f of figli.flat()) if (f != null && f !== false) n.append(f.nodeType ? f : String(f));
  return n;
};
const SVG = "http://www.w3.org/2000/svg";
const icona = (nome, classe = "icona") => {
  const s = document.createElementNS(SVG, "svg");
  s.setAttribute("class", classe);
  s.setAttribute("aria-hidden", "true");
  const u = document.createElementNS(SVG, "use");
  u.setAttribute("href", `#i-${nome}`);
  s.append(u);
  return s;
};

/* --- stato ----------------------------------------------------------------------------------------------------------- */
const stato = {
  voci: [], info: {}, scelta: null, lavora: false, pausa: false, fermando: false, allargato: false,
  schermo: "coda", benvenuto: false, modelli: null, esiti: new Map(), inCoda: [], nuova: null,
};
let api = null;

/* --- parole e numeri ------------------------------------------------------------------------------------------------- */
const linguaApp = () => {
  const l = stato.info.lingua_app === "sistema" || !stato.info.lingua_app ? stato.info.lingua_sistema : stato.info.lingua_app;
  return l === "en" ? "en" : "it";
};
function t(chiave, p) {
  const v = PAROLE[linguaApp()][chiave] ?? PAROLE.it[chiave] ?? chiave;
  return typeof v === "function" ? v(p || {}) : v;
}
let nomiLingue = null, nomiDi = null;
function lingua(codice) {
  if (!codice) return null;
  if (nomiDi !== linguaApp()) { nomiDi = linguaApp(); nomiLingue = new Intl.DisplayNames([nomiDi], { type: "language" }); }
  try { return nomiLingue.of(codice) || codice; } catch { return codice; }
}
const LINGUE_SCELTA = ["it", "en", "fr", "de", "es", "pt", "nl", "pl", "el", "ru", "uk", "ro", "sv", "da", "fi", "no", "cs",
  "hu", "tr", "ca", "hr", "sk", "sl", "bg", "ar", "zh", "ja", "ko", "vi", "hi", "he"];

function durata(s) {
  s = Math.round(s || 0);
  if (s >= 3600) return `${Math.floor(s / 3600)}h${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}`;
  if (s >= 60) return `${Math.round(s / 60)} min`;
  return `${s} s`;
}
function circa(s) {
  if (s == null) return t("tempo.da_misurare");
  if (s < 60) return t("circa", { quanto: `${Math.max(5, Math.round(s / 5) * 5)} s` });
  return t("circa", { quanto: durata(s) });
}
const oreMinuti = (s) => { const m = Math.round(s / 60); return t("ore_minuti", { ore: Math.floor(m / 60), minuti: m % 60 }); };
const ora = (d) => d.toLocaleTimeString(linguaApp() === "it" ? "it-IT" : "en-GB", { hour: "2-digit", minute: "2-digit" });
const decimale = (n, cifre = 1) => n.toFixed(cifre).replace(".", linguaApp() === "it" ? "," : ".");
const gb = (byte) => `${decimale(byte / 1e9)} GB`;
const orarioTesto = (s) => {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = Math.floor(s % 60);
  return (h ? `${h}:${String(m).padStart(2, "0")}` : `${m}`) + `:${String(r).padStart(2, "0")}`;
};
const senzaEstensione = (n) => n.replace(/\.[^.]+$/, "");
const nomeFile = (p) => p.split(/[\\/]/).pop();
const esperto = () => stato.info.modalita === "esperto";

function frazione(v) {
  if (v.stato === "fatto") return 1;
  if (v.stato === "corso" && v.pezzi) return Math.min(1, v.fatti / v.pezzi);
  return 0;
}
function restante(v) {
  if (v.stato === "attesa") return v.stima || 0;
  if (v.stato === "corso") {
    if (!v.stima) return 0;
    const f = frazione(v);
    if (f > 0.03 && v.partito && !stato.pausa) {  // misura vera: quanto ci sta mettendo questo file
      const trascorsi = Date.now() / 1000 - v.partito;
      return Math.max(0, trascorsi / f - trascorsi);
    }
    return v.stima * (1 - f);
  }
  return 0;
}
const corrente = () => stato.voci.find((v) => v.stato === "corso");
const FINITI = ["fatto", "errore", "saltato", "annullato"];

/* --- tema, modalità, lingua e schermate ------------------------------------------------------------------------------ */
const scuroDiWindows = matchMedia("(prefers-color-scheme: dark)");
function applicaTema() {
  const tema = stato.info.tema === "sistema" ? (scuroDiWindows.matches ? "scuro" : "chiaro") : stato.info.tema || "chiaro";
  document.documentElement.dataset.tema = tema;
  $("#cambia-tema use").setAttribute("href", tema === "scuro" ? "#i-sole" : "#i-luna");
}
scuroDiWindows.addEventListener("change", applicaTema);

function applicaModalita() {
  document.documentElement.dataset.modalita = stato.info.modalita || "facile";
  $$(".interruttore button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.modalita === stato.info.modalita)));
}

let linguaDisegnata = null;
function applicaLingua() {
  const l = linguaApp();
  if (l === linguaDisegnata) return false;
  linguaDisegnata = l;
  document.documentElement.lang = l;
  $$("[data-t]").forEach((n) => (n.textContent = t(n.dataset.t)));
  $$("[data-t-title]").forEach((n) => (n.title = t(n.dataset.tTitle)));
  $$("[data-t-aria]").forEach((n) => n.setAttribute("aria-label", t(n.dataset.tAria)));
  $$("[data-t-spiega]").forEach((n) => (n.dataset.spiega = t(n.dataset.tSpiega)));
  return true;
}

function imposta(chiave, valore) {
  stato.info[chiave] = valore;
  api.imposta(chiave, valore).then(() => {
    if (chiave === "profilo" || chiave === "modello") api.stato_iniziale().then((i) => { stato.voci = i.voci; disegnaCoda(); });
    if (chiave === "profilo" || chiave === "chi_parla") aggiornaModelli();
  });
  disegna();
}

/* Le scelte che cambiano da un file all'altro, sopra la tabella della coda: cosa salvare, chi parla, tipo di testo.
   Sono le stesse delle Impostazioni (cambiarle qui le cambia anche lì). Mentre Calam trascrive restano ferme: il giro
   in corso le ha già lette. */
/* il testo si salva sempre; orari e sottotitoli si accendono e si spengono */
function cambiaFormato(f) {
  const attivi = stato.info.formati || [];
  imposta("formati", ["txt", "orari", "srt"].filter((x) => x === "txt" || (x === f ? !attivi.includes(x) : attivi.includes(x))));
}
let opzioniFatte = null;  // la lingua con cui sono state disegnate
function disegnaOpzioni() {
  const box = $("#opzioni-coda"), i = stato.info;
  if (opzioniFatte !== linguaApp()) {
    opzioniFatte = linguaApp();
    // il testo (.txt) si salva sempre: qui si aggiungono gli orari e i sottotitoli
    const formato = (f, nomeIcona) => el("button", { class: "opz-chi", "data-valore": f, "data-spiega": t(`opz.${f}.spiega`), onclick: () => cambiaFormato(f) }, icona(nomeIcona), t(`opz.${f}`));
    box.replaceChildren(
      el("span", { class: "opz-titolo", "data-spiega": t("opz.titolo.spiega") }, t("opz.titolo")),
      el("div", { class: "opz-gruppo", id: "opz-formati" }, formato("orari", "orari"), formato("srt", "sottotitoli")),
      el("span", { class: "opz-sep", "aria-hidden": "true" }),
      el("button", { class: "opz-chi", id: "opz-chi", "data-spiega": t("opz.chi_parla.spiega"), onclick: () => imposta("chi_parla", !stato.info.chi_parla) },
        icona("persone"), t("imp.chi_parla")),
      el("button", { class: "collegamento piccolo", id: "opz-scarica", onclick: () => accoda("sortformer", "scarica") }, t("opz.scarica")),
      el("span", { class: "tenue opz-stato", id: "opz-stato" }),
      // testo pulito: una levetta accesa di base (spenta, Calam scrive parola per parola)
      el("button", { class: "opz-levetta", id: "opz-pulito", role: "switch", "data-spiega": t("opz.pulito.spiega"), onclick: () => imposta("pulita", !stato.info.pulita) },
        el("span", { class: "levetta", "aria-hidden": "true" }, el("i")), t("opz.pulito")));
  }
  const ferme = !!stato.lavora;
  box.classList.toggle("ferme", ferme);
  box.title = ferme ? t("opz.ferme") : "";
  $$("button", box).forEach((b) => (b.disabled = ferme));
  $$("#opz-formati button").forEach((b) => b.setAttribute("aria-pressed", String(i.formati.includes(b.dataset.valore))));
  $("#opz-pulito").setAttribute("aria-checked", String(!!i.pulita));
  $("#opz-chi").setAttribute("aria-pressed", String(!!i.chi_parla));
  // chi parla acceso senza il modello: lo si scarica da qui
  const r = stato.modelli?.righe.find((x) => x.nome === "sortformer");
  const lavoro = r?.lavoro || (stato.inCoda.some((c) => c.nome === "sortformer") ? { cosa: "coda" } : null);
  $("#opz-scarica").hidden = !(i.chi_parla && r?.dove === "manca" && !lavoro);
  $("#opz-stato").textContent = i.chi_parla && lavoro ? scrittaLavoro(lavoro).scritta : "";
}

const SCHERMI = ["benvenuto", "coda", "registrazioni", "modelli", "impostazioni"];
/* Cambiare schermata: la nuova entra con una dissolvenza breve (classe «entra», solo CSS: non ferma i clic). */
function vai(schermo) {
  const cambia = schermo !== stato.schermo;
  stato.schermo = schermo;
  disegna();
  $("main").scrollTop = 0;
  if (cambia) rientra($(`#schermo-${schermo}`));
  if (schermo !== "registrazioni") anteprimaMicrofono(false);
}
function rientra(n, classe = "entra") {
  if (!n || calmo()) return;
  n.classList.remove(classe);
  void n.offsetWidth;
  n.classList.add(classe);
  // finita l'animazione la classe va via: un ridisegno dopo (la cella di stato si rifà a ogni avanzamento) non la ripete
  clearTimeout(n._rientra);
  n._rientra = setTimeout(() => n.classList.remove(classe), 450);
}

/* Il segno sotto la voce scelta (barra in alto, Facile/Esperto) scivola dalla voce di prima alla nuova. */
function segnoScorre(gruppo, attivo) {
  let segno = gruppo.querySelector(":scope > .segno");
  if (!segno) { segno = el("span", { class: "segno", "aria-hidden": "true" }); gruppo.prepend(segno); }
  if (!attivo || !attivo.offsetWidth) { segno.style.opacity = "0"; return; }
  const parte = !segno.dataset.messo;
  segno.dataset.messo = "1";
  segno.classList.toggle("fermo", parte);   // la prima volta si mette al suo posto senza scivolare
  segno.style.opacity = "1";
  segno.style.width = `${attivo.offsetWidth}px`;
  segno.style.height = `${attivo.offsetHeight}px`;
  segno.style.transform = `translate(${attivo.offsetLeft}px, ${attivo.offsetTop}px)`;
}
function segniScorrono() {
  segnoScorre($(".schede"), $('.schede button[aria-current="page"]'));
  segnoScorre($(".interruttore"), $('.interruttore button[aria-pressed="true"]'));
}

/* --- disegno -------------------------------------------------------------------------------------------------------- */
function disegna() {
  applicaTema();
  applicaModalita();
  const cambiata = applicaLingua();
  if (cambiata) { righe.clear(); tratti.clear(); $("#righe").replaceChildren(); $("#tratti").replaceChildren(); testoDi = null; ondaDi_ = null; impostazioniFatte = false; }
  const i = stato.info;
  const mostrato = stato.benvenuto ? "benvenuto" : stato.schermo;
  document.body.classList.toggle("in-benvenuto", stato.benvenuto);
  for (const s of SCHERMI) $(`#schermo-${s}`).hidden = s !== mostrato;
  $$(".schede button").forEach((b) => {
    if (b.dataset.vai === mostrato) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  requestAnimationFrame(segniScorrono);
  $("#pc").replaceChildren(i.scheda ? el("b", {}, i.scheda) : t("pc.processore"), ` · ${t("pc.profilo")} `, el("b", {}, t(`profilo.${i.profilo}`)));
  const mancano = (stato.modelli?.righe || []).some((m) => m.consiglio === "serve" && m.dove === "manca");
  $("#pallino-modelli").hidden = !mancano;
  if (mostrato === "benvenuto") disegnaBenvenuto();
  else if (mostrato === "coda") disegnaCoda();
  else if (mostrato === "modelli") disegnaModelli();
  else if (mostrato === "registrazioni") disegnaRegistrazioni();
  else disegnaImpostazioni();
}

/* --- la domanda sulla telemetria ------------------------------------------------------------------------------------ */
/* Solo nelle versioni di prova e solo se il servizio c'è (vedi telemetria.py). È una scelta da fare, in una finestrella
   davanti a tutto: quando si esce dal benvenuto (Comincia, Scarica, Salta) e, a chi non ha detto sì (o non ha visto il
   benvenuto perché aggiorna), quando finisce il primo file trascritto: lì si è appena visto che Calam funziona. Poi
   basta: si cambia idea dalle Impostazioni. Due pulsanti uguali, nessuna scelta già fatta; «Vedi cosa manda» mostra le
   righe vere che partirebbero da questo PC. */
const telemetria = { risposta: { benvenuto: null, coda: null }, fattiAllAvvio: null, aperta: false };
const daChiedere = (dove) => {
  const i = stato.info;
  return !!i.telemetria_disponibile && !i.telemetria && !telemetria.risposta[dove]
    && (i.telemetria_chiesta || 0) < (dove === "benvenuto" ? 1 : 2);
};
/* Chiudere una finestrella con la sua uscita breve (stile.css, dialog.chiude). */
function chiudiDialogo(d) {
  if (calmo()) { d.close(); return Promise.resolve(); }
  d.classList.add("chiude");
  return new Promise((fatto) => setTimeout(() => { d.close(); d.classList.remove("chiude"); fatto(); }, 160));
}
function chiediTelemetria(dove) {
  return new Promise((fatto) => {
    const d = $("#tel-dialogo");
    const anteprima = el("pre", { class: "tel-anteprima", hidden: true, tabindex: 0, "aria-label": t("tel.vedi") });
    const vedi = el("button", { class: "collegamento", "aria-expanded": "false", onclick: async () => {
      const apri = anteprima.hidden;
      if (apri && !anteprima.textContent) anteprima.textContent = await api.anteprima_telemetria();
      anteprima.hidden = !apri;
      vedi.setAttribute("aria-expanded", String(apri));
    } }, t("tel.vedi"));
    const rispondi = (si) => {
      // con il sì non si chiede più (lo segna il ponte); con il no si segna fin dove si è chiesto
      const chiesta = si ? 2 : Math.max(dove === "benvenuto" ? 1 : 2, stato.info.telemetria_chiesta || 0);
      Object.assign(stato.info, { telemetria_chiesta: chiesta, ...(si ? { telemetria: true } : {}) });
      telemetria.risposta[dove] = si ? "si" : "no";
      if (si) api.imposta("telemetria", true); else api.imposta("telemetria_chiesta", chiesta);
      const grazie = t(si ? "tel.grazie" : "tel.va_bene");
      annuncia(grazie);
      d.replaceChildren(el("div", { class: "tel-invito" }, el("p", { class: "tel-esito", role: "status" }, icona("fatto"), grazie)));
      setTimeout(() => chiudiDialogo(d).then(() => { telemetria.aperta = false; fatto(si); }), si ? 1600 : 1100);
    };
    d.replaceChildren(el("div", { class: "tel-invito" },
      el("h2", { id: "tel-titolo", tabindex: -1 }, t(dove === "benvenuto" ? "tel.titolo" : "tel.titolo_coda")),
      el("p", {}, t("tel.testo")),
      el("p", { class: "tel-mai" }, icona("fatto"), t("tel.mai")),
      anteprima,
      el("div", { class: "tel-piede" }, vedi,
        el("div", { class: "tel-azioni" }, el("button", { class: "btn primario", onclick: () => rispondi(false) }, t("tel.no")),
          el("button", { class: "btn primario", onclick: () => rispondi(true) }, t("tel.si"))))));
    telemetria.aperta = true;
    d.showModal();
    $("#tel-titolo").focus();   // nessuna delle due risposte è già pronta: Invio da solo non sceglie
  });
}
/* Prima di lasciare il benvenuto: la domanda, poi quello che si era cliccato. */
const primaChiedi = (azione) => async () => {
  if (daChiedere("benvenuto") && !telemetria.aperta) await chiediTelemetria("benvenuto");
  azione();
};
/* Nella coda: quando un file finisce bene in questa sessione (quelli già fatti all'avvio non contano). */
function forseChiediDopoIlFile() {
  const fatti = stato.voci.filter((v) => v.stato === "fatto").length;
  if (telemetria.fattiAllAvvio === null) telemetria.fattiAllAvvio = fatti;
  if (fatti > telemetria.fattiAllAvvio && daChiedere("coda") && !telemetria.aperta && !stato.benvenuto) chiediTelemetria("coda");
}

/* --- benvenuto ------------------------------------------------------------------------------------------------------ */
/* Al primo avvio si segnano le lingue che si trascrivono e, senza scheda video, si sceglie tra il più veloce e il più
   preciso; con la scheda video Calam usa sempre il modello migliore. Si scarica il modello di base (Cohere) più quello
   per le lingue segnate che Cohere non conosce. Chi vuole scegliere i modelli uno per uno va in Esperto. */
let benPartito = false;
function benModelli(nome) {
  const m = stato.modelli;
  if (!m) return [];
  const nomi = m.servono?.[nome] || (m.scelte?.[nome] || []).slice(0, 1);
  return nomi.map((n) => m.righe.find((x) => x.nome === n)).filter(Boolean);
}
/* «Che lingue trascrivi?»: le lingue di Cohere come spunte, le altre da una tendina. */
function disegnaLingueBen(bloccata) {
  const i = stato.info, scelte = i.lingue || [], cohere = i.lingue_cohere || [];
  const cambia = (codice) => {
    const nuove = scelte.includes(codice) ? scelte.filter((c) => c !== codice) : [...scelte, codice];
    stato.info.lingue = nuove;
    api.imposta("lingue", nuove).then(aggiornaModelli);
    disegnaBenvenuto();
  };
  const spunta = (c) => el("button", { "aria-pressed": String(scelte.includes(c)), disabled: bloccata, onclick: () => cambia(c) }, icona("fatto"), lingua(c));
  const altre = scelte.filter((c) => !cohere.includes(c));
  const tendina = el("select", { class: "lingua-scelta", "aria-label": t("ben.lingue.altra"), disabled: bloccata,
    onchange: (e) => { if (e.target.value) cambia(e.target.value); } },
    el("option", { value: "", selected: true }, t("ben.lingue.altra")),
    ...ordinaLingue(LINGUE_SCELTA.filter((c) => !cohere.includes(c) && !scelte.includes(c))).map((c) => el("option", { value: c }, lingua(c))));
  $("#ben-lingue").replaceChildren(el("div", { class: "scelta piu lingue-spunte", role: "group", "aria-label": t("ben.lingue") },
    ...ordinaLingue(cohere).map(spunta), ...ordinaLingue(altre).map(spunta)), tendina);
  // per le lingue che Cohere non conosce serve un altro modello: lo si dice, e si scarica insieme
  const m = stato.modelli, extra = benModelli(i.profilo).slice(1);
  const nota = $("#ben-lingue-nota");
  nota.hidden = !altre.length;
  if (altre.length) nota.textContent = extra.length
    ? t("ben.lingue.serve", { lingue: altre.map(lingua).join(", "), modello: extra.map((x) => x.titolo).join(", "), n: altre.length })
    : t("ben.lingue.pronte", { lingue: altre.map(lingua).join(", "), n: altre.length });
  if (!m) nota.hidden = true;
}
function benRighe() {
  return benModelli(stato.info.profilo);
}
function disegnaBenvenuto() {
  const i = stato.info, m = stato.modelli;
  const fatti = [
    ["scheda", i.scheda ? `${i.scheda}, ${i.memoria_scheda_gb} GB` : t("ben.senza_scheda"),
      i.dispositivo === "cuda" ? t("ben.scheda_ok") : i.scheda ? t("ben.scheda_piccola") : t("ben.scheda_no")],
    ["memoria", t("ben.ram", { gb: i.ram_gb }), null],
    ["disco", m ? t("ben.spazio", { gb: decimale(m.libero_gb, 0) }) : "…", m ? m.cartella : null],
  ];
  $("#ben-pc").replaceChildren(...fatti.map(([ic, testo, sotto]) =>
    el("li", {}, icona(ic), el("div", {}, el("b", {}, testo), sotto && el("span", { class: "tenue" }, sotto)))));
  $("#ben-prova").replaceChildren(...[provaPc("colonna")].filter(Boolean));

  const righe_ = benRighe();
  const daScaricare = righe_.filter((x) => x.dove === "manca" && !x.lavoro);
  const daPortare = righe_.filter((x) => x.dove === "altrove" && !x.lavoro);
  const inCorso = righe_.some((x) => x.lavoro || stato.inCoda.some((c) => c.nome === x.nome));
  const mega = daScaricare.reduce((a, x) => a + x.mega, 0);
  const cuda = i.dispositivo === "cuda";
  $("#ben-serve-sotto").textContent = t(cuda ? "ben.serve_scheda" : "ben.serve_processore");
  $("#ben-serve-titolo").textContent = t(cuda ? "ben.serve_cuda" : "ben.serve");
  const nomi = cuda ? [i.profilo] : i.profili || ["veloce", "preciso"];
  const tempo = (x) => { const s = x && (cuda ? x.ora_gpu : x.ora_cpu); return s ? circa(s) : t("tempo.da_misurare"); };
  const bloccata = inCorso || benPartito;
  disegnaLingueBen(bloccata);
  $("#ben-scelte").setAttribute("role", cuda ? "group" : "radiogroup");
  $("#ben-scelte").replaceChildren(...(m ? nomi.map((nome, k) => {
    const usati = benModelli(nome);
    const primo = usati[0];
    const scelto = cuda || i.profilo === nome;
    const senzaMemoria = !cuda && nome === "preciso" && (m.scelte?.preciso || [])[0] !== "cohere";
    const manca = usati.filter((x) => x.dove === "manca").reduce((a, x) => a + x.mega, 0);
    const lavoro = scelto && righe_.find((x) => x.lavoro || stato.inCoda.some((c) => c.nome === x.nome));
    const esito = scelto && righe_.map((x) => stato.esiti.get(x.nome)).find((e) => e && !e.ok && e.codice !== "annullato");
    let peso;
    if (lavoro) peso = barraLavoro(lavoro, lavoro.lavoro || { cosa: "coda" });
    else if (esito) peso = el("span", { class: "pastiglia errore" }, testoEsito(esito));
    else if (manca) peso = el("span", { class: "tenue" }, t("ben.da_scaricare", { peso: gb(manca * 1e6) }));
    else if (usati.some((x) => x.dove === "altrove")) peso = el("span", { class: "tenue" }, t("ben.gia_pc"));
    else peso = el("span", { class: "pastiglia ok" }, icona("fatto"), t("mod.pronto"));
    if (senzaMemoria && !lavoro) peso = el("span", { class: "tenue" }, t("scelta.serve_memoria"));
    const chi = el("span", { class: "scelta-chi" },
      el("span", { class: "scelta-testa-riga" }, el("span", { class: "scelta-nome" }, t(cuda ? "profilo.scheda" : `profilo.${nome}`)),
        !cuda && m.consigliata === nome && el("span", { class: "pastiglia ok" }, t("scelta.consigliata"))),
      el("span", { class: "scelta-cosa" }, t(`scelta.${cuda ? "cuda" : "cpu"}.${cuda ? "migliore" : nome}`)));
    const quanto = senzaMemoria ? el("span") : el("span", { class: "scelta-tempo" }, el("b", {}, tempo(primo)), el("span", {}, t("scelta.ora")));
    if (cuda) return el("div", { class: "scelta-riga scelta-accesa scelta-sola" }, el("div", { class: "scelta-bottone" }, chi, quanto), el("div", { class: "scelta-lato" }, peso));
    return el("div", { class: "scelta-riga" + (scelto ? " scelta-accesa" : "") },
      el("button", { class: "scelta-bottone", role: "radio", "aria-checked": String(scelto), disabled: (bloccata && !scelto) || senzaMemoria,
          tabindex: scelto ? 0 : -1, onclick: () => imposta("profilo", nome), onkeydown: (e) => tastiScelte(e, nomi, k, "#ben-scelte") },
        el("span", { class: "pallino-scelta", "aria-hidden": "true" }), chi, quanto),
      el("div", { class: "scelta-lato" }, peso));
  }) : [el("p", { class: "tenue" }, t("mod.leggo"))]));
  const buzz = daPortare.some((x) => x.fonte === "Buzz");
  $("#ben-buzz").hidden = !buzz;
  if (buzz) $("#ben-buzz").textContent = t("mod.buzz", { n: daPortare.length });

  const vai_ = $("#ben-vai"), salta = $("#ben-salta");
  const daFare = daScaricare.length + daPortare.length;
  if (inCorso || benPartito) {
    $("#ben-totale").textContent = inCorso ? t("ben.in_corso") : t("ben.fatto");
    vai_.textContent = t("ben.vai_coda");
    salta.hidden = true;
  } else if (daFare) {
    $("#ben-totale").textContent = mega ? t("ben.totale", { peso: gb(mega * 1e6), n: daScaricare.length }) : t("ben.solo_portare", { n: daPortare.length });
    vai_.textContent = mega ? t("ben.scarica") : t("ben.porta");
    salta.hidden = false;
    salta.textContent = t("ben.salta");
  } else {
    $("#ben-totale").textContent = t("ben.tutto_pronto");
    vai_.textContent = t("ben.comincia");
    salta.hidden = true;
  }
}
function benVai() {
  const daFare = benRighe().filter((x) => x.dove !== "calam" && !x.lavoro);
  const inCorso = benRighe().some((x) => x.lavoro) || stato.inCoda.length;
  if (!benPartito && !inCorso && daFare.length) {
    benPartito = true;
    for (const x of daFare) accoda(x.nome, x.dove === "altrove" ? "importa" : "scarica");
    return disegnaBenvenuto();
  }
  chiudiBenvenuto();
}
function chiudiBenvenuto() {
  stato.benvenuto = false;
  stato.info.benvenuto_fatto = true;
  api.imposta("benvenuto_fatto", true);
  vai("coda");
}

/* --- coda ----------------------------------------------------------------------------------------------------------- */
function disegnaCoda() {
  if (stato.benvenuto || stato.schermo !== "coda") return;
  const voci = stato.voci;
  const vuota = voci.length === 0;
  $("#coda-vuota").hidden = !vuota;
  $("#coda-cima").hidden = vuota;
  $("#coda-corpo").hidden = vuota;
  if (vuota) return;
  forseChiediDopoIlFile();
  disegnaOpzioni();

  const totale = voci.reduce((a, v) => a + (v.durata || 0), 0);
  const attesa = voci.some((v) => v.stato === "attesa");
  const fatti = voci.filter((v) => v.stato === "fatto").length;
  const resto = voci.reduce((a, v) => a + restante(v), 0);
  const fine = el("em", {}, ora(new Date(Date.now() + resto * 1000)));
  const riepilogo = t("coda.riepilogo", { n: voci.length, audio: oreMinuti(totale) }) + (fatti && fatti < voci.length ? ` · ${t("coda.fatti", { n: fatti })}` : "");
  const titolo = $("#titolo-coda"), sotto = $("#riassunto");
  const mostrata = voceDelTesto();
  if (stato.allargato && mostrata) {
    titolo.textContent = senzaEstensione(mostrata.nome);
    sotto.textContent = stato.lavora && resto > 0 && !stato.pausa ? `${t("coda.finisce")} ${fine.textContent} · ${t("coda.n_file", { n: voci.length })}` : riepilogo;
  } else {
    if (stato.lavora && stato.pausa) titolo.textContent = t("coda.in_pausa");
    else if (stato.lavora && stato.fermando) titolo.textContent = t("coda.mi_fermo");
    else if (stato.lavora && resto > 0) titolo.replaceChildren(`${t("coda.finisce")} `, fine);
    else if (stato.lavora) titolo.textContent = t("coda.quasi");
    else if (attesa) titolo.textContent = resto ? t("coda.pronta", { tempo: circa(resto) }) : t("coda.pronta_senza");
    else if (fatti === voci.length) titolo.textContent = t("coda.tutto");
    else titolo.textContent = fatti ? t("coda.finita_con_errori") : t("coda.niente");
    const anticipo = !stato.lavora && attesa && (stato.prepara ? t(`prepara.${stato.prepara}`) : stato.pronta ? t("prepara.pronta") : "");
    sotto.textContent = riepilogo + (anticipo ? ` · ${anticipo}` : "");
  }

  // pulsanti: mai un principale spento
  const avvia = $("#avvia"), aggiungi = $("#aggiungi");
  avvia.hidden = stato.lavora || !attesa;
  $("#pausa").hidden = !stato.lavora || stato.pausa || stato.fermando;
  $("#riprendi").hidden = !(stato.lavora && stato.pausa);
  $("#ferma").hidden = !(stato.lavora && stato.pausa);
  aggiungi.classList.toggle("primario", avvia.hidden && $("#riprendi").hidden);
  $("#torna").hidden = !stato.allargato;
  $("#sotto-tabella").hidden = !voci.some((v) => FINITI.includes(v.stato)) || stato.lavora;

  disegnaTempo(totale);
  disegnaRighe();
  disegnaTesto();
}

/* Mette nel contenitore un elemento per ogni voce, creandolo solo la prima volta. */
function allinea(contenitore, mappa, crea, aggiorna) {
  const vivi = new Set(), nuove = new Set();
  const cerano = contenitore.children.length > 0;
  const ordine = stato.voci.map((v) => {
    vivi.add(v.id);
    let x = mappa.get(v.id);
    if (!x) { x = crea(v); mappa.set(v.id, x); nuove.add(x.el); }
    aggiorna(v, x);
    return x.el;
  });
  for (const id of [...mappa.keys()]) if (!vivi.has(id)) mappa.delete(id);
  const figli = [...contenitore.children];
  if (figli.length === ordine.length && figli.every((f, k) => f === ordine[k])) return;
  // quando si aggiunge o si toglie un file le altre righe scivolano al posto nuovo e le nuove entrano; dopo un
  // trascinamento (stesso numero di righe) no: la riga è già dove l'ha lasciata il mouse
  const scivola = cerano && figli.length !== ordine.length && !calmo();
  const prima = scivola ? new Map(figli.map((f) => [f, f.getBoundingClientRect().top])) : null;
  contenitore.replaceChildren(...ordine);
  if (!scivola) return;
  for (const n of ordine) {
    if (nuove.has(n)) { n.animate([{ opacity: 0, transform: "translateY(-6px)" }, { opacity: 1, transform: "none" }], { duration: 280, easing: "cubic-bezier(.16, 1, .3, 1)" }); continue; }
    const da = prima.get(n);
    const dy = da == null ? 0 : da - n.getBoundingClientRect().top;
    if (Math.abs(dy) > 1) n.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], { duration: 260, easing: "cubic-bezier(.16, 1, .3, 1)" });
  }
}

const tratti = new Map();
function disegnaTempo(totale) {
  allinea($("#tratti"), tratti, (v) => {
    const riempito = el("i", { class: "riempito" });
    const nome = senzaEstensione(v.nome);
    const sotto = el("span", { class: "etichetta" }, nome), sopra = el("span", { class: "etichetta su", "aria-hidden": "true" }, nome);
    const b = el("button", { class: "tratto", onclick: () => scegli(v.id) }, riempito, sotto, sopra);
    return { el: b, riempito, sopra };
  }, (v, x) => {
    const f = (frazione(v) * 100).toFixed(1);
    x.el.style.flex = `${Math.max(v.durata || 1, totale / 60)} 1 0`;
    x.el.title = `${v.nome} · ${v.durata ? durata(v.durata) : t("durata.sconosciuta")}`;
    x.el.classList.toggle("errore", v.stato === "errore");
    x.el.classList.toggle("nuova", v.id === stato.nuova);
    x.el.classList.toggle("scelto", v.id === stato.scelta);
    x.el.setAttribute("aria-pressed", String(v.id === stato.scelta));
    x.riempito.style.width = `${f}%`;
    x.sopra.style.clipPath = `inset(0 ${(100 - f).toFixed(1)}% 0 0)`;
  });
  requestAnimationFrame(() => { for (const x of tratti.values()) x.el.classList.toggle("stretto", x.el.offsetWidth < 72); });

  $("#scala").replaceChildren(...Array.from({ length: 6 }, (_, k) => el("span", {}, durataScala((totale * k) / 5))));
  disegnaOnda();
}
function durataScala(s) {
  const m = Math.round(s / 60);
  return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;
}

/* Il file «in vista»: quello scelto con un clic (sulla riga o sulla linea del tempo), altrimenti quello che Calam sta
   trascrivendo. L'onda in alto e il testo a destra mostrano sempre lo stesso file. Un secondo clic toglie la scelta. */
function inVista() {
  return stato.voci.find((x) => x.id === stato.scelta) || corrente() || null;
}
function scegli(id) {
  stato.scelta = stato.scelta === id ? null : id;
  disegnaCoda();
}

const BARRE = 110;
let ondaDi_ = null;  // "id:vera" del file di cui è disegnata l'onda
function disegnaOnda() {
  const v = voceDelTesto() || stato.voci.find((x) => x.stato === "attesa") || stato.voci[0];
  const onda = $("#onda");
  const chiave = `${v.id}:${v.onda ? "vera" : "stimata"}`;
  if (ondaDi_ !== chiave) {
    ondaDi_ = chiave;
    onda.replaceChildren(...(v.onda || ondaDi(v.nome, BARRE)).map((h) => el("i", { style: `height:${h}%` })));
    onda.classList.toggle("stimata", !v.onda);
    const p = document.createElementNS(SVG, "svg");
    p.setAttribute("class", "pennino"); p.setAttribute("viewBox", "0 0 44 150"); p.setAttribute("aria-hidden", "true");
    const u = document.createElementNS(SVG, "use"); u.setAttribute("href", "#i-pennino");
    p.append(u); onda.append(p);
  }
  const f = frazione(v), barre = $$("i", onda), pieni = Math.round(f * barre.length);
  barre.forEach((b, k) => b.classList.toggle("inchiostro", k < pieni));
  const pennino = $(".pennino", onda);
  pennino.style.left = `${(f * 100).toFixed(2)}%`;
  pennino.style.visibility = v.stato === "corso" ? "visible" : "hidden";

  const parti = [];
  if (v.lingua) parti.push(lingua(v.lingua));
  if (v.titolo_motore && esperto()) parti.push(v.titolo_motore);
  if (v.stato === "corso") parti.push(t("onda.di", { fatto: durata(f * v.durata), totale: durata(v.durata) }), stato.pausa ? t("stato.pausa") : circa(restante(v)));
  else if (v.stato === "fatto") parti.push(t("onda.fatto", { tempo: durata(v.secondi) }), v.incerte != null && esperto() ? t("onda.incerte", { n: decimale(v.incerte * 100) }) : "");
  else if (v.stato === "attesa") parti.push(v.stima ? `${t("stato.attesa")} · ${circa(v.stima)}` : t("stato.attesa"));
  else if (v.stato === "annullato") parti.push(t("stato.annullato"));
  else parti.push(motivo(v));
  const altro = corrente() && corrente().id !== v.id;  // si guarda un altro file mentre Calam lavora: un clic per tornare
  $("#dida").replaceChildren(el("b", {}, senzaEstensione(v.nome)), el("span", { class: "tenue" }, parti.filter(Boolean).join(" · ")),
    altro ? el("button", { class: "collegamento piccolo", onclick: () => scegli(stato.scelta) }, t("onda.torna")) : "");
}
const minuscola = (x) => x.charAt(0).toLowerCase() + x.slice(1);  // «microfono e audio del PC»
function ondaDi(nome, n) {  // finché l'audio non è stato letto: una forma fissa per ogni file, ricavata dal nome
  let h = 2166136261;
  for (const c of nome) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  const r = () => ((h = Math.imul(h ^ (h >>> 15), 2246822507) ^ Math.imul(h ^ (h >>> 13), 3266489909)) >>> 0) / 4294967296;
  let livello = 0.5;
  return Array.from({ length: n }, () => {
    livello = Math.min(0.95, Math.max(0.2, livello + (r() - 0.5) * 0.35));
    return Math.round((0.25 + 0.75 * livello * (0.55 + 0.45 * r())) * 100);
  });
}

function motivo(v) {
  const noti = { illeggibile: "err.illeggibile", senza_audio: "err.senza_audio", memoria: "err.memoria", memoria_pc: "err.memoria_pc", modello_mancante: "err.modello", nessun_modello: "err.lingua_sconosciuta" };
  if (noti[v.codice]) return t(noti[v.codice], { lingua: lingua(v.lingua) });
  return v.messaggio || "";
}
const SOGLIA_DIFFICILE = 0.03;  // come in fiducia.py: da qui in su è incerto il file nel complesso, non solo qualche tratto
const orariTratti = (v) => (v.tratti || []).map(([a, b]) => `${orarioTesto(a)}–${orarioTesto(b)}`);
const soloTratti = (v) => v.avviso === "difficile" && v.incerte < SOGLIA_DIFFICILE && (v.tratti || []).length > 0;
function nomeAvviso(v) {  // «Ricontrolla 1 min»; se il tratto è uno solo la riga sotto dice qual è
  if (!soloTratti(v)) return t(`avviso.${v.avviso}`);
  const n = Math.max(1, Math.round(v.tratti.reduce((s, [a, b]) => s + b - a, 0) / 60));
  return t("avviso.tratti", { n });
}
/* L'avviso su un file fatto: il modello era poco sicuro (vedi fiducia.py). «lingua»: quasi tutto incerto, forse la
   lingua non è tra le sue; «difficile»: alcuni tratti incerti. */
function spiegaAvviso(v) {
  if (v.avviso === "lingua") return t("avviso.lingua.spiega");
  const tratti = orariTratti(v).join(", ");
  if (soloTratti(v)) return t("avviso.tratti.spiega", { tratti });
  return tratti ? t("avviso.difficile.tratti", { tratti }) : t("avviso.difficile.spiega");
}
function cellaStato(v) {
  switch (v.stato) {
    case "attesa": return [el("span", { class: "tenue" }, v.stima ? `${t("stato.attesa")} · ${circa(v.stima)}` : t("stato.attesa"))];
    case "corso": return stato.pausa
      ? [el("b", {}, t("stato.pausa")), el("span", { class: "tenue" }, ` · ${Math.round(frazione(v) * 100)}%`)]
      : v.fase === "persone"
        ? [el("b", {}, t("stato.persone")), el("span", { class: "tenue" }, ` · ${Math.round(frazione(v) * 100)}%`)]
        : [el("b", {}, `${Math.round(frazione(v) * 100)}%`), el("span", { class: "tenue" }, ` · ${circa(restante(v))}`)];
    case "fatto": return [el("span", { class: "pastiglia ok" }, t("stato.fatto", { tempo: durata(v.secondi) })),
      v.mancano > 0 && el("span", { class: "motivo avviso-riga", tabindex: 0, "data-spiega": t("avviso.mancano.spiega", { manca: durata(v.mancano), tutto: durata(v.durata) }) }, icona("avviso"), t("avviso.mancano")),
      v.avviso && el("span", { class: "motivo avviso-riga", tabindex: 0, "data-spiega": spiegaAvviso(v) }, icona("avviso"),
        soloTratti(v) && v.tratti.length === 1 ? el("span", {}, nomeAvviso(v), el("br"), orariTratti(v)[0]) : nomeAvviso(v)),
      v.avviso_persone && el("span", { class: "motivo avviso-riga", tabindex: 0, "data-spiega": t("persone.non_riuscito.spiega", { motivo: v.avviso_persone }) }, icona("avviso"), t("persone.non_riuscito"))].filter(Boolean);
    case "errore": return [el("span", { class: "pastiglia errore" }, t("stato.errore")), el("span", { class: "motivo" }, motivo(v))];
    case "saltato": return [el("span", { class: "pastiglia avviso" }, t("stato.saltato")), el("span", { class: "motivo" }, motivo(v))];
    case "annullato": return [el("span", { class: "pastiglia" }, t("stato.annullato"))];
  }
  return [];
}

/* Le lingue che si possono scegliere: quelle di Cohere, il modello di base, e le altre solo se c'è un modello che le
   conosce (Parakeet per le europee, Whisper per quasi tutte). Senza scelta la lingua è automatica: la riconosce Cohere. */
const ordinaLingue = (codici) => [...codici].sort((a, b) => lingua(a).localeCompare(lingua(b), linguaApp()));
function lingueDaScegliere() {
  const cohere = stato.info.lingue_cohere || [];
  const pronte = stato.modelli ? stato.modelli.lingue_pronte : cohere;
  const altre = (pronte === null ? LINGUE_SCELTA : pronte).filter((c) => !cohere.includes(c));
  return { principali: ordinaLingue(cohere), altre: ordinaLingue(altre) };
}
const maiuscola = (s) => s.charAt(0).toLocaleUpperCase(linguaApp()) + s.slice(1);
const spiegaLingue = () => t("lingua.spiega", { lingue: ordinaLingue(stato.info.lingue_cohere || []).map(lingua).join(", ") });
function sceltaLingua(v) {
  const s = el("select", { class: "lingua-scelta", "aria-label": t("lingua.di", { nome: v.nome }), "data-spiega": spiegaLingue(),
    onclick: (e) => e.stopPropagation(),
    onchange: (e) => {
      api.imposta_lingua(v.id, e.target.value || null).then((nuova) => {
        if (!nuova) return;
        Object.assign(v, nuova);
        disegnaCoda();
      });
    } });
  const { principali, altre } = lingueDaScegliere();
  const scelta = v.lingua_scelta && v.lingua;
  if (scelta && !principali.includes(scelta) && !altre.includes(scelta)) altre.unshift(scelta);
  const opzione = (c) => el("option", { value: c, selected: scelta === c }, lingua(c));
  s.append(el("option", { value: "", selected: !scelta }, t("lingua.auto")), el("hr"), ...principali.map(opzione));
  if (altre.length) s.append(el("hr"), ...altre.map(opzione));
  return s;
}

function sceltaModello(v) {
  const s = el("select", { class: "lingua-scelta modello-scelta solo-esperto", "aria-label": t("modello.di", { nome: v.nome }),
    onclick: (e) => e.stopPropagation(),
    onchange: (e) => api.imposta_modello(v.id, e.target.value || null).then((nuova) => { if (nuova) Object.assign(v, nuova); disegnaCoda(); }) });
  s.append(el("option", { value: "", selected: !v.modello_scelto }, t("modello.auto")), el("hr"));
  for (const x of stato.modelli?.righe || []) {
    if (v.lingua && x.codici && !x.codici.includes(v.lingua)) continue;  // solo i modelli che conoscono la lingua
    s.append(el("option", { value: x.nome, selected: v.modello_scelto === x.nome, disabled: x.dove === "manca" && v.modello_scelto !== x.nome },
      x.titolo + (x.dove === "manca" ? ` (${t("mod.da_scaricare")})` : "")));
  }
  return s;
}

const righe = new Map();
function disegnaRighe() {
  allinea($("#righe"), righe, (v) => {
    const nome = el("span", { class: "nome" });
    const presa = el("button", { class: "presa", "aria-label": t("riga.sposta", { nome: v.nome }), title: t("riga.sposta_titolo"),
      onpointerdown: (e) => trascinaRiga(e, v.id), onkeydown: (e) => tastiRiga(e, v.id), onclick: (e) => e.stopPropagation() }, icona("presa"));
    const c = { file: el("td", { class: "c-file" }, el("div", { class: "file-riga" }, presa, nome)), lingua: el("td"), durata: el("td", { class: "c-durata" }), stato: el("td"), azioni: el("td", { class: "azioni-riga" }) };
    const tr = el("tr", { onclick: () => scegli(v.id) }, c.file, c.lingua, c.durata, c.stato, c.azioni);
    return { el: tr, c, nome, chiaveAzioni: null, chiaveLingua: null };
  }, (v, x) => {
    const { c } = x;
    x.el.setAttribute("aria-selected", String(v.id === stato.scelta));
    x.el.className = [v.stato === "corso" && "attiva", v.id === stato.scelta && "in-vista",
      v.id === stato.trascinata && "trascinata", v.id === stato.nuova && "nuova"].filter(Boolean).join(" ");
    x.nome.textContent = v.nome; c.file.title = v.nome;

    // con l'avviso si può scegliere la lingua (o il modello) anche a file fatto: torna in attesa e si rifà
    const modificabile = ["attesa", "saltato", "annullato"].includes(v.stato) || (v.stato === "errore" && !["illeggibile", "senza_audio"].includes(v.codice) && !!v.durata)
      || (v.stato === "fatto" && !!v.avviso);
    const chiaveLingua = `${v.stato}:${v.avviso}:${v.lingua}:${v.lingua_scelta}:${v.titolo_motore}:${v.modello_scelto}:${linguaApp()}:`
      + (stato.modelli?.righe || []).map((x) => x.dove[0]).join("");
    if (x.chiaveLingua !== chiaveLingua) {  // la tendina si rifà solo se cambia qualcosa: resta aperta e a fuoco
      x.chiaveLingua = chiaveLingua;
      c.lingua.replaceChildren(...[
        modificabile ? sceltaLingua(v) : v.lingua ? lingua(v.lingua) : el("span", { class: "tenue" }, t("lingua.automatica")),
        modificabile && sceltaModello(v),
        v.titolo_motore && !modificabile && el("span", { class: "modello-riga solo-esperto" }, v.titolo_motore)].filter(Boolean));
    }
    c.durata.replaceChildren(v.durata ? durata(v.durata) : el("span", { class: "tenue" }, "—"));
    c.stato.replaceChildren(...cellaStato(v));
    if (x.statoPrima && x.statoPrima !== v.stato) rientra(c.stato, "cambia");
    x.statoPrima = v.stato;
    c.stato.title = ["errore", "saltato"].includes(v.stato) ? [motivo(v), esperto() && v.messaggio !== motivo(v) ? v.messaggio : ""].filter(Boolean).join(" · ") : "";

    const chiaveAzioni = `${v.stato}:${v.codice}:${(v.uscite || []).length}:${v.avviso}:${v.persone || 0}`;
    if (x.chiaveAzioni !== chiaveAzioni) {  // le azioni si rifanno solo quando cambia lo stato: il fuoco resta
      x.chiaveAzioni = chiaveAzioni;
      const fermo = (f) => (e) => { e.stopPropagation(); f(e); };
      const togli_ = el("button", { class: "togli", title: t("riga.togli"), "aria-label": t("riga.togli_nome", { nome: v.nome }), onclick: fermo(() => togli(v.id)) }, icona("x"));
      const uscita = v.uscite && v.uscite[0];
      let azioni = [];
      if (v.stato === "fatto" && uscita) azioni = [
        el("button", { class: "collegamento", onclick: fermo(() => api.apri(testoDaAprire(v))) }, t("riga.apri")),
        v.persone > 0 && el("button", { class: "icona-azione", title: `${t("persone.titolo")} · ${t("persone.n", { n: v.persone })}`, "aria-label": `${t("persone.titolo")} · ${t("persone.n", { n: v.persone })}`, onclick: fermo(() => apriPersone(v.id)) }, icona("persone")),
        el("button", { class: "icona-azione", title: t("riga.cartella"), "aria-label": t("riga.cartella"), onclick: fermo(() => api.mostra_nella_cartella(uscita)) }, icona("cartella")),
        el("button", { class: "icona-azione", title: t("testo.copia"), "aria-label": t("testo.copia"), onclick: fermo((e) => copia(v.id, e.currentTarget)) }, icona("copia")),
        togli_];
      else if (v.stato === "corso") azioni = [el("button", { class: "collegamento", onclick: fermo(() => api.annulla(v.id)) }, t("riga.annulla"))];
      else if (["errore", "saltato", "annullato"].includes(v.stato)) azioni = [
        v.codice === "modello_mancante"
          ? el("button", { class: "collegamento", onclick: fermo(() => vai("modelli")) }, t("riga.modelli"))
          : el("button", { class: "collegamento", onclick: fermo(() => riprova(v.id)) }, t("riga.riprova")),
        togli_];
      else azioni = [togli_];
      c.azioni.replaceChildren(el("span", { class: "azioni" }, ...azioni));
    }
  });
}
const testoDaAprire = (v) => v.uscite.find((u) => u.endsWith(".txt") && !u.endsWith(" - orari.txt")) || v.uscite[0];

/* Spostare una riga: con il mouse dalla presa (i sei puntini), o con le frecce quando la presa ha il fuoco. */
const calmo = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const SCIVOLA = { duration: 220, easing: "cubic-bezier(.2, .8, .2, 1)" };
/* Cambia l'ordine e fa scivolare le altre righe dal posto di prima a quello nuovo (le misure prima e dopo). */
function riordina(id, a, ferma) {
  const corpo = $("#righe");
  const prima = new Map([...corpo.children].map((r) => [r, r.getBoundingClientRect().top]));
  const [voce] = stato.voci.splice(stato.voci.findIndex((v) => v.id === id), 1);
  stato.voci.splice(a, 0, voce);
  disegnaCoda();
  if (calmo()) return;
  for (const r of corpo.children) {
    if (r === ferma || !prima.has(r)) continue;
    r.getAnimations().forEach((x) => x.cancel());
    const dy = prima.get(r) - r.getBoundingClientRect().top;
    if (Math.abs(dy) > 0.5) r.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], SCIVOLA);
  }
}
function trascinaRiga(e, id) {
  if (e.button !== 0) return;
  e.preventDefault();
  const riga = righe.get(id)?.el;
  if (!riga) return;
  const da = stato.voci.findIndex((v) => v.id === id);
  const corpo = $("#righe"), tabella = corpo.closest("table");
  // tutte le misure in punti dalla cima della tabella, senza le trasformazioni. Le altre righe: offsetTop (non contano
  // le animazioni). Quella presa no: sollevata diventa "position: relative" e il suo offsetTop cambierebbe riferimento.
  let spinta = 0;
  const posto = (r) => r === riga ? riga.getBoundingClientRect().top - spinta - tabella.getBoundingClientRect().top : r.offsetTop;
  const partenza = e.clientY, sopra0 = posto(riga);
  let cambiato = false, y = partenza;
  stato.trascinata = id;
  document.body.classList.add("spostando");
  disegnaCoda();
  // la riga segue il puntatore, ma non esce dalla tabella
  const posa = () => {
    const primo = corpo.firstElementChild, ultimo = corpo.lastElementChild, alta = riga.offsetHeight;
    const cima = Math.min(Math.max(sopra0 + y - partenza, posto(primo)), posto(ultimo) + ultimo.offsetHeight - alta);
    // a pixel interi dello schermo: con lo schermo al 125% o al 150% le celle a mezzo pixel mostrano righine tra loro
    spinta = Math.round((cima - posto(riga)) * devicePixelRatio) / devicePixelRatio;
    riga.style.transform = `translateY(${spinta}px)`;
    return cima + alta / 2;
  };
  const muovi = (m) => {
    y = m.clientY;
    const centro = posa();
    // il posto nuovo: quante altre righe hanno il centro sopra il centro di quella presa
    const altre = [...corpo.children].filter((r) => r !== riga);
    const a = altre.filter((r) => posto(r) + r.offsetHeight / 2 < centro).length;
    if (a === stato.voci.findIndex((v) => v.id === id)) return;
    cambiato = true;
    riordina(id, a, riga);
    posa();
  };
  const fine = () => {
    removeEventListener("pointermove", muovi);
    removeEventListener("pointerup", fine);
    removeEventListener("pointercancel", fine);
    removeEventListener("blur", fine);
    document.body.classList.remove("spostando");
    const lascia = () => { if (stato.trascinata === id) { stato.trascinata = null; disegnaCoda(); } };
    if (cambiato && stato.voci.findIndex((v) => v.id === id) !== da) api.sposta(id, stato.voci.findIndex((v) => v.id === id));
    const resto = riga.style.transform;
    riga.style.transform = "";
    if (calmo() || !resto) return lascia();
    // si posa al suo posto, poi torna una riga come le altre
    riga.animate([{ transform: resto }, { transform: "none" }], SCIVOLA).finished.then(lascia, lascia);
    setTimeout(lascia, SCIVOLA.duration + 200);  // con la finestra nascosta le animazioni si fermano: la riga non resta sollevata
  };
  // sulla finestra e non sulla presa: la riga si sposta nel documento mentre la si trascina
  addEventListener("pointermove", muovi);
  addEventListener("pointerup", fine);
  addEventListener("pointercancel", fine);
  addEventListener("blur", fine);
}
function tastiRiga(e, id) {
  const passo = e.key === "ArrowUp" ? -1 : e.key === "ArrowDown" ? 1 : 0;
  if (!passo) return;
  e.preventDefault();
  const da = stato.voci.findIndex((v) => v.id === id), a = da + passo;
  if (a < 0 || a >= stato.voci.length) return;
  const voce = stato.voci[da];
  riordina(id, a);
  api.sposta(id, a);
  righe.get(id)?.c.file.querySelector(".presa").focus();
  annuncia(t("riga.spostata", { nome: voce.nome, posto: a + 1, totale: stato.voci.length }));
}

/* --- il testo -------------------------------------------------------------------------------------------------------- */
const testi = new Map();     // id → testo già letto dal file
const parziali = new Map();  // id → [[secondi, testo], …] mentre il file è in corso
let testoDi = null;          // chiave di quello che è mostrato
function voceDelTesto() {
  return inVista() || [...stato.voci].reverse().find((x) => x.stato === "fatto");
}
function paragrafo(orario, testo, chi) {
  return el("p", {}, orario != null && el("span", { class: "orario" }, orario), chi && el("span", { class: "chi" }, chi), el("span", { class: "frase" }, testo));
}
/* Chi parla: al posto del testo, l'elenco delle persone di un file fatto, per dare i nomi e unire chi è la stessa. */
let personeDi = null;  // id del file di cui si guardano le persone
function apriPersone(id) {
  if (stato.scelta !== id) { stato.scelta = id; disegnaCoda(); }
  personeDi = id; testoDi = null; disegnaTesto();
}
function chiudiPersone() { personeDi = null; testoDi = null; disegnaTesto(); }
async function disegnaPersone(v, scritto) {
  scritto.replaceChildren(el("div", { class: "vuoto" }, t("persone.leggo")));
  const d = await api.persone(v.id);
  if (personeDi !== v.id) return;
  if (!d) return scritto.replaceChildren(el("div", { class: "vuoto" }, t("persone.perso")), el("p", {}, el("button", { class: "collegamento piccolo", onclick: chiudiPersone }, t("persone.chiudi"))));
  const base = (k) => `${d.parola} ${k + 1}`;
  const nomeDi = (k) => (campi.get(k)?.value || "").trim() || base(k);
  const campi = new Map(), tendine = new Map(), minuti = new Map();
  const righe = d.righe.map((r) => {
    const k = r.persona;
    const campo = el("input", { type: "text", maxlength: 60, value: d.nomi[String(k)] || "", placeholder: base(k), "aria-label": `${t("persone.nome")} · ${base(k)}`, oninput: () => aggiornaTendine() });
    const tendina = el("select", { "aria-label": `${t("persone.stessa")} · ${base(k)}`, onchange: () => aggiornaTendine() });
    campi.set(k, campo); tendine.set(k, tendina);
    minuti.set(k, el("span", { class: "tenue" }, t("persone.parla", { tempo: durata(r.secondi) })));
    return el("article", { class: "persona", "data-persona": k },
      el("div", { class: "persona-testa" }, el("span", { class: "persona-numero" }, String(k + 1)), campo,
        minuti.get(k)),
      r.esempio ? el("p", { class: "persona-esempio" }, r.inizio != null && el("span", { class: "orario" }, orarioTesto(r.inizio)), linguaApp() === "en" ? `“${r.esempio}”` : `«${r.esempio}»`) : null,
      el("label", { class: "persona-stessa" }, t("persone.stessa"), " ", tendina));
  });
  let prima = true;  // la prima volta le tendine prendono le unioni salvate, poi quello che si sceglie
  function aggiornaTendine() {
    for (const [k, tendina] of tendine) {
      const scelto = prima ? (d.uniti[String(k)] != null ? String(d.uniti[String(k)]) : "") : tendina.value;
      tendina.replaceChildren(el("option", { value: "" }, t("persone.nessuna")),
        ...d.righe.filter((r) => r.persona !== k).map((r) => el("option", { value: String(r.persona) }, nomeDi(r.persona))));
      tendina.value = scelto;
      const unita = tendina.value !== "";
      campi.get(k).disabled = unita;
      campi.get(k).closest(".persona").classList.toggle("unita", unita);
    }
    prima = false;
  }
  aggiornaTendine();
  const esito = el("span", { class: "tenue", role: "status" });
  const salva = el("button", { class: "btn primario", onclick: async () => {
    const nomi = {}, uniti = {};
    for (const [k, campo] of campi) if (campo.value.trim()) nomi[k] = campo.value.trim();
    for (const [k, tendina] of tendine) if (tendina.value !== "") uniti[k] = Number(tendina.value);
    salva.disabled = true; esito.textContent = t("persone.salvo");
    const r = await api.imposta_persone(v.id, nomi, uniti);
    salva.disabled = false;
    if (!r.ok) { esito.textContent = t("persone.errore", { messaggio: motivoRiscrittura(r) }); return; }
    d.nomi = Object.fromEntries(Object.entries(nomi).map(([k, x]) => [String(k), x])); d.uniti = uniti;
    dimentica(v.id);
    esito.textContent = t("persone.fatto") + (r.mancano ? ` ${t("persone.mancano", { n: r.mancano })}` : "");
    const nuovo = await api.persone(v.id);
    if (nuovo && personeDi === v.id) { d.paragrafi = nuovo.paragrafi; disegnaParagrafi(); }
  } }, t("persone.salva"));

  /* Chi dice cosa: ogni paragrafo con il nome di chi lo dice, da cambiare se il riconoscimento ha sbagliato. */
  const elenco = el("div", { class: "chi-dice-elenco" });
  const esitoCambi = el("span", { class: "tenue", role: "status" });
  const annulla = el("button", { class: "collegamento piccolo", onclick: () => correggi(() => api.annulla_cambio(v.id)) }, t("persone.annulla"));
  async function correggi(chiamata) {
    $$("select, button", elenco.parentNode).forEach((x) => (x.disabled = true));
    esitoCambi.textContent = t("persone.salvo");
    const r = await chiamata();
    if (personeDi !== v.id) return;
    if (!r.ok) { esitoCambi.textContent = t("persone.errore", { messaggio: motivoRiscrittura(r) }); disegnaParagrafi(); return; }
    dimentica(v.id);
    Object.assign(d, { righe: r.persone.righe, paragrafi: r.persone.paragrafi, cambi: r.persone.cambi });
    for (const x of d.righe) minuti.get(x.persona)?.replaceChildren(t("persone.parla", { tempo: durata(x.secondi) }));
    esitoCambi.textContent = t("persone.corretto");
    disegnaParagrafi();
  }
  function disegnaParagrafi() {
    const vere = d.righe.map((x) => x.persona).filter((k) => d.uniti[String(k)] == null);
    const nome = (k) => (d.nomi[String(k)] || "").trim() || base(k);
    let prima = null;
    elenco.replaceChildren(...(d.paragrafi || []).map((par) => {
      const scelta = el("select", { class: "chi-scelta", "aria-label": `${t("persone.chi_dice")} · ${orarioTesto(par.inizio)}`,
        onchange: () => correggi(() => api.cambia_persona(v.id, par.inizio, par.fine, Number(scelta.value))) },
        vere.map((k) => el("option", { value: String(k) }, nome(k))));
      scelta.value = String(par.persona);
      const segue = par.persona === prima;  // stessa persona del paragrafo prima: il nome resta in secondo piano
      prima = par.persona;
      return el("p", { class: `chi-dice-riga${segue ? " segue" : ""}` },
        el("span", { class: "orario" }, orarioTesto(par.inizio)), scelta, el("span", { class: "frase" }, par.testo));
    }));
    annulla.hidden = !d.cambi; annulla.disabled = false;
  }
  disegnaParagrafi();

  scritto.replaceChildren(el("div", { class: "persone" },
    el("p", { class: "persone-sotto" }, t("persone.sotto")), ...righe,
    el("div", { class: "persone-piede" }, salva, el("button", { class: "collegamento piccolo", onclick: chiudiPersone }, t("persone.chiudi")), esito),
    d.paragrafi?.length ? el("section", { class: "chi-dice" },
      el("h3", {}, t("persone.chi_dice")),
      el("p", { class: "persone-sotto" }, t("persone.chi_dice.sotto")),
      el("div", { class: "chi-dice-esito" }, annulla, esitoCambi), elenco) : null));
  scritto.scrollTop = 0;
}
function disegnaTesto() {
  const v = voceDelTesto();
  const scritto = $("#scritto");
  const blocchi = v && v.stato === "corso" ? parziali.get(v.id) : null;
  const persone = !!(v && v.stato === "fatto" && v.persone > 0);
  if (personeDi && (!persone || personeDi !== v.id)) personeDi = null;
  const chiave = !v ? "" : personeDi === v.id ? `${v.id}:persone` : `${v.id}:${v.stato}:${revisioni.has(v.id)}:${!!blocchi}`;
  $("#testo-di").textContent = v ? `${senzaEstensione(v.nome)}${v.lingua ? " · " + lingua(v.lingua) : ""}` : "";
  $("#copia-testo").disabled = !(v && v.stato === "fatto");
  $("#persone-testo").hidden = !persone;
  $("#persone-testo").setAttribute("aria-pressed", String(persone && personeDi === v.id));
  scritto.classList.toggle("in-corso", !!blocchi && !stato.pausa);
  disegnaPiedeTesto(v);

  if (blocchi) {  // in diretta: tocca solo i paragrafi cambiati
    if (testoDi !== chiave) { chiudiRevisione(null); scritto.replaceChildren(); testoDi = chiave; }
    const vicino = scritto.scrollHeight - scritto.scrollTop - scritto.clientHeight < 60;
    const nuovi = [];
    blocchi.forEach(([s, x], k) => {
      const p = scritto.children[k];
      if (!p) { const q = paragrafo(orarioTesto(s), x); nuovi.push(q); scritto.append(q); return; }
      const frase = p.lastChild, prima = frase.textContent;
      if (prima === x) return;
      // le parole nuove in coda al paragrafo affiorano come inchiostro; se il paragrafo è cambiato si riscrive
      if (prima && x.startsWith(prima)) frase.append(el("span", { class: "affiora" }, x.slice(prima.length)));
      else frase.textContent = x;
    });
    entrano(nuovi);
    while (scritto.children.length > blocchi.length) scritto.lastChild.remove();
    if (vicino) scritto.scrollTop = scritto.scrollHeight;
    return;
  }
  if (testoDi === chiave) return;
  testoDi = chiave;
  chiudiRevisione(v && v.stato === "fatto" && personeDi !== v.id ? v.id : null);
  const vuoto = (msg) => scritto.replaceChildren(el("div", { class: "vuoto" }, msg));
  if (!v) return vuoto(t("testo.qui"));
  if (v.stato !== "fatto") {
    return vuoto(v.stato === "errore" ? t("testo.errore", { motivo: motivo(v) })
      : v.stato === "saltato" ? motivo(v)
      : v.stato === "annullato" ? t("testo.annullato")
      : v.stato === "corso" ? t("testo.scrivo")
      : t("testo.dopo"));
  }
  if (personeDi === v.id) return disegnaPersone(v, scritto);
  if (!revisioni.has(v.id)) {
    vuoto(t("testo.apro"));
    api.revisione(v.id).then(async (r) => {
      if (!r) testiConOrari.set(v.id, await api.testo(v.id, true));  // trascritto da una versione vecchia
      revisioni.set(v.id, r); testoDi = null; disegnaTesto();
    });
    return;
  }
  const r = revisioni.get(v.id);
  let paragrafi = r?.paragrafi;
  if (!r) {
    const testo = testiConOrari.get(v.id);
    if (testo === null) return vuoto(t("testo.manca"));
    paragrafi = paragrafiDalFile(testo || "", v);
  }
  if (!paragrafi.length) return vuoto(t("testo.vuoto"));
  apriRevisione({ id: v.id, durata: v.durata, paragrafi, incerti: r?.incerti || 0, correggibile: !!r });
}
/* I paragrafi nuovi entrano uno dopo l'altro, dall'alto, come scritti a mano. */
function entrano(paragrafi) {
  paragrafi.forEach((p, k) => {
    p.classList.add("entra");
    p.style.animationDelay = `${Math.min(k, 13) * 45}ms`;
    const finito = (e) => {  // anche le parole che affiorano dentro mandano animationend: conta solo il paragrafo
      if (e.target !== p) return;
      p.classList.remove("entra"); p.style.animationDelay = "";
      p.removeEventListener("animationend", finito);
    };
    p.addEventListener("animationend", finito);
  });
}
function disegnaPiedeTesto(v) {
  const piede = $("#piede-testo");
  if (v && rev.esito && rev.vista?.id === v.id) {  // dopo una correzione: com'è andata, e «Annulla»
    const chiave = `esito:${linguaApp()}:${rev.esito.testo}:${rev.esito.annullabile}`;
    if (piede.dataset.chiave === chiave) return;
    piede.dataset.chiave = chiave;
    const annulla = rev.esito.annullabile && el("button", { class: "collegamento piccolo", onclick: annullaCorrezione }, t("testo.annulla_correzione"));
    piede.replaceChildren(el("span", { class: "piede-esito", role: "status" }, rev.esito.testo), ...(annulla ? [" · ", annulla] : []));
    return;
  }
  const chiave = `${linguaApp()}:${v ? v.id + v.stato + (v.uscite || []).length : ""}:${stato.info.cartella_uscita}:${(stato.info.formati || []).join()}`;
  if (piede.dataset.chiave === chiave) return;
  piede.dataset.chiave = chiave;
  if (v && v.stato === "fatto" && v.uscite?.length) {
    const primo = testoDaAprire(v);
    piede.replaceChildren(t("testo.salvato"), " ",
      el("button", { class: "collegamento piccolo", title: primo, onclick: () => api.mostra_nella_cartella(primo) }, nomeFile(primo)),
      v.uscite.length > 1 ? ` ${t("testo.altri", { n: v.uscite.length - 1 })}` : "");
  } else {
    const formati = (stato.info.formati || ["txt"]).map((f) => t(`formato.${f}.breve`)).join(", ");
    piede.textContent = stato.info.cartella_uscita ? t("testo.dove_cartella", { formati, cartella: stato.info.cartella_uscita }) : t("testo.dove_accanto", { formati });
  }
}

/* --- rivedere il testo: cerca e sostituisci, tratti incerti, correzioni, ascolto -------------------------------------- */
/* Dei file trascritti da questa versione Calam tiene le parole con gli orari (revisione.py): il pannello le mostra a
   paragrafi, segna i tratti in cui il modello era poco sicuro, fa cercare, sostituire e correggere (testo, orari e
   sottotitoli si riscrivono, con «Annulla» per l'ultima correzione) e riascoltare da un paragrafo. Dei file più vecchi
   resta il testo del file: si cerca e, se ha gli orari, si riascolta. Gli strumenti si vedono quando servono: la lente
   apre la ricerca, la matita la correzione. */
const revisioni = new Map();   // id → { paragrafi, incerti }, o null per i file senza archivio
const testiConOrari = new Map();   // id → il testo di quei file, con gli orari se ci sono (`testi` è quello da copiare)
const rev = { vista: null, aperta: false, cerca: "", con: "", attuale: 0, trovati: [], sostituisci: false,
  correggi: false, modifica: null, tratto: -1, esito: null };
function dimentica(id) { testi.delete(id); testiConOrari.delete(id); revisioni.delete(id); }

const testoDel = (par) => par.pezzi.map((x) => x[0]).join("");
const secondiDi = (orario) => orario.split(":").reduce((s, x) => s * 60 + Number(x), 0);
function paragrafiDalFile(testo, v) {
  return testo.split(/\n+/).filter((r) => r.trim()).map((r) => {
    const m = r.match(/^\[(\d{1,2}:\d{2}(?::\d{2})?)\]\s+(.*)$/);
    const [inizio, resto] = m ? [secondiDi(m[1]), m[2]] : [null, r];
    const n = v.persone > 0 ? resto.match(/^([^:\n]{1,60}):\s(.*)$/) : null;  // «Persona 1: …»
    return { inizio, fine: null, chi: n ? n[1] : null, pezzi: [[n ? n[2] : resto, false]] };
  });
}
const perRegola = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
function trovaIn(testo, q) {
  if (!q) return [];
  const re = new RegExp(perRegola(q), "giu"), fuori = [];
  for (let m; (m = re.exec(testo));) fuori.push([m.index, m.index + m[0].length]);
  return fuori;
}
/* la frase di un paragrafo: i pezzi incerti sottolineati, quello che si cerca evidenziato */
function fraseCon(pezzi, segni) {
  const nodi = [];
  let pos = 0;
  for (const [testo, incerto] of pezzi) {
    const fine = pos + testo.length, dentro = [];
    let i = pos;
    for (const [a, b, ora] of segni) {
      if (b <= pos || a >= fine) continue;
      const da = Math.max(a, pos), a2 = Math.min(b, fine);
      if (da > i) dentro.push(testo.slice(i - pos, da - pos));
      dentro.push(el("mark", { class: ora ? "trovato ora" : "trovato" }, testo.slice(da - pos, a2 - pos)));
      i = a2;
    }
    if (i < fine) dentro.push(testo.slice(i - pos));
    nodi.push(incerto ? el("span", { class: "incerto", "data-spiega": t("testo.incerto.spiega") }, ...dentro) : dentro);
    pos = fine;
  }
  return nodi.flat();
}

function apriRevisione(vista) {
  const stesso = rev.vista?.id === vista.id;
  if (!stesso) chiudiRevisione(null);
  rev.vista = vista;
  if (rev.modifica != null && rev.modifica >= vista.paragrafi.length) rev.modifica = null;
  $("#strumenti-testo").hidden = false;
  $("#correggi-testo").hidden = !vista.correggibile;
  disegnaRevisione(!stesso);
}
function chiudiRevisione(tenere) {
  if (rev.vista && rev.vista.id === tenere) return;
  if (suono.id && suono.id !== tenere) smetti();
  Object.assign(rev, { vista: null, aperta: false, cerca: "", attuale: 0, trovati: [], sostituisci: false, correggi: false,
    modifica: null, tratto: -1, esito: null });
  $("#strumenti-testo").hidden = true;
  $("#cerca").hidden = $("#correggo").hidden = $("#incerti-testo").hidden = true;
  $("#cerca-testo").setAttribute("aria-pressed", "false");
  $("#correggi-testo").setAttribute("aria-pressed", "false");
}

function disegnaRevisione(daCapo = false) {
  const vista = rev.vista, scritto = $("#scritto");
  if (!vista) return;
  const sopra = scritto.scrollTop;
  const q = rev.aperta ? rev.cerca.trim() : "";
  rev.trovati = [];
  const segni = vista.paragrafi.map((par, k) => {
    const s = trovaIn(testoDel(par), q);
    s.forEach(([a, b], n) => rev.trovati.push({ k, n, a, b }));
    return s;
  });
  if (rev.attuale >= rev.trovati.length) rev.attuale = 0;
  const ora = rev.trovati[rev.attuale];
  const nodi = [];
  vista.paragrafi.forEach((par, k) => {
    const chi = par.chi && el("span", { class: "chi" }, par.chi);
    if (rev.modifica === k) return nodi.push(riquadroModifica(par, k, chi));
    const suona = suono.id === vista.id && suono.k === k;
    const orario = par.inizio == null ? null : el("button", { class: "orario ascolta", "aria-label": `${t("testo.ascolta")} · ${orarioTesto(par.inizio)}`,
      "data-spiega": t("testo.ascolta"), onclick: (e) => { e.stopPropagation(); ascolta(k); } }, icona(suona && suono.suona ? "pausa" : "avvia"), orarioTesto(par.inizio));
    const classi = [suona && "suona", rev.correggi && vista.correggibile && "da-correggere"].filter(Boolean).join(" ");
    // in correzione ogni paragrafo si raggiunge con Tab e si apre con Invio, come con un clic
    const tasti = rev.correggi && vista.correggibile ? { tabindex: 0, "aria-describedby": "correggo",
      onkeydown: (e) => { if (e.target === e.currentTarget && (e.key === "Enter" || e.key === "F2")) { e.preventDefault(); iniziaModifica(k); } } } : {};
    nodi.push(el("p", { class: classi || null, "data-k": k, ...tasti, onclick: (e) => cliccaParagrafo(e, k), ondblclick: () => vista.correggibile && iniziaModifica(k) },
      orario, chi, el("span", { class: "frase" }, ...fraseCon(par.pezzi, segni[k].map(([a, b], n) => [a, b, !!ora && ora.k === k && ora.n === n])))));
    if (suona) nodi.push(lettore());
  });
  scritto.replaceChildren(...nodi);
  if (daCapo) { entrano(nodi.filter((n) => n.tagName === "P").slice(0, 14)); scritto.scrollTop = 0; } else scritto.scrollTop = sopra;
  aggiornaCerca(); aggiornaIncerti(); aggiornaCorreggo(); disegnaPiedeTesto(voceDelTesto());
}
function cliccaParagrafo(e, k) {
  if (rev.correggi && rev.vista.correggibile) return iniziaModifica(k);
  if (e.target.closest(".incerto") && !getSelection().toString()) ascolta(k);  // un tratto incerto: si riascolta
}

/* un pulsante piccolo con la sola icona: il nome lo dice la spiegazione */
const mini = (nome, chiave, fai, classe = "") => el("button", { class: `mini ${classe}`.trim(), "aria-label": t(chiave), "data-spiega": t(chiave), onclick: fai }, icona(nome));

/* --- cerca e sostituisci --- */
let barraCerca = null;
function costruisciCerca() {
  const campo = el("input", { type: "search", class: "cerca-campo", placeholder: t("testo.cerca"), "aria-label": t("testo.cerca"),
    oninput: () => { rev.cerca = campo.value; rev.attuale = 0; disegnaRevisione(); mostraTrovato(); },
    onkeydown: (e) => {
      if (e.key === "Enter") { e.preventDefault(); vaiTrovato(e.shiftKey ? -1 : 1); }
      else if (e.key === "Escape") { e.preventDefault(); chiudiCerca(); }
    } });
  const con = el("input", { type: "text", class: "cerca-campo", placeholder: t("testo.sostituisci_con"), "aria-label": t("testo.sostituisci_con"),
    oninput: () => { rev.con = con.value; },
    onkeydown: (e) => { if (e.key === "Escape") { e.preventDefault(); chiudiCerca(); } else if (e.key === "Enter") { e.preventDefault(); sostituisci(false); } } });
  const conta = el("span", { class: "cerca-conta", role: "status" });
  const su = mini("su", "testo.precedente", () => vaiTrovato(-1)), giu = mini("giu", "testo.successivo", () => vaiTrovato(1));
  const apriSost = el("button", { class: "collegamento piccolo cerca-apri", "aria-expanded": "false", "data-spiega": t("testo.sostituisci.spiega"),
    onclick: () => { rev.sostituisci = true; aggiornaCerca(); con.focus(); } }, t("testo.sostituisci_apri"));
  const questo = el("button", { class: "btn", "data-spiega": t("testo.questo.spiega"), onclick: () => sostituisci(false) }, t("testo.questo"));
  const tutti = el("button", { class: "btn", "data-spiega": t("testo.tutti.spiega"), onclick: () => sostituisci(true) });
  const fila2 = el("div", { class: "cerca-sost" },
    el("div", { class: "cerca-fila" }, el("label", { class: "cerca-casella" }, el("span", { class: "cerca-freccia", "aria-hidden": "true" }, "→"), con),
      mini("x", "testo.chiudi_sostituisci", () => { rev.sostituisci = false; aggiornaCerca(); barraCerca.campo.focus(); })),
    el("div", { class: "cerca-azioni" }, questo, tutti));
  const nodo = el("div", { class: "cerca-dentro" },
    el("div", { class: "cerca-fila" }, el("label", { class: "cerca-casella" }, icona("lente"), campo, conta), su, giu,
      mini("x", "testo.chiudi_cerca", chiudiCerca)), apriSost, fila2);
  barraCerca = { nodo, campo, con, conta, su, giu, apriSost, questo, tutti, fila2 };
  $("#cerca").replaceChildren(nodo);
}
function apriCerca() {
  if (!rev.vista) return;
  if (!barraCerca) costruisciCerca();
  rev.aperta = true;
  $("#cerca").hidden = false;
  $("#cerca-testo").setAttribute("aria-pressed", "true");
  barraCerca.campo.focus(); barraCerca.campo.select();
  disegnaRevisione();
}
function chiudiCerca() {
  rev.aperta = false; rev.sostituisci = false;
  $("#cerca").hidden = true;
  $("#cerca-testo").setAttribute("aria-pressed", "false");
  disegnaRevisione();
  $("#cerca-testo").focus();
}
function aggiornaCerca() {
  if (!barraCerca || !rev.vista) return;
  const n = rev.trovati.length, q = rev.cerca.trim();
  const b = barraCerca;
  if (b.campo.value !== rev.cerca) b.campo.value = rev.cerca;
  b.conta.textContent = !q ? "" : n ? t("testo.di", { a: rev.attuale + 1, n }) : t("testo.nessuno");
  b.su.disabled = b.giu.disabled = n < 2;
  b.apriSost.hidden = !rev.vista.correggibile || rev.sostituisci;
  b.fila2.hidden = !(rev.sostituisci && rev.vista.correggibile);
  b.questo.disabled = b.tutti.disabled = !n;
  b.tutti.textContent = t("testo.tutti", { n });
}
function vaiTrovato(passo) {
  const n = rev.trovati.length;
  if (!n) return;
  rev.attuale = (rev.attuale + passo + n) % n;
  disegnaRevisione(); mostraTrovato();
}
function mostraTrovato() { $("#scritto mark.ora")?.scrollIntoView({ block: "center", behavior: calmo() ? "auto" : "smooth" }); }
async function sostituisci(tutti) {
  const q = rev.cerca.trim(), con = rev.con, vista = rev.vista;
  if (!q || !rev.trovati.length || !vista?.correggibile) return;
  let modifiche, quanti;
  if (tutti) {
    const re = new RegExp(perRegola(q), "giu");
    const toccati = [...new Set(rev.trovati.map((x) => x.k))];
    modifiche = toccati.map((k) => { const par = vista.paragrafi[k]; return [par.inizio, par.fine, testoDel(par).replace(re, () => con)]; });
    quanti = rev.trovati.length;
  } else {
    const x = rev.trovati[rev.attuale], par = vista.paragrafi[x.k], testo = testoDel(par);
    modifiche = [[par.inizio, par.fine, testo.slice(0, x.a) + con + testo.slice(x.b)]];
    quanti = 1;
  }
  if (await correggiTesto(modifiche, t("testo.sostituiti", { n: quanti }))) mostraTrovato();
}

/* --- tratti incerti: sotto il titolo, quanti sono, con le frecce per andarci --- */
function trattiIncerti() {
  const inizi = [];
  let prima = false;
  rev.vista.paragrafi.forEach((par, k) => par.pezzi.forEach(([, incerto], j) => { if (incerto && !prima) inizi.push([k, j]); prima = incerto; }));
  return inizi;
}
function aggiornaIncerti() {
  const box = $("#incerti-testo"), vista = rev.vista;
  const n = vista && !rev.correggi ? vista.incerti : 0;
  box.hidden = !n;
  if (!n) return;
  const vai = (passo) => {
    const inizi = trattiIncerti();
    if (!inizi.length) return;
    rev.tratto = (rev.tratto + passo + inizi.length) % inizi.length;
    const [k, j] = inizi[rev.tratto];
    const pezzo = $$(`#scritto p[data-k="${k}"] .incerto`)[0] || $(`#scritto p[data-k="${k}"]`);
    pezzo?.scrollIntoView({ block: "center", behavior: calmo() ? "auto" : "smooth" });
    pezzo?.classList.remove("lampo"); void pezzo?.offsetWidth; pezzo?.classList.add("lampo");
    annuncia(t("testo.tratto", { a: rev.tratto + 1, n: inizi.length }));
    return j;
  };
  box.replaceChildren(
    el("button", { class: "incerti-vai", "data-spiega": t("testo.incerti.spiega"), onclick: () => vai(1) }, icona("avviso"), t("testo.incerti", { n })),
    el("button", { class: "mini", "aria-label": t("testo.tratto_prima"), "data-spiega": t("testo.tratto_prima"), onclick: () => vai(-1) }, icona("su")),
    el("button", { class: "mini", "aria-label": t("testo.tratto_dopo"), "data-spiega": t("testo.tratto_dopo"), onclick: () => vai(1) }, icona("giu")));
}

/* --- correggere a mano: la matita, poi un clic sul paragrafo (o un doppio clic, anche senza matita) --- */
function correggiSiNo(si) {
  if (!rev.vista?.correggibile) return;
  rev.correggi = si;
  if (!si) rev.modifica = null;
  $("#correggi-testo").setAttribute("aria-pressed", String(si));
  disegnaRevisione();
}
function aggiornaCorreggo() {
  const box = $("#correggo");
  box.hidden = !rev.correggi;
  if (!rev.correggi) return;
  box.replaceChildren(icona("matita"), el("span", {}, t(rev.modifica == null ? "testo.correggo" : "testo.correggo_uno")),
    el("button", { class: "btn", onclick: () => correggiSiNo(false) }, t("testo.fine")));
}
function iniziaModifica(k) {
  const aperto = $("#scritto .modifica .frase");
  if (aperto && rev.modifica !== k && aperto.textContent.trim() !== testoDel(rev.vista.paragrafi[rev.modifica]).trim()) return aperto.focus();  // prima salva o annulla
  if (rev.modifica === k) return;
  rev.correggi = true; rev.modifica = k;
  $("#correggi-testo").setAttribute("aria-pressed", "true");
  disegnaRevisione();
  const campo = $("#scritto .modifica .frase");
  if (campo) {
    campo.focus();
    const r = document.createRange(); r.selectNodeContents(campo); r.collapse(false);
    getSelection().removeAllRanges(); getSelection().addRange(r);
  }
}
function riquadroModifica(par, k, chi) {
  const salva = () => salvaModifica(k, campo.textContent);
  const campo = el("span", { class: "frase", contenteditable: "plaintext-only", spellcheck: "true", role: "textbox", "aria-multiline": "true",
    "aria-label": t("testo.modifica", { ora: par.inizio != null ? orarioTesto(par.inizio) : "" }),
    onkeydown: (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); salva(); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); annullaModifica(); }
    } }, testoDel(par));
  return el("div", { class: "modifica", "data-k": k },
    el("p", {}, par.inizio != null && el("span", { class: "orario" }, orarioTesto(par.inizio)), chi, campo),
    el("div", { class: "modifica-azioni" },
      el("button", { class: "btn", onclick: salva }, t("testo.salva")),
      el("button", { class: "btn", onclick: annullaModifica }, t("testo.annulla")),
      el("span", { class: "tenue" }, t("testo.tasti_modifica"))));
}
function annullaModifica() { const k = rev.modifica; rev.modifica = null; disegnaRevisione(); tornaAlParagrafo(k); }
/* chiuso il riquadro il fuoco torna sul suo paragrafo: con la tastiera si va avanti da lì */
function tornaAlParagrafo(k) { if (rev.correggi && k != null) $(`#scritto p[data-k="${k}"]`)?.focus({ preventScroll: true }); }
function salvaModifica(k, nuovo) {
  const par = rev.vista.paragrafi[k];
  nuovo = nuovo.replace(/\s+/g, " ").trim();
  if (nuovo === testoDel(par).replace(/\s+/g, " ").trim()) return annullaModifica();
  return correggiTesto([[par.inizio, par.fine, nuovo]], t("testo.corretto"));
}
/* perché i file non si sono riscritti: di solito uno è aperto in Word */
const motivoRiscrittura = (r) => (r.codice === "aperto" ? t("testo.file_aperto", { nome: r.file }) : r.messaggio || "");
async function correggiTesto(modifiche, messaggio) {
  const vista = rev.vista;
  const r = await api.correggi(vista.id, modifiche);
  return dopoCorrezione(vista, r, messaggio, true);
}
async function annullaCorrezione() {
  const vista = rev.vista;
  if (!vista) return;
  dopoCorrezione(vista, await api.annulla_correzione(vista.id), t("testo.rimesso"), false);
}
function dopoCorrezione(vista, r, messaggio, annullabile) {
  if (rev.vista !== vista) return false;
  if (!r.ok) {
    rev.esito = { testo: t("testo.errore_correzione", { messaggio: motivoRiscrittura(r) }), annullabile: false };
    disegnaPiedeTesto(voceDelTesto());
    return false;
  }
  dimentica(vista.id); revisioni.set(vista.id, r.revisione);
  Object.assign(vista, { paragrafi: r.revisione.paragrafi, incerti: r.revisione.incerti });
  const k = rev.modifica;
  rev.modifica = null;
  rev.esito = { testo: messaggio, annullabile };
  annuncia(messaggio);
  disegnaRevisione();
  tornaAlParagrafo(k);
  return true;
}

/* --- riascoltare: dal paragrafo in poi, a pezzi di qualche minuto in MP3 (ponte.ascolta) --- */
const suono = { audio: null, url: null, id: null, k: null, da: 0, pezzo: 300, durata: 0, suona: false, carica: false, errore: "",
  velocita: 1, nodo: null, parti: null };
const VELOCITA = [1, 1.25, 1.5, 2, 0.75];
function audio() {
  if (!suono.audio) {
    const a = new Audio();
    a.addEventListener("timeupdate", tempoAudio);
    a.addEventListener("ended", () => (suono.da + suono.pezzo < suono.durata - 0.5 ? caricaDa(suono.da + suono.pezzo) : fermaAlFondo()));
    a.addEventListener("play", () => { suono.suona = true; aggiornaLettore(); });
    a.addEventListener("pause", () => { suono.suona = false; aggiornaLettore(); });
    suono.audio = a;
  }
  return suono.audio;
}
function ascolta(k) {
  const vista = rev.vista, par = vista?.paragrafi[k];
  if (!par || par.inizio == null) return;
  if (suono.id === vista.id && suono.k === k && suono.url) return void (suono.suona ? suono.audio.pause() : suono.audio.play());
  suono.id = vista.id; suono.k = k; suono.durata = vista.durata || suono.durata;
  disegnaRevisione();
  suono.nodo?.scrollIntoView({ block: "nearest", behavior: calmo() ? "auto" : "smooth" });
  caricaDa(par.inizio);
}
async function caricaDa(sec) {
  const id = suono.id;
  suono.carica = true; suono.errore = ""; aggiornaLettore();
  const r = await api.ascolta(id, sec);
  if (suono.id !== id) return;
  suono.carica = false;
  if (!r.ok) { suono.errore = t("testo.audio_errore", { messaggio: r.messaggio || "" }); return aggiornaLettore(); }
  const byte = Uint8Array.from(atob(r.audio), (c) => c.charCodeAt(0));
  if (suono.url) URL.revokeObjectURL(suono.url);
  suono.url = URL.createObjectURL(new Blob([byte], { type: r.tipo || "audio/mpeg" }));
  Object.assign(suono, { da: r.da, pezzo: r.pezzo, durata: r.durata || suono.durata });
  const a = audio();
  a.src = suono.url; a.playbackRate = suono.velocita;
  try { await a.play(); } catch { aggiornaLettore(); }
}
function tempoAudio() {
  const ora = suono.da + suono.audio.currentTime, vista = rev.vista;
  if (vista && vista.id === suono.id) {
    let k = 0;
    vista.paragrafi.forEach((par, i) => { if (par.inizio != null && par.inizio <= ora + 0.05) k = i; });
    if (k !== suono.k && rev.modifica == null) segui(k);
  }
  aggiornaLettore();
}
/* il paragrafo che si sente: evidenziato, con il lettore sotto; il testo lo segue se lo si stava guardando */
function segui(k) {
  const prima = $(`#scritto p[data-k="${suono.k}"]`), dopo = $(`#scritto p[data-k="${k}"]`);
  const visto = prima && inVistaNelTesto(prima);
  suono.k = k;
  if (!dopo) return disegnaRevisione();
  prima?.classList.remove("suona");
  prima?.querySelector(".ascolta use")?.setAttribute("href", "#i-avvia");
  dopo.classList.add("suona");
  dopo.after(lettore());
  if (visto) dopo.scrollIntoView({ block: "nearest", behavior: calmo() ? "auto" : "smooth" });
  aggiornaLettore();
}
function inVistaNelTesto(n) {
  const a = n.getBoundingClientRect(), b = $("#scritto").getBoundingClientRect();
  return a.bottom > b.top && a.top < b.bottom;
}
function salta(sec) {
  sec = Math.max(0, Math.min(sec, Math.max(0, suono.durata - 1)));
  if (suono.url && sec >= suono.da && sec < suono.da + suono.pezzo) suono.audio.currentTime = sec - suono.da;
  else caricaDa(sec);
}
function fermaAlFondo() { suono.suona = false; aggiornaLettore(); }
function smetti() {
  if (suono.audio) { suono.audio.pause(); suono.audio.removeAttribute("src"); suono.audio.load(); }
  if (suono.url) URL.revokeObjectURL(suono.url);
  Object.assign(suono, { id: null, k: null, url: null, suona: false, carica: false, errore: "" });
  suono.nodo?.remove();
  $$("#scritto p.suona").forEach((p) => { p.classList.remove("suona"); p.querySelector(".ascolta use")?.setAttribute("href", "#i-avvia"); });
}
function lettore() {
  if (!suono.nodo) {
    const gioca = el("button", { class: "lettore-gioca", onclick: () => { if (!suono.url) return; suono.suona ? suono.audio.pause() : suono.audio.play(); } }, icona("pausa"));
    const tempo = el("span", { class: "lettore-tempo" });
    const pista = el("div", { class: "lettore-pista", role: "slider", tabindex: 0, "aria-label": t("testo.posizione"), "aria-valuemin": 0,
      onclick: (e) => { const r = pista.getBoundingClientRect(); salta(((e.clientX - r.left) / r.width) * suono.durata); },
      onkeydown: (e) => {
        const passo = { ArrowLeft: -5, ArrowRight: 5, PageDown: -30, PageUp: 30 }[e.key];
        if (passo) { e.preventDefault(); salta(suono.da + (suono.audio?.currentTime || 0) + passo); }
      } }, el("i"));
    const totale = el("span", { class: "lettore-tempo tenue" });
    const vel = el("button", { class: "lettore-vel", "data-spiega": t("testo.velocita"), onclick: () => {
      suono.velocita = VELOCITA[(VELOCITA.indexOf(suono.velocita) + 1) % VELOCITA.length];
      if (suono.audio) suono.audio.playbackRate = suono.velocita;
      aggiornaLettore();
    } });
    const chiudi = el("button", { class: "mini", "aria-label": t("testo.smetti"), "data-spiega": t("testo.smetti"), onclick: smetti }, icona("x"));
    const nota = el("span", { class: "lettore-nota", role: "status" });
    suono.nodo = el("div", { class: "lettore" }, gioca, tempo, pista, totale, nota, vel, chiudi);
    suono.parti = { gioca, tempo, pista, totale, vel, nota };
  }
  aggiornaLettore();
  return suono.nodo;
}
function aggiornaLettore() {
  if (!suono.parti) return;
  const x = suono.parti, ora = suono.da + (suono.audio?.currentTime || 0);
  x.gioca.querySelector("use").setAttribute("href", suono.suona ? "#i-pausa" : "#i-avvia");
  x.gioca.setAttribute("aria-label", t(suono.suona ? "testo.pausa" : "testo.riprendi"));
  x.tempo.textContent = orarioTesto(ora);
  x.totale.textContent = suono.durata ? orarioTesto(suono.durata) : "";
  x.pista.firstChild.style.width = suono.durata ? `${Math.min(100, (ora / suono.durata) * 100)}%` : "0";
  x.pista.setAttribute("aria-valuemax", String(Math.round(suono.durata || 0)));
  x.pista.setAttribute("aria-valuenow", String(Math.round(ora)));
  x.pista.setAttribute("aria-valuetext", orarioTesto(ora));
  x.vel.textContent = `${decimale(suono.velocita, suono.velocita % 1 ? 2 : 0).replace(/([.,]\d)0$/, "$1")}×`;
  x.vel.setAttribute("aria-label", `${t("testo.velocita")}: ${x.vel.textContent}`);
  x.nota.textContent = suono.errore || (suono.carica ? t("testo.preparo_audio") : "");
  const nota = !!x.nota.textContent;
  x.nota.hidden = !nota; x.pista.hidden = x.totale.hidden = nota;
  const p = suono.k != null ? $(`#scritto p[data-k="${suono.k}"] .ascolta use`) : null;
  p?.setAttribute("href", suono.suona ? "#i-pausa" : "#i-avvia");
}

/* --- registrazioni ---------------------------------------------------------------------------------------------------- */
/* A sinistra il registratore (fermo: il tasto e due scelte; mentre registra: tempo, onda, livelli, Pausa e «Ferma e
   trascrivi»), a destra le registrazioni fatte con Calam. Non è una seconda coda: quando si ferma, la registrazione
   entra nella coda di sempre e la riga qui ne mostra lo stato (`statoRiga`); il testo si apre nel pannello Testo della
   Coda. Il microfono si accende solo con «Avvia registrazione» o con «Prova», mai aprendo la schermata.
   Mentre si registra, accanto a «Registrazioni» nella barra in alto c'è il tempo, da qualunque schermata. */
const reg = { elenco: null, cartella: "", salvo: false, microfoni: null, scelto: null, livello: null,
  corso: null,           // { stato: "registra" | "pausa" | "salvo", secondi, livelli }
  errore: "", studio: null, onda: [], ultimo: 0, disegnato: "", nuove: new Set(), anteprima: false };
const ONDA_PASSO = 7;    // pixel tra una barra e l'altra dell'onda che scorre

function caricaRegistrazioni() {
  return api.registrazioni().then((r) => { applicaRegistrazioni(r); });
}
function applicaRegistrazioni(r) {
  const prima = new Set((reg.elenco || []).map((x) => x.id));
  if (reg.elenco) for (const x of r.registrazioni) if (!prima.has(x.id)) reg.nuove.add(x.id);  // entrano scivolando
  reg.elenco = r.registrazioni; reg.cartella = r.cartella; reg.salvo = r.salvo;
  const viva = r.registrazioni.find((x) => x.stato === "registra" || x.stato === "pausa");
  if (viva && !reg.corso) reg.corso = { stato: viva.stato, secondi: viva.secondi || 0, livelli: {} };
}
function eventoRegistrazioni(e) {
  applicaRegistrazioni(e);
  if (!e.registrazioni.some((x) => x.stato === "registra" || x.stato === "pausa") && reg.corso && reg.corso.stato !== "salvo") reg.corso = null;
  disegnaNavRegistra();
  if (stato.schermo === "registrazioni") disegnaRegistrazioni();
}
function eventoRegistra(e) {
  if (e.stato === "fermo") {
    reg.corso = null;
    if (e.errore) reg.errore = t(e.salvata ? "reg.errore_ferma" : e.codice === "vuota" ? "reg.errore_vuota" : "reg.errore_salva", { messaggio: motivoRegistrazione(e.codice, e.errore) });
    else annuncia(t("reg.salvata"));
  } else {
    const prima = reg.corso?.stato;
    reg.corso = { stato: e.stato, secondi: e.secondi ?? reg.corso?.secondi ?? 0, livelli: e.livelli || {} };
    if (e.stato !== "salvo") {
      reg.onda.push(Math.max(e.livelli?.microfono || 0, e.livelli?.pc || 0));
      if (reg.onda.length > 400) reg.onda.splice(0, reg.onda.length - 400);
      reg.ultimo = performance.now();
    }
    if (prima === e.stato) { aggiornaRegistra(); disegnaNavRegistra(); return; }
  }
  disegnaNavRegistra();
  if (stato.schermo === "registrazioni") disegnaRegistrazioni();
}
function eventoLivelloMicrofono(e) {
  reg.livello = e.livello;
  const m = $("#reg-mic-livello");
  if (!m) return;
  m.classList.toggle("muto", e.livello == null);
  $$("i", m).forEach((b, k) => b.classList.toggle("acceso", e.livello != null && e.livello > (k + 0.5) / 6));
}
/* «Prova»: il livello del microfono scelto, per vedere che sente. Si spegne da sé uscendo o cominciando a registrare. */
function anteprimaMicrofono(si) {
  si = si && !reg.corso;
  if (si === reg.anteprima) return;
  reg.anteprima = si; reg.livello = null;
  api.anteprima_microfono(si);
  if (stato.schermo === "registrazioni") disegnaStudio();
}
/* perché non si registra, nella lingua dell'app; per il resto il messaggio com'è */
const MOTIVI_REG = ["microfono", "nessuno", "pc", "staccato", "scrittura", "unione", "ffmpeg", "aggiorno"];
const motivoRegistrazione = (codice, messaggio) => (MOTIVI_REG.includes(codice) ? t(`reg.motivo.${codice}`) : messaggio || "");
/* I microfoni si rileggono finché si guarda la schermata: cuffie attaccate o staccate compaiono da sole. */
function leggiMicrofoni() {
  return api.microfoni().then((m) => {
    if (reg.microfoni && JSON.stringify([reg.microfoni, reg.scelto]) === JSON.stringify([m.microfoni, m.scelto])) return;
    if (document.activeElement?.matches(".reg-tendina-sel")) return;   // il menu è aperto: non si rifà sotto le dita
    const prova = reg.anteprima;
    reg.microfoni = m.microfoni; reg.scelto = m.scelto;
    if (prova) { anteprimaMicrofono(false); anteprimaMicrofono(true); }
    if (stato.schermo === "registrazioni") disegnaStudio();
  });
}
setInterval(() => { if (stato.schermo === "registrazioni" && !reg.corso && !document.hidden && reg.microfoni) leggiMicrofoni(); }, 4000);

/* la voce nella barra in alto: un pallino che pulsa e il tempo, da qualunque schermata */
function disegnaNavRegistra() {
  const n = $("#reg-nav");
  const c = reg.corso;
  if (n.hidden !== !c) { n.hidden = !c; requestAnimationFrame(segniScorrono); }   // la voce si allarga: il segno la segue
  if (!c) return;
  n.classList.toggle("pausa", c.stato === "pausa");
  n.lastChild.textContent = c.stato === "salvo" ? "…" : orologio(c.secondi);
}
const orologio = (s) => {
  s = Math.floor(s || 0);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(x).padStart(2, "0")}` : `${m}:${String(x).padStart(2, "0")}`;
};

function disegnaRegistrazioni() {
  if (!reg.elenco) { caricaRegistrazioni().then(() => stato.schermo === "registrazioni" && disegnaRegistrazioni()); }
  if (!reg.microfoni) leggiMicrofoni();
  disegnaStudio();
  disegnaElencoRegistrazioni();
}

/* --- il registratore --- */
function disegnaStudio() {
  const studio = $("#reg-studio");
  const c = reg.corso;
  const chiave = `${linguaApp()}:${c ? c.stato : "fermo"}:${stato.info.fonte_registrazione}:${reg.scelto}:${JSON.stringify(reg.microfoni)}:${reg.anteprima}:${reg.errore}:${reg.cartella}`;
  if (reg.disegnato === chiave) return aggiornaRegistra();
  reg.disegnato = chiave;
  studio.classList.toggle("acceso", !!c);
  const tipo = (n) => n && (n.classList.contains("reg-acceso") ? "acceso" : "fermo");
  const prima = tipo(studio.firstElementChild);
  studio.replaceChildren(c ? studioAcceso(c) : studioFermo());
  if (prima && prima !== tipo(studio.firstElementChild)) rientra(studio.firstElementChild);   // da fermo ad acceso e ritorno
  aggiornaRegistra();
}
function studioFermo() {
  const fonte = stato.info.fonte_registrazione || "microfono";
  const tasto = el("button", { class: "reg-tasto", "aria-label": t("reg.avvia"), onclick: avviaRegistrazione },
    el("span", { class: "reg-alone", "aria-hidden": "true" }), el("span", { class: "reg-cuore", "aria-hidden": "true" }));
  const scelta_ = (valore, ...figli) => el("button", { role: "radio", "aria-checked": String(fonte === valore),
    "data-spiega": t(`reg.fonte.${valore}.spiega`), onclick: () => { imposta("fonte_registrazione", valore); reg.disegnato = ""; disegnaStudio(); } }, ...figli);
  const microfoni = reg.microfoni || [];
  const tendina = el("select", { class: "reg-tendina-sel", "aria-label": t("reg.microfono"), disabled: !microfoni.length,
    onchange: (e) => { reg.scelto = e.target.value || null; api.imposta("microfono", reg.scelto).then(() => { if (reg.anteprima) { anteprimaMicrofono(false); anteprimaMicrofono(true); } }); } },
    microfoni.length ? [el("option", { value: "" }, t("reg.microfono_windows", { nome: (microfoni.find((m) => m.predefinito) || microfoni[0]).nome })),
      ...microfoni.map((m) => el("option", { value: m.id }, m.nome))] : el("option", {}, t("reg.nessun_microfono")));
  tendina.value = reg.scelto && microfoni.some((m) => m.id === reg.scelto) ? reg.scelto : "";
  const livello = reg.anteprima && el("span", { class: "reg-mic-livello", id: "reg-mic-livello", "aria-hidden": "true" }, ...Array.from({ length: 6 }, () => el("i")));
  return el("div", { class: "reg-fermo" },
    reg.errore && el("p", { class: "nota avviso reg-avviso", role: "alert" }, reg.errore),
    tasto,
    el("div", { class: "reg-tasto-scritta" }, t("reg.avvia")),
    el("p", { class: "tenue reg-sotto-tasto" }, t("reg.avvia_sotto")),
    el("div", { class: "reg-scelte" },
      el("div", { class: "reg-scelta" }, el("span", { class: "reg-etichetta", id: "reg-fonte-et" }, t("reg.fonte")),
        el("div", { class: "reg-segmenti", role: "radiogroup", "aria-labelledby": "reg-fonte-et" },
          scelta_("microfono", icona("microfono"), t("reg.fonte.microfono")),
          scelta_("entrambi", icona("microfono"), el("span", { class: "piu", "aria-hidden": "true" }, "+"), icona("schermo"), t("reg.fonte.entrambi_breve")))),
      el("div", { class: "reg-scelta" }, el("span", { class: "reg-etichetta" }, t("reg.microfono")),
        el("div", { class: "reg-microfono" },
          el("label", { class: "reg-tendina" }, icona("microfono"), tendina, livello),
          el("button", { class: "btn reg-prova", id: "reg-prova", disabled: !microfoni.length, "aria-pressed": String(reg.anteprima), "data-spiega": t("reg.prova.spiega"),
            onclick: () => { anteprimaMicrofono(!reg.anteprima); $("#reg-prova")?.focus(); } }, t(reg.anteprima ? "reg.prova_ferma" : "reg.prova"))))),
    el("p", { class: "reg-dove tenue piccolo" }, t("reg.dove"), " ",
      el("button", { class: "collegamento piccolo percorso", title: reg.cartella, onclick: () => api.apri(reg.cartella) }, cartellaCorta(reg.cartella)), " · ",
      el("button", { class: "collegamento piccolo", onclick: () => api.scegli_cartella("registrazioni").then((r) => { if (r.ok) caricaRegistrazioni().then(() => { reg.disegnato = ""; disegnaStudio(); }); }) }, t("reg.cambia"))));
}
const cartellaCorta = (c) => { const p = (c || "").split(/[\\/]/).filter(Boolean); return p.length > 3 ? `…\\${p.slice(-3).join("\\")}` : c; };

function studioAcceso(c) {
  const fonte = (reg.elenco || []).find((x) => x.stato === "registra" || x.stato === "pausa")?.fonte || stato.info.fonte_registrazione;
  const due = fonte === "entrambi";
  const salvo = c.stato === "salvo";
  const cifre = el("div", { class: "reg-tempo", id: "reg-tempo", role: "timer", "aria-label": t("reg.tempo") });
  const onda = el("canvas", { class: "reg-onda", id: "reg-onda", "aria-hidden": "true" });
  const barra = (nome, chiave) => el("div", {}, el("span", {}, icona(nome), t(chiave)), el("div", { class: "reg-barra" }, el("i", { "data-livello": nome === "microfono" ? "microfono" : "pc" })));
  return el("div", { class: "reg-acceso" + (c.stato === "pausa" ? " in-pausa" : "") },
    el("div", { class: "reg-stato-alto", role: "status" }, el("span", { class: "reg-puntino" }),
      t(salvo ? "reg.salvo" : c.stato === "pausa" ? "reg.in_pausa" : "reg.registro"),
      el("span", { class: "tenue" }, ` · ${minuscola(t(due ? "reg.fonte.entrambi" : "reg.fonte.microfono"))}`)),
    cifre, onda,
    el("div", { class: "reg-livelli" }, barra("microfono", "reg.tu"), due && barra("schermo", "reg.pc")),
    el("div", { class: "reg-comandi" },
      el("button", { class: "btn", disabled: salvo, onclick: () => api.pausa_registrazione(c.stato !== "pausa") },
        icona(c.stato === "pausa" ? "avvia" : "pausa"), t(c.stato === "pausa" ? "reg.riprendi" : "reg.pausa")),
      el("button", { class: "btn reg-ferma", disabled: salvo, onclick: fermaRegistrazione }, icona("ferma"), t(salvo ? "reg.salvo_breve" : "reg.ferma"))),
    el("p", { class: "tenue piccolo reg-nota" }, t(due ? "reg.nota_cuffie" : "reg.nota_sicura")));
}

/* tempo e onda: si aggiornano a ogni livello che arriva, l'onda scorre fluida tra un livello e l'altro */
let ondaGira = 0;
function aggiornaRegistra() {
  const c = reg.corso;
  if (!c || stato.schermo !== "registrazioni") return;
  const tempo = $("#reg-tempo");
  if (tempo) cifreCheScorrono(tempo, orologio(c.secondi));
  aggiornaTempoRiga();
  for (const b of $$("[data-livello]")) b.style.transform = `scaleX(${Math.max(0.02, c.livelli?.[b.dataset.livello] || 0)})`;
  if (!ondaGira) ondaGira = requestAnimationFrame(disegnaOndaRegistra);
}
function cifreCheScorrono(nodo, testo) {
  if (nodo.dataset.testo === testo) return;
  const prima = nodo.dataset.testo || "";
  nodo.dataset.testo = testo;
  nodo.setAttribute("aria-label", `${t("reg.tempo")} ${testo}`);
  if (prima.length !== testo.length) nodo.replaceChildren(...[...testo].map((x) => el("span", { class: x === ":" ? "due-punti" : "cifra" }, x)));
  else [...testo].forEach((x, k) => {
    const s = nodo.children[k];
    if (s.textContent === x) return;
    s.textContent = x;
    if (!calmo()) { s.classList.remove("gira"); void s.offsetWidth; s.classList.add("gira"); }
  });
}
function disegnaOndaRegistra() {
  ondaGira = 0;
  const tela = $("#reg-onda");
  if (!tela || !reg.corso || stato.schermo !== "registrazioni") return;
  const r = tela.getBoundingClientRect(), dpr = devicePixelRatio || 1;
  if (tela.width !== Math.round(r.width * dpr)) { tela.width = Math.round(r.width * dpr); tela.height = Math.round(r.height * dpr); }
  const g = tela.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, r.width, r.height);
  const colore = getComputedStyle(tela).color;
  const ferma = reg.corso.stato !== "registra";
  // tra un livello e l'altro (80 ms) l'onda scivola di un passo: così scorre senza scatti
  const scivola = ferma || calmo() ? 0 : Math.min(1, (performance.now() - reg.ultimo) / 80) * ONDA_PASSO;
  const quante = Math.ceil(r.width / ONDA_PASSO) + 1;
  const dati = reg.onda.slice(-quante);
  const meta = r.height / 2;
  dati.forEach((v, k) => {
    const x = r.width - (dati.length - k) * ONDA_PASSO - scivola + ONDA_PASSO;
    const h = Math.max(2, Math.pow(v, 1.4) * (r.height - 6));
    g.globalAlpha = Math.max(0.12, Math.min(1, x / (r.width * 0.35))) * (ferma ? 0.45 : 0.9);
    g.fillStyle = colore;
    g.beginPath();
    g.roundRect(x, meta - h / 2, 3.5, h, 2);
    g.fill();
  });
  if (!ferma) ondaGira = requestAnimationFrame(disegnaOndaRegistra);
}

async function avviaRegistrazione() {
  reg.errore = "";
  const tasto = $(".reg-tasto");
  if (tasto?.classList.contains("parte")) return;   // sta già partendo
  tasto?.classList.add("parte");   // il cuore diventa quadrato: si ferma da qui
  const r = await api.avvia_registrazione(stato.info.fonte_registrazione || "microfono");
  if (!r.ok) {
    tasto?.classList.remove("parte");
    reg.errore = r.codice === "gia" ? "" : t("reg.errore_avvio", { messaggio: motivoRegistrazione(r.codice, r.messaggio) });
    reg.disegnato = "";
    return disegnaStudio();
  }
  reg.anteprima = false;
  reg.onda = [];
  reg.corso = reg.corso || { stato: "registra", secondi: 0, livelli: {} };
  annuncia(t("reg.partita"));
  disegnaRegistrazioni();
  disegnaNavRegistra();
}
function fermaRegistrazione() {
  api.ferma_registrazione();
}

/* --- l'elenco --- */
/* Il ponte dice com'è la registrazione fuori dalla coda; finché il suo file è in coda vale lo stato della riga lì. */
function statoRiga(r) {
  if (["registra", "pausa", "salvo"].includes(r.stato)) return r;
  const v = stato.voci.find((x) => x.percorso === r.file);
  if (!v) return r;
  const s = { ...r, voce: v.id };
  if (v.stato === "corso") return { ...s, stato: "corso", parte: v.pezzi ? v.fatti / v.pezzi : 0 };
  if (["attesa", "fatto", "errore"].includes(v.stato)) return { ...s, stato: v.stato, messaggio: v.messaggio };
  return s;
}
function disegnaElencoRegistrazioni() {
  if (!reg.elenco) return;
  const righe = reg.elenco.map(statoRiga);
  const totale = righe.reduce((n, r) => n + (r.secondi || 0), 0);
  $("#reg-conta").textContent = righe.length ? t("reg.conta", { n: righe.length, durata: durata(totale) }) : "";
  const lista = $("#reg-righe");
  if (!righe.length) {
    lista.replaceChildren(el("li", { class: "reg-vuoto" }, el("span", { class: "reg-vuoto-ico" }, icona("microfono")),
      el("b", {}, t("reg.vuoto")), el("span", { class: "tenue" }, t("reg.vuoto_sotto"))));
    return;
  }
  const chiave = linguaApp() + JSON.stringify(righe.map((r) => [r.id, r.nome, r.stato, Math.round((r.parte || 0) * 100), r.stato === "registra" ? 0 : r.secondi, r.recuperata]));
  if (lista.dataset.chiave === chiave) return aggiornaTempoRiga();
  lista.dataset.chiave = chiave;
  lista.replaceChildren(...righe.map(rigaRegistrazione));
  reg.nuove.clear();
}
function aggiornaTempoRiga() {
  const n = $("#reg-righe .reg-viva .reg-durata");
  if (n && reg.corso) n.textContent = orologio(reg.corso.secondi);
}
function rigaRegistrazione(r) {
  const viva = r.stato === "registra" || r.stato === "pausa";
  const quando = new Date(r.inizio);
  const oggi = new Date().toDateString() === quando.toDateString();
  const data = oggi ? t("reg.oggi", { ora: quando.toLocaleTimeString(linguaApp(), { hour: "2-digit", minute: "2-digit" }) })
    : quando.toLocaleString(linguaApp(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const sotto = [data, r.fonte === "entrambi" ? minuscola(t("reg.fonte.entrambi")) : null, r.recuperata ? t("reg.recuperata") : null].filter(Boolean).join(" · ");
  const pastiglia = {
    registra: ["rec", t("reg.registro")], pausa: ["rec", t("reg.in_pausa")], salvo: ["attesa", t("reg.salvo_breve")], da_salvare: ["errore", t("reg.da_salvare")],
    attesa: ["attesa", t("reg.in_coda")], corso: ["corso", t("reg.si_trascrive", { n: Math.round((r.parte || 0) * 100) })],
    fatto: ["fatto", t("reg.trascritta")], errore: ["errore", t("reg.non_riuscita")], da_trascrivere: ["attesa", t("reg.da_trascrivere")],
    manca: ["errore", t("reg.manca")],
  }[r.stato] || ["attesa", r.stato];
  const stato_ = el("span", { class: `reg-stato reg-${pastiglia[0]}`, title: r.messaggio || null },
    r.stato === "corso" && el("i", { style: `--p:${Math.round((r.parte || 0) * 100)}%` }), pastiglia[1]);
  const azione = r.stato === "fatto" ? el("button", { class: "collegamento piccolo", onclick: () => apriTestoRegistrazione(r) }, t("reg.apri_testo"))
    : r.stato === "da_trascrivere" ? el("button", { class: "collegamento piccolo", onclick: () => api.trascrivi_registrazione(r.id) }, t("reg.trascrivi"))
    : r.stato === "da_salvare" ? el("button", { class: "collegamento piccolo", onclick: () => { reg.errore = ""; api.riprova_registrazione(r.id); } }, t("reg.riprova"))
    : r.stato === "errore" ? el("button", { class: "collegamento piccolo", onclick: () => { stato.scelta = r.voce; vai("coda"); } }, t("reg.vedi_coda"))
    : null;
  return el("li", { class: ["reg-riga", viva && "reg-viva", reg.nuove.has(r.id) && "entra"].filter(Boolean).join(" ") },
    viva ? el("span", { class: "reg-ico rec", "aria-hidden": "true" }, el("span", { class: "reg-puntino" }))
      : el("span", { class: "reg-ico", "aria-hidden": "true" }, icona(r.fonte === "entrambi" ? "schermo" : "microfono")),
    el("div", { class: "reg-nome" }, el("b", { title: r.nome }, r.nome), el("small", {}, sotto)),
    el("span", { class: "reg-durata" }, viva ? orologio(reg.corso?.secondi ?? r.secondi) : durata(r.secondi || 0)),
    stato_,
    el("span", { class: "reg-azioni" }, azione,
      !viva && !["manca", "salvo", "da_salvare"].includes(r.stato) && mini("avvia", "reg.ascolta", () => api.apri(r.file)),
      !viva && !["salvo", "da_salvare"].includes(r.stato) && mini("cartella", "reg.mostra", () => api.mostra_nella_cartella(r.file)),
      !viva && r.stato !== "salvo" && r.stato !== "corso" && mini("x", "reg.togli", () => api.togli_registrazione(r.id), "togli")));
}
function apriTestoRegistrazione(r) {
  api.apri_registrazione(r.id).then((x) => {
    if (!x.ok) return;
    stato.scelta = x.voce;
    vai("coda");
  });
}

/* --- modelli -------------------------------------------------------------------------------------------------------- */
function testoEsito(e) {
  if (e.codice === "annullato") return t("mod.annullato");
  if (e.messaggio === "spazio") return t("mod.spazio");
  if (e.cosa === "verifico" && e.codice !== "errore") return t("mod.da_sistemare", { problemi: e.messaggio });
  return t("mod.non_riuscito", { motivo: e.messaggio || "" });
}
function scrittaLavoro(lavoro) {
  const quota = lavoro.totale ? Math.min(1, lavoro.fatti / lavoro.totale) : 0;
  const scritta = lavoro.cosa === "coda" ? t("mod.in_coda")
    : lavoro.cosa === "scarico" ? (lavoro.totale ? t("mod.scarico_di", { fatti: gb(lavoro.fatti), totale: gb(lavoro.totale) }) : t("mod.preparo"))
    : lavoro.cosa === "verifico" ? t("mod.verifico", { quota: Math.round(quota * 100) })
    : t("mod.porto");
  return { quota, scritta };
}
/* A ogni passo del download si tocca solo la barra già disegnata: il pulsante Annulla resta lo stesso e non perde
   né il clic né il fuoco. Dice false se la barra non c'è (allora si ridisegna la schermata). */
function aggiornaBarra(nome, lavoro) {
  const b = document.querySelector(`.lavoro[data-lavoro="${nome}"][data-cosa="${lavoro.cosa}"]`);
  if (!b) return false;
  const { quota, scritta } = scrittaLavoro(lavoro);
  const barra = b.querySelector(".barra-lavoro");
  barra.classList.toggle("attesa", !lavoro.totale);
  barra.setAttribute("aria-valuenow", Math.round(quota * 100));
  barra.firstChild.style.width = `${(quota * 100).toFixed(1)}%`;
  b.querySelector(".tenue").textContent = scritta;
  return true;
}
function barraLavoro(x, lavoro) {
  const { quota, scritta } = scrittaLavoro(lavoro);
  return el("div", { class: "lavoro", "data-lavoro": x.nome, "data-cosa": lavoro.cosa },
    el("div", { class: "barra-lavoro" + (lavoro.totale ? "" : " attesa"), role: "progressbar", "aria-label": `${x.titolo}: ${scritta}`,
      "aria-valuenow": Math.round(quota * 100), "aria-valuemin": 0, "aria-valuemax": 100 }, el("i", { style: `width:${(quota * 100).toFixed(1)}%` })),
    el("span", { class: "tenue" }, scritta),
    lavoro.cosa === "scarico" || lavoro.cosa === "coda"
      ? el("button", { class: "collegamento piccolo", onclick: () => annullaLavoro(x.nome) }, t("riga.annulla")) : null);
}
/* La prova del PC (prova_pc.py): qualche secondo di calcolo che adatta tempi e consiglio a questo PC. Finché non
   c'è, il consiglio è quello generale. Sta nella scheda «Il tuo PC» del benvenuto (colonna) e in fondo alle scelte
   della schermata Modelli (riga). */
const provaStato = { avanzamento: null, errore: null };
function avviaProva() {
  provaStato.avanzamento = 0; provaStato.errore = null;
  disegna();
  api.prova_pc().then((r) => {
    if (r && !r.ok) { provaStato.avanzamento = null; provaStato.errore = r.codice || "errore"; disegna(); }
  });
}
function eventoProva(e) {
  if (e.avanzamento !== undefined) {
    provaStato.avanzamento = e.avanzamento;
    const barre = $$(".prova-pc .barra-lavoro");
    if (!barre.length) return void disegna();
    for (const b of barre) { b.firstChild.style.width = `${(e.avanzamento * 100).toFixed(1)}%`; b.setAttribute("aria-valuenow", Math.round(e.avanzamento * 100)); }
    return;
  }
  provaStato.avanzamento = null;
  provaStato.errore = e.esito?.ok || e.esito?.codice === "annullato" ? null : "errore";
  if (e.esito?.ok) aggiornaModelli().then(() => annuncia(`${t("prova.fatta")}. ${t("prova.consiglio", { nome: t(`profilo.${stato.modelli.consigliata}`) })}`));
  else disegna();
}
function provaPc(forma) {
  const m = stato.modelli, i = stato.info;
  if (!m || !i) return null;
  const cuda = i.dispositivo === "cuda";
  const cosa = t(cuda ? "prova.cosa.scheda" : "prova.cosa.processore");
  const fattore = m.prova?.fattore;
  const consigliata = t(`profilo.${m.consigliata}`);
  let fase = "da-fare", titolo, testo, azioni = [];
  if (provaStato.avanzamento !== null || m.prova?.in_corso) {
    const q = provaStato.avanzamento || 0;
    fase = "in-corso";
    titolo = t("prova.corso", { cosa });
    testo = t("prova.corso_sotto");
    azioni = [el("div", { class: "barra-lavoro", role: "progressbar", "aria-label": titolo, "aria-valuenow": Math.round(q * 100),
      "aria-valuemin": 0, "aria-valuemax": 100 }, el("i", { style: `width:${(q * 100).toFixed(1)}%` }))];
  } else if (provaStato.errore) {
    fase = "errore";
    titolo = t(provaStato.errore === "occupato" ? "prova.occupato" : "prova.errore");
    testo = t("prova.errore_sotto");
    azioni = [el("button", { class: "btn", onclick: avviaProva }, icona("prova"), t("prova.riprova"))];
  } else if (fattore || m.verificato) {
    fase = "fatta";
    titolo = t(fattore ? "prova.fatta" : "prova.dalle_trascrizioni");
    testo = [fattore && t("prova.come", { cosa, f: fattore }), t("prova.consiglio", { nome: consigliata })].filter(Boolean).join(" ");
    azioni = [
      i.profilo !== m.consigliata && !stato.lavora && el("button", { class: "btn primario", onclick: () => imposta("profilo", m.consigliata) },
        t("prova.usa", { nome: consigliata })),
      el("button", { class: "collegamento piccolo", onclick: avviaProva }, t(fattore ? "prova.rifai" : "prova.vai")),
    ].filter(Boolean);
  } else {
    titolo = t(forma === "riga" ? "prova.generale" : "prova.titolo");
    testo = forma === "riga" ? t(cuda ? "scelta.nota.cuda" : "scelta.nota.cpu") : t("prova.spiega", { cosa });
    azioni = [el("button", { class: "btn", onclick: avviaProva, disabled: stato.lavora }, icona("prova"), t("prova.vai"))];
  }
  return el("div", { class: `prova-pc prova-${forma} prova-${fase}`, "aria-live": "polite" },
    el("span", { class: "prova-segno", "aria-hidden": "true" }, icona(fase === "fatta" ? "fatto" : "prova")),
    el("div", { class: "prova-testo" }, el("b", {}, titolo), el("span", { class: "tenue" }, testo)),
    el("div", { class: "prova-azioni" }, ...azioni));
}
/* Le scelte pronte (con la scheda video una sola; senza, il più veloce e il più preciso): cosa usano su questo PC, quanto ci mettono per un'ora di
   audio e cosa c'è ancora da scaricare. In Facile bastano queste; in Esperto sotto c'è l'elenco dei modelli. */
function disegnaScelte() {
  const m = stato.modelli, i = stato.info, cuda = i.dispositivo === "cuda";
  const riga = (nome) => m.righe.find((x) => x.nome === nome);
  const tempo = (x) => { const s = x && (cuda ? x.ora_gpu : x.ora_cpu); return s ? circa(s) : t("tempo.da_misurare"); };
  $("#scelte-pc").textContent = t("scelta.pc", { pc: cuda ? `${i.scheda}, ${i.memoria_scheda_gb} GB` : t("scelta.pc_processore") });
  $("#scelte-nota").replaceChildren(...[provaPc("riga")].filter(Boolean));
  const voto = (chiave, n) => n && el("span", { class: "voto" }, t(chiave), " ",
    el("span", { class: "punti", role: "img", "aria-label": t("scelta.voto", { n }) }, ...[1, 2, 3, 4, 5].map((k) => el("i", { class: k <= n ? "pieno" : "" }))));
  // con la scheda video non si sceglie: Calam usa sempre il modello migliore. Senza, il più veloce o il più preciso.
  const nomi = cuda ? [i.profilo] : i.profili || ["veloce", "preciso"];
  const aFuoco = $("#scelte-profilo").contains(document.activeElement) && document.activeElement.matches(".scelta-bottone");
  setTimeout(() => { if (aFuoco) $("#scelte-profilo [aria-checked=true]")?.focus(); });
  $("#scelte-profilo").setAttribute("role", cuda ? "group" : "radiogroup");
  $("#scelte-profilo").replaceChildren(...nomi.map((nome, k) => {
    const usati = (m.scelte?.[nome] || []).map(riga).filter(Boolean);
    const [primo, secondo] = usati;
    const scelto = cuda || i.profilo === nome;
    const senzaMemoria = !cuda && nome === "preciso" && (m.scelte?.preciso || [])[0] !== "cohere";
    // si scarica solo quello che serve davvero (Cohere e i modelli per le lingue segnate); gli altri quando arriva un file
    const servono = new Set(m.servono?.[nome] || usati.slice(0, 1).map((x) => x.nome));
    const mancano = usati.filter((x) => x.dove === "manca" && servono.has(x.nome)), altrove = usati.filter((x) => x.dove === "altrove" && servono.has(x.nome));
    const inCorso = usati.find((x) => x.lavoro || stato.inCoda.some((c) => c.nome === x.nome));
    let lato;
    if (inCorso) lato = barraLavoro(inCorso, inCorso.lavoro || { cosa: "coda" });
    else if (mancano.length || altrove.length) lato = el("button", { class: "btn" + (scelto ? " primario" : ""),
      onclick: () => { for (const x of mancano) accoda(x.nome, "scarica"); for (const x of altrove) accoda(x.nome, "importa"); } },
      icona("scarica"), mancano.length ? t("scelta.scarica", { peso: gb(mancano.reduce((a, x) => a + x.mega, 0) * 1e6) }) : t("mod.porta"));
    else if (senzaMemoria) lato = el("span", { class: "tenue" }, t("scelta.serve_memoria"));
    else lato = el("span", { class: "pastiglia ok" }, icona("fatto"), t("mod.pronto"));
    const chi = el("span", { class: "scelta-chi" },
      el("span", { class: "scelta-testa-riga" }, el("span", { class: "scelta-nome" }, t(cuda ? "profilo.scheda" : `profilo.${nome}`)),
        !cuda && m.consigliata === nome && el("span", { class: "pastiglia ok" }, t("scelta.consigliata"))),
      el("span", { class: "scelta-cosa" }, t(`scelta.${cuda ? "cuda" : "cpu"}.${cuda ? "migliore" : nome}`)),
      !cuda && m.voti?.[nome] && el("span", { class: "voti" }, voto("scelta.qualita", m.voti[nome].qualita), voto("scelta.velocita", m.voti[nome].velocita)),
      (cuda || nome === "preciso") && m.oltre && el("span", { class: "scelta-oltre" }, t("scelta.oltre")),
      el("span", { class: "scelta-modelli solo-esperto" }, t("scelta.usa", { modelli: usati.map((x) => x.titolo).join(" · ") })));
    const quanto = senzaMemoria ? el("span") : el("span", { class: "scelta-tempo" },
      el("b", {}, tempo(primo)), el("span", {}, t("scelta.ora")),
      secondo && el("span", { class: "scelta-altre" }, t("scelta.altre", { tempo: tempo(secondo) })));
    if (cuda) return el("div", { class: "scelta-riga scelta-accesa scelta-sola" }, el("div", { class: "scelta-bottone" }, chi, quanto), el("div", { class: "scelta-lato" }, lato));
    return el("div", { class: "scelta-riga" + (scelto ? " scelta-accesa" : "") },
      el("button", { class: "scelta-bottone", role: "radio", "aria-checked": String(scelto), disabled: senzaMemoria,
          tabindex: scelto || (!nomi.includes(i.profilo) && !k) ? 0 : -1,
          onclick: () => imposta("profilo", nome), onkeydown: (e) => tastiScelte(e, nomi, k) },
        el("span", { class: "pallino-scelta", "aria-hidden": "true" }), chi, quanto),
      el("div", { class: "scelta-lato" }, lato));
  }));
}
function tastiScelte(e, nomi, k, dove = "#scelte-profilo") {
  const passo = ["ArrowDown", "ArrowRight"].includes(e.key) ? 1 : ["ArrowUp", "ArrowLeft"].includes(e.key) ? -1 : 0;
  if (!passo) return;
  e.preventDefault();
  const nuovo = (k + passo + nomi.length) % nomi.length;
  const b = $$(`${dove} .scelta-bottone`)[nuovo];
  if (!b || b.disabled) return;   // il più preciso senza memoria abbastanza: non si sceglie
  imposta("profilo", nomi[nuovo]);
  b.focus();
}

/* Pagella di un modello: precisione e velocità su questo PC da 1 a 5, peso come barra (più piena = più pesante). */
const VOTO_QUALITA = { ottima: 5, "molto buona": 4, buona: 3, discreta: 2 };
const votoVelocita = (s) => s ? ([[120, 5], [360, 4], [720, 3], [1800, 2]].find(([limite]) => s <= limite)?.[1] ?? 1) : null;
const puntini = (n) => el("span", { class: "punti", role: "img", "aria-label": t("scelta.voto", { n }) }, ...[1, 2, 3, 4, 5].map((k) => el("i", { class: k <= n ? "pieno" : "" })));
function pagella(x, pesoMax) {
  const qui = stato.info?.dispositivo === "cuda" ? "gpu" : "cpu", ora = x[`ora_${qui}`];
  const altro = qui === "gpu" ? x.ora_cpu : null;
  const v = VOTO_QUALITA[x.qualita];
  const voce = (etichetta, segno, sotto) => el("div", { class: "pag-voce" }, el("span", { class: "pag-etichetta" }, etichetta), segno, el("span", { class: "pag-sotto" }, sotto));
  return el("div", { class: "pagella" },
    voce(t("pag.precisione"), v ? puntini(v) : el("span", { class: "punti vuoti" }, "—"), t(`qualita.${x.qualita}`)),
    voce(t("pag.velocita"), ora ? el("span", { class: "pag-riga" }, puntini(votoVelocita(ora)), misuratoQui(x[`misurato_${qui}`])) : el("span", { class: "punti vuoti" }, "—"),
      ora ? t(qui === "gpu" ? "pag.ora_scheda" : "pag.ora_processore", { tempo: circa(ora) }) + (altro ? ` · ${t("pag.ora_processore", { tempo: circa(altro) })}` : "")
        : t(qui === "gpu" ? "tempo.da_misurare" : "pag.solo_scheda")),
    voce(t("pag.peso"), el("span", { class: "barra-peso" }, el("i", { style: `width:${Math.max(6, Math.round(100 * x.mega / pesoMax))}%` })), t("pag.peso_disco", { peso: gb(x.mega * 1e6) })));
}
const misuratoQui = (si) => si ? el("span", { class: "misurato", title: t("conf.misurato"), "aria-label": t("conf.misurato") }, icona("fatto")) : null;
function confronto(righe) {
  const pesoMax = Math.max(...righe.map((x) => x.mega));
  const cella = (s, misurato) => s ? el("td", {}, puntini(votoVelocita(s)), el("span", { class: "tenue" }, circa(s)), misuratoQui(misurato)) : el("td", { class: "tenue" }, "—");
  const tabella = el("table", { class: "confronto" },
    el("thead", {}, el("tr", {}, ...["conf.modello", "pag.precisione", "conf.scheda", "conf.processore", "pag.peso"].map((k) => el("th", {}, t(k))))),
    el("tbody", {}, ...righe.map((x) => el("tr", {},
      el("th", {}, x.titolo),
      el("td", {}, VOTO_QUALITA[x.qualita] ? puntini(VOTO_QUALITA[x.qualita]) : el("span", { class: "tenue" }, t(`qualita.${x.qualita}`))),
      cella(x.ora_gpu, x.misurato_gpu), cella(x.ora_cpu, x.misurato_cpu),
      el("td", {}, el("span", { class: "barra-peso" }, el("i", { style: `width:${Math.max(6, Math.round(100 * x.mega / pesoMax))}%` })), el("span", { class: "tenue" }, gb(x.mega * 1e6)))))));
  return [el("p", { class: "conf-sotto" }, t("conf.sotto", { pc: stato.info?.scheda || t("conf.questo_pc") })), tabella,
    el("p", { class: "conf-nota tenue" }, t("conf.nota"), " ", el("span", { class: "misurato" }, icona("fatto")), " ", t("conf.nota_segno"))];
}

const daConfermare = new Set();  // modelli per cui è stato premuto Cancella una volta
function disegnaModelli() {
  const m = stato.modelli;
  if (!m) { $("#modelli-sotto").textContent = t("mod.leggo"); return; }
  const pronti = m.righe.filter((x) => x.dove === "calam");
  $("#modelli-sotto").textContent = esperto()
    ? t("mod.sotto", { pronti: pronti.length, totale: m.righe.length, peso: gb(pronti.reduce((a, x) => a + x.byte, 0)), libero: decimale(m.libero_gb, 0) })
    : t("mod.sotto_facile");
  disegnaScelte();
  $("#modelli-piede").textContent = t("mod.cartella", { cartella: m.cartella });
  $("#aggiungi-form").onsubmit = controllaModello;

  const altrove = m.righe.filter((x) => (x.dove === "altrove" || x.doppie) && !x.lavoro);
  const avviso = $("#da-importare");
  avviso.hidden = !altrove.length;
  if (altrove.length) {
    const fonti = [...new Set(altrove.map((x) => x.fonte).filter(Boolean))];
    avviso.replaceChildren(
      el("div", {}, el("b", {}, t("mod.gia", { n: altrove.length })), " ", t("mod.gia_testo", { n: altrove.length, fonti: fonti.join(", ") }),
        fonti.includes("Buzz") ? ` ${t("mod.buzz", { n: altrove.length })}` : ""),
      el("button", { class: "btn", onclick: () => altrove.forEach((x) => accoda(x.nome, "importa")) }, t("mod.porta_tutti")));
  }

  const ordine = { serve: 0, facoltativo: 1 };
  const righe_ = [...m.righe].sort((a, b) => (ordine[a.consiglio] ?? 2) - (ordine[b.consiglio] ?? 2));
  const pesoMax = Math.max(...righe_.map((x) => x.mega));
  const tabella = $("#confronto-modelli");
  if (tabella) tabella.replaceChildren(...confronto(righe_.filter((x) => x.tipo !== "persone")));
  $("#elenco-modelli").replaceChildren(...righe_.map((x) => {
    const lavoro = x.lavoro || (stato.inCoda.some((c) => c.nome === x.nome) ? { cosa: "coda" } : null);
    const esito = stato.esiti.get(x.nome);
    const etichette = [
      x.consiglio === "serve" && el("span", { class: "pastiglia ok", "data-spiega": t("spiega.serve") }, t("mod.consigliato")),
      x.consiglio === "facoltativo" && el("span", { class: "pastiglia", "data-spiega": t("spiega.facoltativo") }, t("mod.facoltativo")),
      x.aggiunto && el("span", { class: "pastiglia" }, t("mod.aggiunto"))].filter(Boolean);
    const chiave = x.aggiunto ? "aggiunto" : x.nome;
    let lato;
    if (lavoro) lato = [barraLavoro(x, lavoro)];
    else if (x.dove === "calam") {
      const conferma = daConfermare.has(x.nome);
      lato = [el("span", { class: "pastiglia ok" }, icona("fatto"), t("mod.pronto")), el("span", { class: "peso" }, gb(x.byte)),
        conferma
          ? el("div", { class: "conferma" }, el("span", {}, t("mod.cancella_davvero", { peso: gb(x.byte) })),
              el("button", { class: "collegamento piccolo", onclick: () => cancellaModello(x.nome) }, t("si")),
              el("button", { class: "collegamento piccolo", onclick: () => { daConfermare.delete(x.nome); disegnaModelli(); } }, t("no")))
          : el("div", { class: "azioni-modello" },
              el("button", { class: "collegamento piccolo", "data-spiega": t("spiega.verifica"), onclick: () => accoda(x.nome, "verifica") }, t("mod.verifica")),
              el("button", { class: "collegamento piccolo", onclick: () => { daConfermare.add(x.nome); disegnaModelli(); } }, t("mod.cancella")))];
    } else if (x.dove === "altrove") {
      lato = [el("span", { class: "pastiglia avviso" }, t("mod.sul_pc", { fonte: x.fonte })), el("span", { class: "peso" }, gb(x.byte)),
        el("button", { class: "btn", onclick: () => accoda(x.nome, "importa") }, t("mod.porta"))];
    } else {
      lato = [el("span", { class: "peso" }, gb(x.mega * 1e6)),
        el("button", { class: "btn" + (x.consiglio === "serve" ? " primario" : ""), onclick: () => accoda(x.nome, "scarica") }, icona("scarica"), t("mod.scarica"))];
    }
    const messaggio = esito && !lavoro && (esito.ok
      ? esito.cosa === "verifico" && el("p", { class: "esito ok" }, icona("fatto"), t("mod.a_posto"))
      : esito.codice !== "annullato" && el("p", { class: "esito errore" }, testoEsito(esito), " ",
          el("button", { class: "collegamento piccolo", onclick: () => accoda(x.nome, esito.cosa === "verifico" ? (esito.codice === "errore" ? "verifica" : "riscarica") : esito.cosa === "importo" ? "importa" : "scarica") },
            esito.cosa === "verifico" && esito.codice !== "errore" ? t("mod.riscarica") : t("riga.riprova"))));
    const fatto = (chiave, valore, spiega) => el("span", { "data-spiega": spiega, tabindex: spiega ? 0 : null }, `${t(chiave)} `, el("b", {}, valore));
    return el("article", { class: "modello" },
      el("div", { class: "chi" },
        el("div", { class: "nome-modello" }, el("h2", {}, x.titolo), ...etichette),
        el("p", { class: "uso" }, t(`m.${chiave}.uso`)),
        x.tipo === "persone" ? null : pagella(x, pesoMax),
        el("div", { class: "fatti" },
          x.tipo === "persone" && fatto("mod.persone", t("mod.persone.n")),
          fatto("mod.lingue", t(`lingue.${x.lingue}`), x.codici ? maiuscola(`${ordinaLingue(x.codici).map(lingua).join(", ")}.`) : t(`m.${chiave}.lingue`)),
          x.profili.length ? el("span", { class: "solo-esperto" }, `${t("mod.profili")} `, el("b", {}, x.profili.map((p) => t(`profilo.${p}`)).join(", "))) : null,
          el("span", { class: "solo-esperto" }, `${t("mod.licenza")} `, el("b", {}, x.licenza)),
          el("span", { class: "solo-esperto" }, `${t("mod.origine")} `, el("b", {}, x.repo)),
          x.aggiunto && !lavoro ? el("button", { class: "collegamento piccolo", onclick: () => togliModello(x.nome) }, t("mod.togli")) : null),
        messaggio || null),
      el("div", { class: "lato" }, ...lato));
  }));
}

/* I lavori sui modelli si fanno uno alla volta: gli altri aspettano in coda. */
function accoda(nome, azione) {
  if (stato.inCoda.some((c) => c.nome === nome) || (stato.modelli?.righe || []).some((x) => x.nome === nome && x.lavoro)) return;
  stato.esiti.delete(nome);
  daConfermare.delete(nome);
  stato.inCoda.push({ nome, azione });
  prossimoLavoro();
  disegna();
}
function prossimoLavoro() {
  if (!stato.inCoda.length || (stato.modelli?.righe || []).some((x) => x.lavoro)) return;
  const { nome, azione } = stato.inCoda.shift();
  const riga = stato.modelli.righe.find((x) => x.nome === nome);
  const cosa = { scarica: "scarico", riscarica: "scarico", importa: "importo", verifica: "verifico" }[azione];
  if (riga) riga.lavoro = { cosa, fatti: 0, totale: 0 };
  api[`${azione}_modello`](nome).then((ok) => {
    if (!ok) { if (riga) riga.lavoro = null; stato.esiti.set(nome, { ok: false, cosa, codice: "occupato", messaggio: t("mod.occupato") }); prossimoLavoro(); disegna(); }
  });
}
function annullaLavoro(nome) {
  const k = stato.inCoda.findIndex((c) => c.nome === nome);
  if (k >= 0) { stato.inCoda.splice(k, 1); return disegna(); }
  api.annulla_lavoro(nome);
}
function cancellaModello(nome) {
  daConfermare.delete(nome);
  api.cancella_modello(nome).then((r) => {
    if (!r.ok) stato.esiti.set(nome, { ok: false, cosa: "cancello", messaggio: r.codice === "occupato" ? t("mod.occupato") : "" });
    else annuncia(t("mod.cancellato", { peso: gb(r.byte || 0) }));
    aggiornaModelli();
  });
}
function togliModello(nome) {
  api.togli_modello(nome).then((r) => {
    if (!r.ok) stato.esiti.set(nome, { ok: false, cosa: "cancello", messaggio: r.codice === "occupato" ? t("mod.occupato") : "" });
    else annuncia(t("mod.tolto"));
    aggiornaModelli();
  });
}

/* Aggiungere un modello da Hugging Face (Esperto): prima si controlla, poi si aggiunge all'elenco; scaricarlo è un
   passo a parte, con il suo pulsante. */
async function controllaModello(e) {
  e.preventDefault();
  const campo = $("#aggiungi-campo"), esito = (...figli) => $("#aggiungi-esito").replaceChildren(...figli);
  const testo = campo.value.trim();
  if (!testo) return;
  esito(el("p", { class: "esito" }, t("agg.controllo")));
  const r = await api.controlla_modello(testo);
  if (!r.ok) return esito(el("p", { class: "esito errore" }, t(`agg.no.${r.codice}`)));
  esito(el("p", { class: "esito" },
    el("span", {}, el("b", {}, r.repo), " ", t("agg.si", { peso: gb(r.mega * 1e6), licenza: r.licenza || t("agg.licenza_ignota") })),
    el("button", { class: "btn primario", onclick: async () => {
      const a = await api.aggiungi_modello(r.repo, r.mega, r.licenza);
      if (!a.ok) return esito(el("p", { class: "esito errore" }, t("agg.no.forma")));
      campo.value = "";
      esito(el("p", { class: "esito ok" }, icona("fatto"), t("agg.fatto")));
      aggiornaModelli();
    } }, t("agg.aggiungi"))));
}

function aggiornaModelli() {
  return api.modelli().then((m) => { stato.modelli = m; prossimoLavoro(); disegna(); });
}

/* --- impostazioni --------------------------------------------------------------------------------------------------- */
let impostazioniFatte = false;
const aggiornatori = [];
function disegnaImpostazioni() {
  if (!impostazioniFatte) {
    impostazioniFatte = true;
    aggiornatori.length = 0;
    const i = () => stato.info;
    const soloEsperto = () => el("span", { class: "pastiglia" }, t("esperto"));
    const riga = (chiave, controllo, classe) => el("div", { class: "impostazione" + (classe ? ` ${classe}` : "") },
      el("div", { class: "cosa" }, el("h3", {}, t(`imp.${chiave}`), classe === "solo-esperto" && soloEsperto()), el("p", { id: `imp-${chiave}-testo` }, t(`imp.${chiave}.testo`))), controllo);
    const scelte = (chiave, valori, etichetta = (v) => t(`${chiave}.${v}`), spiega) => {
      const g = el("div", { class: "scelta", role: "group", "aria-label": t(`imp.${chiave}`) }, valori.map((v) =>
        el("button", { "data-valore": String(v), "data-spiega": spiega ? spiega(v) : null, onclick: () => imposta(chiave, v) }, etichetta(v))));
      aggiornatori.push(() => $$("button", g).forEach((b) => b.setAttribute("aria-pressed", String(String(i()[chiave]) === b.dataset.valore))));
      return g;
    };
    const levetta = (chiave) => {
      const b = el("button", { class: "levetta", role: "switch", "aria-label": t(`imp.${chiave}`), onclick: () => imposta(chiave, !i()[chiave]) }, el("i"));
      aggiornatori.push(() => b.setAttribute("aria-checked", String(!!i()[chiave])));
      return b;
    };
    const GRUPPI = [...(i().prova ? ["prova"] : []), "trascrizione", "file", "avvisi", "aspetto", "calam"];
    const gruppo = (chiave, ...righe_) => el("section", { class: "gruppo", id: `g-${chiave}` }, el("h2", {}, t(`imp.g.${chiave}`)), el("div", { class: "foglio" }, righe_));
    const schermo = $("#schermo-impostazioni");
    const voci_ = GRUPPI.map((g) => el("button", { onclick: () => $(`#g-${g}`).scrollIntoView({ behavior: "smooth", block: "start" }) }, t(`imp.g.${g}`)));
    $("#indice-imp").replaceChildren(...voci_);
    const segna = () => {  // nell'indice è acceso il gruppo che si sta leggendo
      const cima = schermo.getBoundingClientRect().top + 140;
      const fondo = schermo.scrollTop + schermo.clientHeight >= schermo.scrollHeight - 4;
      let k = GRUPPI.findLastIndex((g) => $(`#g-${g}`).getBoundingClientRect().top <= cima);
      if (fondo) k = GRUPPI.length - 1;
      voci_.forEach((b, n) => b.setAttribute("aria-current", String(n === Math.max(k, 0))));
    };
    schermo.onscroll = segna;
    aggiornatori.push(segna);
    // cosa scrive Calam, con un nome d'esempio: cambia con le scelte qui sopra
    const esempio = el("p", { class: "esempio" });
    aggiornatori.push(() => {
      const nomi = { txt: "lezione.txt", orari: "lezione - orari.txt", srt: "lezione.srt" };
      esempio.replaceChildren(t("imp.esempio", { dove: i().cartella_uscita ? t("imp.esempio.cartella") : t("imp.esempio.accanto") }), " ",
        ...(i().formati || []).flatMap((f, n) => [n ? " · " : "", el("b", {}, nomi[f])]));
    });

    // formati: più di uno, almeno uno
    // il testo si salva sempre (il pulsante resta acceso e fermo); orari e sottotitoli si aggiungono
    const formati = el("div", { class: "scelta piu", role: "group", "aria-label": t("imp.formati") }, ["txt", "orari", "srt"].map((f) =>
      el("button", { "data-valore": f, "data-spiega": t(`formato.${f}.spiega`), disabled: f === "txt", onclick: () => cambiaFormato(f) }, icona("fatto"), t(`formato.${f}`))));
    aggiornatori.push(() => $$("button", formati).forEach((b) => b.setAttribute("aria-pressed", String(i().formati.includes(b.dataset.valore)))));

    // dove salvare
    const dove = el("div", { class: "dove" });
    aggiornatori.push(() => {
      const c = i().cartella_uscita;
      dove.replaceChildren(
        el("div", { class: "scelta", role: "group", "aria-label": t("imp.uscita") },
          el("button", { "aria-pressed": String(!c), onclick: () => { stato.info.cartella_uscita = null; api.imposta("cartella_uscita", null); disegna(); } }, t("imp.uscita.accanto")),
          el("button", { "aria-pressed": String(!!c), onclick: scegliUscita }, c ? t("imp.uscita.cartella") : t("imp.uscita.scegli"))),
        ...(c ? [el("button", { class: "collegamento piccolo percorso", title: c, onclick: () => api.apri(c) }, c)] : []));
    });

    // modello a mano (solo Esperto)
    const tendina = el("select", { class: "tendina", "aria-label": t("imp.modello"), onchange: (e) => imposta("modello", e.target.value) });
    aggiornatori.push(() => {
      const righe_ = stato.modelli?.righe || [];
      tendina.replaceChildren(el("option", { value: "auto" }, t("imp.modello.auto")),
        ...righe_.map((x) => el("option", { value: x.nome, disabled: x.dove === "manca" }, x.titolo + (x.dove === "manca" ? ` (${t("mod.da_scaricare")})` : ""))));
      tendina.value = i().modello || "auto";
    });

    // glossario (solo Esperto, solo Whisper): si salva mentre si scrive, poco dopo l'ultimo tasto
    let attesaGlossario;
    const glossario = el("textarea", { class: "campo glossario", rows: "3", spellcheck: "false", maxlength: "600",
      "aria-label": t("imp.glossario"), "aria-describedby": "imp-glossario-testo", placeholder: t("imp.glossario.esempio"),
      oninput: (e) => {
        clearTimeout(attesaGlossario);
        attesaGlossario = setTimeout(() => { stato.info.glossario = e.target.value; api.imposta("glossario", e.target.value); }, 500);
      } });
    aggiornatori.push(() => { if (document.activeElement !== glossario) glossario.value = i().glossario || ""; });
    // chi parla: se il modello manca, si scarica da qui (in Facile la lista dei modelli non si vede)
    const statoPersone = el("span", { class: "tenue", role: "status" });
    const scaricaPersone = el("button", { class: "btn primario", onclick: () => accoda("sortformer", "scarica") }, icona("scarica"), t("imp.chi_parla.scarica"));
    // spento «Chi parla», il modello si può cancellare da qui (con una conferma, come nella schermata Modelli)
    const cancellaPersone = el("button", { class: "collegamento piccolo", onclick: () => { daConfermare.add("sortformer"); disegna(); } });
    const domanda = el("span", {});
    const confermaPersone = el("span", { class: "conferma" }, domanda,
      el("button", { class: "collegamento piccolo", onclick: () => cancellaModello("sortformer") }, t("si")),
      el("button", { class: "collegamento piccolo", onclick: () => { daConfermare.delete("sortformer"); disegna(); } }, t("no")));
    const chiParla = el("div", { class: "chi-parla-controllo" }, statoPersone, scaricaPersone, cancellaPersone, confermaPersone, levetta("chi_parla"));
    aggiornatori.push(() => {
      const r = stato.modelli?.righe.find((x) => x.nome === "sortformer");
      const lavoro = r?.lavoro || (stato.inCoda.some((c) => c.nome === "sortformer") ? { cosa: "coda" } : null);
      const cancellabile = !i().chi_parla && r?.dove === "calam" && !lavoro;
      if (!cancellabile) daConfermare.delete("sortformer");
      scaricaPersone.hidden = !(i().chi_parla && r && r.dove === "manca" && !lavoro);
      cancellaPersone.hidden = !cancellabile || daConfermare.has("sortformer");
      confermaPersone.hidden = !cancellabile || !daConfermare.has("sortformer");
      if (r) {
        const peso = `${Math.round(r.byte / 1e6)} MB`;
        cancellaPersone.textContent = t("imp.chi_parla.cancella", { peso });
        domanda.textContent = t("mod.cancella_davvero", { peso });
      }
      statoPersone.textContent = lavoro ? scrittaLavoro(lavoro).scritta : "";
    });
    const rigaGlossario = el("div", { class: "impostazione solo-esperto" },
      el("div", { class: "cosa" }, el("h3", {}, t("imp.glossario"), soloEsperto(), el("span", { class: "pastiglia" }, t("solo_whisper"))),
        el("p", { id: "imp-glossario-testo" }, t("imp.glossario.testo"))), glossario);

    // velocità e qualità: si sceglie nella schermata Modelli, qui si vede cosa è scelto
    // con la scheda video non c'è niente da scegliere: Calam usa sempre il modello migliore
    const cuda = i().dispositivo === "cuda";
    const profilo = cuda
      ? el("button", { class: "btn", onclick: () => vai("modelli") }, t("imp.profilo_scheda.vedi"))
      : scelte("profilo", i().profili || ["veloce", "preciso"], (v) => t(`profilo.${v}`), (v) => t(`imp.profilo_riga.${v}`));
    if (!cuda) aggiornatori.push(() => {  // il più preciso vuole 16 GB di memoria
      const b = $('[data-valore="preciso"]', profilo), no = (stato.modelli?.scelte?.preciso || ["cohere"])[0] !== "cohere";
      if (b) { b.disabled = no; b.dataset.spiega = no ? t("scelta.serve_memoria") : t("imp.profilo_riga.preciso"); }
    });

    // cartella dei modelli (solo Esperto)
    const cartellaEsito = el("span", { class: "tenue", role: "status" });
    const cartellaPercorso = el("button", { class: "collegamento piccolo percorso", onclick: () => stato.modelli && api.apri(stato.modelli.cartella) });
    const cartellaSposta = el("button", { class: "btn", onclick: async () => {
      const r = await api.scegli_cartella("modelli");
      if (r.ok) { cartellaEsito.textContent = t("imp.cartella_modelli.fatto"); aggiornaModelli(); }
      else if (r.codice || r.messaggio) cartellaEsito.textContent = r.codice ? t(`imp.cartella_modelli.${r.codice}`) : r.messaggio;
    } }, t("imp.cartella_modelli.sposta"));
    aggiornatori.push(() => {
      cartellaPercorso.textContent = cartellaPercorso.title = stato.modelli?.cartella || i().cartella_modelli || "";
      cartellaSposta.hidden = !!stato.modelli?.fissata;
    });
    const cartella = el("div", { class: "dove" }, cartellaSposta, cartellaPercorso, cartellaEsito);

    const aggiorna = el("div", { class: "aggiornamenti" });
    const esito = el("span", { class: "tenue", role: "status" });
    aggiorna.append(esito, el("button", { class: "btn", onclick: async () => {
      esito.textContent = t("imp.aggiornamenti.cerco");
      const v = await api.controlla_aggiornamenti();
      esito.textContent = v?.errore ? t("imp.aggiornamenti.errore") : v ? t("imp.aggiornamenti.nuova", { versione: v.prova ? t("versione.prova", { versione: v.versione }) : v.versione }) : t("imp.aggiornamenti.nessuna");
      if (v?.versione) mostraAggiornamento(v);
    } }, t("imp.aggiornamenti.controlla")));

    // rapporto di prova (solo nelle versioni 0.x): si salva sul Desktop e si manda a mano
    const rapportoEsito = el("span", { class: "tenue", role: "status" });
    const rapporto = el("div", { class: "aggiornamenti" }, rapportoEsito, el("button", { class: "btn primario", onclick: async () => {
      rapportoEsito.textContent = t("imp.rapporto.scrivo");
      const r = await api.salva_rapporto();
      rapportoEsito.textContent = r.ok ? t("imp.rapporto.fatto", { nome: r.nome }) : t("imp.rapporto.errore", { messaggio: r.messaggio || "" });
    } }, t("imp.rapporto.salva")));

    $("#impostazioni").replaceChildren(
      ...(i().prova ? [gruppo("prova",
        el("div", { class: "impostazione" }, el("div", { class: "cosa" }, el("h3", {}, t("imp.rapporto", { versione: i().versione })), el("p", {}, t(i().telemetria_disponibile ? "imp.rapporto.testo.anche" : "imp.rapporto.testo"))), rapporto),
        i().telemetria_disponibile && riga("telemetria", levetta("telemetria")))] : []),
      gruppo("trascrizione",
        riga(cuda ? "profilo_scheda" : "profilo_riga", profilo),
        riga("pulita", scelte("pulita", [true, false], (v) => t(v ? "imp.pulita.si" : "imp.pulita.no"), (v) => t(v ? "imp.pulita.si.spiega" : "imp.pulita.no.spiega"))),
        riga("modello", tendina, "solo-esperto"),
        riga("chi_parla", chiParla),
        rigaGlossario,
        riga("prepara", levetta("prepara"), "solo-esperto")),
      gruppo("file",
        riga("formati", formati),
        riga("uscita", dove),
        el("div", { class: "impostazione riga-esempio" }, esempio),
        riga("intestazione", levetta("intestazione"), "solo-esperto"),
        riga("segna_incerti", levetta("segna_incerti"), "solo-esperto")),
      gruppo("avvisi",
        riga("notifica_coda", levetta("notifica_coda")),
        riga("notifica_file", levetta("notifica_file"), "solo-esperto")),
      gruppo("aspetto",
        riga("tema", scelte("tema", ["chiaro", "scuro", "sistema"])),
        riga("lingua_app", scelte("lingua_app", ["sistema", "it", "en"])),
        riga("modalita", scelte("modalita", ["facile", "esperto"], (v) => t(v)))),
      gruppo("calam",
        el("div", { class: "impostazione" }, el("div", { class: "cosa" }, el("h3", {}, t("imp.versione", { versione: i().versione })), el("p", {}, t("imp.versione.testo"))), aggiorna),
        riga("aggiornamenti", levetta("aggiornamenti"), "solo-esperto"),
        riga("anteprime", levetta("anteprime"), "solo-esperto"),
        riga("cartella_modelli", cartella, "solo-esperto"),
        el("div", { class: "impostazione solo-esperto" }, el("div", { class: "cosa" }, el("h3", {}, t("imp.benvenuto"), soloEsperto()), el("p", {}, t("imp.benvenuto.testo"))),
          el("button", { class: "btn", onclick: () => { stato.benvenuto = true; benPartito = false; disegna(); } }, t("imp.benvenuto.apri"))),
        el("div", { class: "impostazione" }, el("div", { class: "cosa" }, el("h3", {}, t("imp.licenza")), el("p", {}, t("imp.licenza.testo"))))),
      el("p", { class: "altre-in-esperto solo-facile" }, t("imp.altre"), " ",
        el("button", { class: "collegamento", onclick: () => imposta("modalita", "esperto") }, t("imp.altre.mostra"))));
  }
  aggiornatori.forEach((f) => f());
}
function scegliUscita() {
  api.scegli_cartella("uscita").then((r) => { if (r.ok) { stato.info.cartella_uscita = r.cartella; disegna(); } });
}
/* «Aggiorna a 0.1.3»: Calam scarica l'installer, controlla l'impronta, lo installa e si riapre. Solo dopo il clic. */
function mostraAggiornamento(v) {
  let b = $("#aggiornamento");
  if (!b) {
    b = el("button", { class: "nuova-versione", id: "aggiornamento", onclick: aggiornaOra });
    $(".barra .destra").prepend(b);
  }
  b.dataset.versione = v.prova ? t("versione.prova", { versione: v.versione }) : v.versione;
  scriviAggiornamento(t("nuova_versione", { versione: b.dataset.versione }), t("nuova_versione.titolo"));
}
function scriviAggiornamento(testo, titolo = "") {
  const b = $("#aggiornamento");
  if (!b) return;
  b.textContent = testo;
  b.title = titolo;
}
async function aggiornaOra() {
  const b = $("#aggiornamento");
  const r = await api.aggiorna_ora();
  if (r.codice === "scarico") { b.disabled = true; scriviAggiornamento(t("aggiorno.scarico", { quanto: "" })); }
  else if (r.codice === "occupato" || r.codice === "registra") {
    scriviAggiornamento(t(`aggiorno.${r.codice}`));
    setTimeout(() => scriviAggiornamento(t("nuova_versione", { versione: b.dataset.versione }), t("nuova_versione.titolo")), 5000);
  }
}
function eventoAggiornamento(e) {
  const b = $("#aggiornamento");
  if (!b) return;
  if (e.errore) {
    b.disabled = false;
    scriviAggiornamento(t(`aggiorno.errore.${e.errore}`), t("nuova_versione.titolo"));
  } else if (e.installo) scriviAggiornamento(t("aggiorno.installo"));
  else scriviAggiornamento(t("aggiorno.scarico", { quanto: e.totale ? ` ${Math.min(100, Math.round(100 * e.fatti / e.totale))}%` : "" }));
}

/* --- spiegazioni al passaggio del mouse ------------------------------------------------------------------------------- */
let spiegaTimer = null;
function mostraSpiega(n) {
  const b = $("#spiega");
  b.textContent = n.dataset.spiega;
  b.hidden = false;
  const r = n.getBoundingClientRect(), larghezza = b.offsetWidth, altezza = b.offsetHeight;
  const x = Math.min(Math.max(8, r.left + r.width / 2 - larghezza / 2), innerWidth - larghezza - 8);
  const sotto = r.bottom + 8 + altezza < innerHeight;
  b.style.left = `${x}px`;
  b.style.top = `${sotto ? r.bottom + 8 : r.top - altezza - 8}px`;
  n.setAttribute("aria-describedby", "spiega");
}
function nascondiSpiega(n) {
  clearTimeout(spiegaTimer);
  $("#spiega").hidden = true;
  n?.removeAttribute?.("aria-describedby");
}

/* --- azioni --------------------------------------------------------------------------------------------------------- */
function annuncia(testo) { $("#annuncio").textContent = testo; }
function aggiunte(nuove, resta = false) {
  for (const v of nuove) if (!stato.voci.some((x) => x.id === v.id)) stato.voci.push(v);
  if (nuove.length) {
    annuncia(nuove.length === 1 ? t("annuncio.aggiunto", { nome: nuove[0].nome }) : t("annuncio.aggiunti", { n: nuove.length }));
    if (stato.benvenuto) chiudiBenvenuto(); else if (stato.schermo !== "coda" && !resta) vai("coda");
  }
  disegna();
}
function togli(id) {
  api.togli(id).then((ok) => { if (ok) { stato.voci = stato.voci.filter((v) => v.id !== id); disegna(); } });
}
function riprova(id) {
  api.riprova(id).then((nuova) => {
    if (!nuova) return;
    Object.assign(stato.voci.find((v) => v.id === id) || {}, nuova);
    disegnaCoda();
    if (stato.lavora === false && nuova.stato === "attesa") parti();
  });
}
function parti() {
  stato.scelta = null;
  api.trascrivi().then((ok) => { if (ok) { stato.lavora = true; stato.pausa = false; stato.fermando = false; disegnaCoda(); } });
}
async function copia(id, bottone) {
  const testo = testi.get(id) ?? await api.testo(id);
  testi.set(id, testo);
  try { await navigator.clipboard.writeText(testo); } catch { return; }
  annuncia(t("annuncio.copiato"));
  if (bottone) {
    bottone.classList.add("copiato");
    setTimeout(() => bottone.classList.remove("copiato"), 1400);
  }
}
function allarga(si) {
  stato.allargato = si;
  $("#coda-corpo").classList.toggle("allargato", si);
  rientra($("#coda-corpo"));
  $("#allarga use").setAttribute("href", si ? "#i-riduci" : "#i-allarga");
  $("#allarga").setAttribute("aria-label", t(si ? "coda.torna" : "testo.allarga"));
  $("#allarga").title = t(si ? "coda.torna" : "testo.allarga");
  disegnaCoda();
}

window.calam = {
  evento(e) {
    if (e.tipo === "voce") {
      const i = stato.voci.findIndex((v) => v.id === e.voce.id);
      if (i >= 0) {
        const prima = stato.voci[i].stato;
        stato.voci[i] = { ...stato.voci[i], ...e.voce };
        if (e.voce.stato !== "corso") parziali.delete(e.voce.id);
        if (e.voce.stato === "fatto" && prima !== "fatto") { dimentica(e.voce.id); annuncia(t("annuncio.trascritto", { nome: e.voce.nome })); }
        if (e.voce.stato === "errore" && prima !== "errore") annuncia(`${e.voce.nome}: ${motivo(e.voce)}`);
        if (e.voce.stato === "fatto" && e.voce.avviso) annuncia(`${e.voce.nome}: ${nomeAvviso(e.voce)}`);
      }
    } else if (e.tipo === "avanzamento") {
      const v = stato.voci.find((x) => x.id === e.id);
      if (v) Object.assign(v, { fatti: e.fatti, pezzi: e.pezzi });
    } else if (e.tipo === "testo") {
      const finora = (parziali.get(e.id) || []).slice(0, e.da).concat(e.blocchi);
      parziali.set(e.id, finora);
    } else if (e.tipo === "onda") {
      const v = stato.voci.find((x) => x.id === e.id);
      if (v) v.onda = e.onda;
    } else if (e.tipo === "aggiunte") return aggiunte(e.voci, !!e.resta);
    else if (e.tipo === "registra") return eventoRegistra(e);
    else if (e.tipo === "registrazioni") return eventoRegistrazioni(e);
    else if (e.tipo === "livello_microfono") return eventoLivelloMicrofono(e);
    else if (e.tipo === "prepara") { stato.prepara = e.cosa; if (e.pronta !== undefined) stato.pronta = e.pronta; }
    else if (e.tipo === "via") {
      stato.lavora = true; stato.prepara = null;
      stato.scelta = null;  // parte un giro: la vista segue il file che Calam trascrive
      for (const nuova of e.voci) Object.assign(stato.voci.find((v) => v.id === nuova.id) || {}, nuova);
    } else if (e.tipo === "pausa") stato.pausa = e.si;
    else if (e.tipo === "aggiorno") return eventoAggiornamento(e);
    else if (e.tipo === "prova_pc") return eventoProva(e);
    else if (e.tipo === "pc") return pcCambiato();
    else if (e.tipo === "finito") { stato.lavora = false; stato.pausa = false; stato.fermando = false; }
    else if (e.tipo === "modello") {
      const riga = stato.modelli?.righe.find((x) => x.nome === e.nome);
      if (riga) riga.lavoro = e.lavoro;
      if (e.esito) { stato.esiti.set(e.nome, e.esito); return void aggiornaModelli(); }
      if (e.lavoro && aggiornaBarra(e.nome, e.lavoro)) return;
      return disegna();
    }
    disegnaCoda();
    if (stato.schermo === "registrazioni") disegnaElencoRegistrazioni();  // lo stato delle righe segue la coda
  },
};

/* La scheda video non è più quella dell'ultima volta, o non risponde: cambiano dispositivo, consigli e stime. */
async function pcCambiato() {
  if (!stato.info) return;   // la pagina non ha ancora chiesto niente: lo saprà da sola
  const { scheda, memoria_scheda_gb, dispositivo, profilo, profilo_di_base, voci } = await api.stato_iniziale();
  Object.assign(stato.info, { scheda, memoria_scheda_gb, dispositivo, profilo, profilo_di_base });
  stato.voci = voci;
  impostazioniFatte = false;   // alcune righe dipendono dal dispositivo
  disegna();
  aggiornaModelli();
}

function collega() {
  $$("[data-vai]").forEach((b) => b.addEventListener("click", () => vai(b.dataset.vai)));
  addEventListener("resize", segniScorrono);
  document.fonts?.ready.then(segniScorrono);
  $$(".interruttore button").forEach((b) => b.addEventListener("click", () => imposta("modalita", b.dataset.modalita)));
  $("#cambia-tema").addEventListener("click", () => imposta("tema", document.documentElement.dataset.tema === "scuro" ? "chiaro" : "scuro"));
  document.addEventListener("click", (e) => { if (e.target.closest("[data-azione=scegli]")) api.scegli_file().then(aggiunte); });
  $("#avvia").addEventListener("click", parti);
  $("#pausa").addEventListener("click", () => api.pausa().then((ok) => { if (ok) { stato.pausa = true; disegnaCoda(); } }));
  $("#riprendi").addEventListener("click", () => api.riprendi().then((ok) => { if (ok) { stato.pausa = false; disegnaCoda(); } }));
  $("#ferma").addEventListener("click", () => api.ferma_subito().then((ok) => { if (ok) { stato.fermando = true; stato.pausa = false; disegnaCoda(); } }));
  $("#svuota").addEventListener("click", () => api.svuota_fatti().then(() => { stato.voci = stato.voci.filter((v) => !FINITI.includes(v.stato)); stato.scelta = null; disegna(); }));
  $("#allarga").addEventListener("click", () => allarga(!stato.allargato));
  $("#torna").addEventListener("click", () => allarga(false));
  $("#persone-testo").addEventListener("click", () => { const v = voceDelTesto(); if (!v) return; if (personeDi === v.id) chiudiPersone(); else apriPersone(v.id); });
  $("#copia-testo").addEventListener("click", (e) => { const v = voceDelTesto(); if (v && v.stato === "fatto") copia(v.id, e.currentTarget); });
  $("#reg-apri-cartella").addEventListener("click", () => api.apri(reg.cartella));
  $("#cerca-testo").addEventListener("click", () => (rev.aperta ? chiudiCerca() : apriCerca()));
  $("#correggi-testo").addEventListener("click", () => correggiSiNo(!rev.correggi));
  document.addEventListener("keydown", (e) => {  // Ctrl+F: cerca nel testo che si sta guardando
    if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "f" && rev.vista && !$("#schermo-coda").hidden) { e.preventDefault(); apriCerca(); }
  });
  $("#ben-vai").addEventListener("click", primaChiedi(benVai));
  $("#ben-salta").addEventListener("click", primaChiedi(chiudiBenvenuto));
  $("#ben-esperto").addEventListener("click", primaChiedi(() => { imposta("modalita", "esperto"); chiudiBenvenuto(); vai("modelli"); }));
  // è una scelta: Esc non la salta. Fermare solo «cancel» non basta, al secondo Esc di fila la finestrella si chiude
  $("#tel-dialogo").addEventListener("cancel", (e) => e.preventDefault());
  $("#tel-dialogo").addEventListener("keydown", (e) => { if (e.key === "Escape") e.preventDefault(); });
  $("#apri-modelli").addEventListener("click", () => stato.modelli && api.apri(stato.modelli.cartella));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !e.defaultPrevented) { nascondiSpiega(); if (stato.allargato) allarga(false); } });

  // spiegazioni: al passaggio del mouse o quando l'elemento prende il fuoco con la tastiera
  document.addEventListener("mouseover", (e) => {
    const n = e.target.closest?.("[data-spiega]");
    clearTimeout(spiegaTimer);
    if (n) spiegaTimer = setTimeout(() => mostraSpiega(n), 350); else nascondiSpiega();
  });
  document.addEventListener("focusin", (e) => { const n = e.target.closest?.("[data-spiega]"); if (n && n.matches(":focus-visible")) mostraSpiega(n); });
  document.addEventListener("focusout", (e) => nascondiSpiega(e.target));

  // trascinare file: Python legge i percorsi veri (vedi __init__.py); qui solo l'evidenza e niente apertura del file
  let dentro = 0;
  const diFile = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
  document.addEventListener("dragenter", (e) => { if (!diFile(e)) return; e.preventDefault(); dentro++; document.body.classList.add("trascinando"); });
  document.addEventListener("dragleave", (e) => { if (diFile(e) && --dentro <= 0) { dentro = 0; document.body.classList.remove("trascinando"); } });
  document.addEventListener("dragover", (e) => e.preventDefault());
  document.addEventListener("drop", (e) => { e.preventDefault(); dentro = 0; document.body.classList.remove("trascinando"); });
  addEventListener("resize", () => { for (const x of tratti.values()) x.el.classList.toggle("stretto", x.el.offsetWidth < 72); });
  addEventListener("focus", () => api.fuoco(true));
  addEventListener("blur", () => api.fuoco(false));
  setInterval(() => { if (stato.lavora && !stato.pausa) disegnaCoda(); }, 1000);
}

async function avvia(ponte) {
  api = ponte;
  stato.info = await api.stato_iniziale();
  stato.voci = stato.info.voci || [];
  const prova_ = new URLSearchParams(location.search);  // solo per le foto di prova: un file scelto, il modello pronto
  if (prova_.get("prova")) { stato.scelta = stato.voci[Number(prova_.get("scelta")) - 1]?.id ?? null; stato.pronta = !!prova_.get("pronta"); }
  stato.lavora = !!stato.info.lavora;
  stato.pausa = !!stato.info.in_pausa;
  stato.benvenuto = !stato.info.benvenuto_fatto;
  collega();
  allarga(false);
  disegna();
  api.fuoco(document.hasFocus());
  aggiornaModelli();
  if (stato.info.aggiornamenti) api.controlla_aggiornamenti().then((v) => v?.versione && mostraAggiornamento(v)).catch(() => {});
}

const parametri = new URLSearchParams(location.search);
if (location.protocol === "file:" || parametri.has("prova")) {
  // per le foto del README: niente passaggi graduali, che si fotograferebbero a metà
  if (parametri.has("foto")) document.head.append(el("style", {}, "*, *::before, *::after { transition: none !important; }"));
  avvia(provaApi(parametri)).then(() => {
    if (parametri.get("schermo")) vai(parametri.get("schermo"));
    if (parametri.get("allargato")) allarga(true);
    if (parametri.get("pannello") === "persone") {  // foto del README: Chi parla aperto, fino a «Chi dice cosa»
      apriPersone(stato.voci[0].id);
      setTimeout(() => { const s = $("#scritto"), c = $(".chi-dice"); if (c) s.scrollTop = c.offsetTop - s.offsetTop - 330; }, 200);
    }
    if (parametri.get("pannello") === "testo") setTimeout(() => {  // foto del README: cerca aperta, un paragrafo che si ascolta
      apriCerca(); rev.cerca = "Ferrari"; ascolta(3);
    }, 200);
  });
} else {
  window.addEventListener("pywebviewready", () => avvia(window.pywebview.api));
}

/* --- dati di prova (solo nel browser) --------------------------------------------------------------------------------- */
function provaApi(p) {
  const adesso = Date.now() / 1000, prova = p.get("prova") || "";
  const frasi = [
    [2465, "Before the break someone asked whether the cheaper supplier is also the cleaner one, and the honest answer is that it depends on what you measure."],
    [2518, "If you only count the kilograms of waste per kilogram of product, supplier B wins easily, almost by a factor of two."],
    [2560, "But supplier B ships from much further away and uses a solvent that has to be recovered with a lot of heat."],
    [2652, "So the point about life cycle assessment is that you cannot look at the solvent alone, you have to look at where it ends up after the reaction."],
    [2681, "If we take last week's example, the ethyl acetate route looked greener on paper, but once you count the energy for the distillation the picture changes completely."],
    [2718, "That is why the metrics we use in this course always come in pairs: one for the mass, one for the energy."],
    [2752, "Let me show you the table for the three routes, and then we will discuss which one you would choose"]];
  const base = { modello_scelto: null, lingua_scelta: false, uscite: [], messaggio: "", codice: null, fatti: 0, pezzi: 0, secondi: 0, stima: null, lingua: null, avviso: null, incerte: null, tratti: [] };
  let voci = [
    { ...base, id: "v1", nome: "Nota vocale 9 dicembre.m4a", durata: 480, stato: "fatto", secondi: 9, incerte: 0.004,
      titolo_motore: "Cohere Transcribe 2.0", uscite: ["C:\\Registrazioni\\Nota vocale 9 dicembre.txt"] },
    { ...base, id: "v2", nome: "Seminario sulla sostenibilità 26 novembre.mp4", durata: 4500, stato: "corso",
      stima: 60, fatti: 62, pezzi: 100, partito: adesso - 37, titolo_motore: "Cohere Transcribe 2.0" },
    { ...base, id: "v3", nome: "Riunione di progetto 4 dicembre.mp4", durata: 9180, stato: "attesa", stima: 122 },
    { ...base, id: "v4", nome: "Lezione di storia 3 dicembre.mp4", durata: 5280, stato: "attesa", stima: 70 },
    { ...base, id: "v5", nome: "Intervista registrata male.wav", durata: 0, stato: "errore", codice: "illeggibile", messaggio: "Non riesco a leggere Intervista registrata male.wav: Invalid data found when processing input" },
  ];
  const inglese = p.get("lingua") === "en";
  if (p.get("pannello") === "testo") voci[0] = { ...voci[0], nome: "Lezione sugli impianti antincendio.m4a", durata: 5400, secondi: 62,
    uscite: ["C:\\Registrazioni\\Lezione sugli impianti antincendio.txt"] };
  if (prova === "vuota" || prova === "benvenuto" || prova === "benvenuto-vuoto") voci = [];
  if (prova === "avvisi") {  // due file fatti con l'avviso: audio difficile in due tratti, e lingua che Cohere non conosce
    voci[1] = { ...voci[1], stato: "fatto", secondi: 61, incerte: 0.021, avviso: "difficile", tratti: [[1260, 1500], [3120, 3300]], uscite: ["C:\\Registrazioni\\Seminario sulla sostenibilità 26 novembre.txt"] };
    voci[2] = { ...voci[2], stato: "fatto", secondi: 98, incerte: 0.16, avviso: "lingua", uscite: ["C:\\Registrazioni\\Riunione di progetto 4 dicembre.txt"] };
    voci[3] = { ...voci[3], stato: "fatto", secondi: 66, incerte: 0.004, mancano: 1980, uscite: ["C:\\Registrazioni\\Lezione di storia 3 dicembre.txt"] };
    voci[4] = { ...voci[4], nome: "Presentazione muta.mp4", durata: 610, codice: "senza_audio", messaggio: "Presentazione muta.mp4 è un video senza audio." };
  }
  if (prova === "persone") {  // una riunione fatta con «Chi parla», e un'altra che sta riconoscendo le persone
    voci[0] = { ...voci[0], nome: "Riunione di progetto 4 dicembre.mp4", durata: 2700, secondi: 74, persone: 3, archivio: "x",
      uscite: ["C:\\Registrazioni\\Riunione di progetto 4 dicembre.txt"] };
    // per la foto del README la coda è ferma (le scelte sopra la tabella si vedono accese)
    voci[1] = p.get("pannello") === "persone" ? { ...voci[1], stato: "attesa", fatti: 0, pezzi: 0 } : { ...voci[1], fase: "persone", fatti: 41, pezzi: 100 };
  }
  if (prova === "pronta") voci = voci.slice(2, 4).concat({ ...base, id: "v6", nome: "Colloquio tesi 2 dicembre.m4a", durata: 2640, stato: "attesa", stima: 35, lingua: "it", lingua_scelta: true });
  if (inglese) {
    const nomi = [["Nota vocale 9 dicembre", "Voice note 9 December"], ["Seminario sulla sostenibilità 26 novembre", "Sustainability seminar 26 November"],
      ["Riunione di progetto 4 dicembre", "Project meeting 4 December"], ["Lezione di storia 3 dicembre", "History lecture 3 December"],
      ["Intervista registrata male", "Badly recorded interview"], ["Presentazione muta", "Silent presentation"], ["Colloquio tesi 2 dicembre", "Thesis meeting 2 December"],
      ["Lezione sugli impianti antincendio", "Fire safety lecture"], ["C:\\Registrazioni", "C:\\Recordings"]];
    const traduci = (x) => nomi.reduce((y, [it, en]) => y.replace(it, en), x);
    voci = voci.map((v) => ({ ...v, nome: traduci(v.nome), uscite: v.uscite.map(traduci) }));
  }
  const pcSenza = p.get("pc") === "processore";
  const stabile = p.has("stabile");  // per le foto del README: niente sezione Prova
  const info = { versione: stabile ? "0.6.0" : "0.6.0b3", prova: !stabile, telemetria_disponibile: !stabile && !p.has("senzatelemetria"), telemetria: false, telemetria_chiesta: Number(p.get("chiesta")) || 0, scheda: pcSenza ? null : "RTX 4060 Laptop GPU", memoria_scheda_gb: pcSenza ? null : 8, ram_gb: Number(p.get("ram")) || 16,
    dispositivo: pcSenza ? "cpu" : "cuda", profilo: pcSenza ? "veloce" : "preciso", profili: ["veloce", "preciso"],
    lingue: p.get("lingue") ? p.get("lingue").split(",") : [], lingue_cohere: ["ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt", "vi", "zh"],
    tema: p.get("tema") || "chiaro", modalita: p.get("modalita") || "facile", lingua_app: p.get("lingua") || "it", lingua_sistema: "it",
    modello: "auto", fonte_registrazione: p.get("fonte") || "microfono", pulita: true, intestazione: false, segna_incerti: false, chi_parla: prova === "persone", notifica_file: false, notifica_coda: true, aggiornamenti: true, prepara: true,
    benvenuto_fatto: !prova.startsWith("benvenuto"), formati: ["txt"], cartella_uscita: null,
    cartella_modelli: "C:\\Users\\tu\\.calam\\models", lavora: voci.some((v) => v.stato === "corso"), in_pausa: prova === "pausa", voci };
  const m = (nome, titolo, lingue, qualita, licenza, mega, gpu, cpu, dove, altro = {}) => ({ nome, titolo, uso: "", lingue, qualita, licenza, mega, repo: `autore/${nome}`,
    ora_gpu: gpu, ora_cpu: cpu, dove, fonte: dove === "altrove" ? "Buzz" : null, byte: dove === "manca" ? 0 : mega * 1e6, doppie: 0, consiglio: null, profili: [], lavoro: null, ...altro });
  const vuoto = prova === "benvenuto-vuoto" || p.get("modelli") === "vuoti";
  const righe = pcSenza ? [
    m("cohere-nano", "Cohere Transcribe 2.0 nano", "14 lingue", "molto buona", "Apache-2.0", 920, 18, 277, vuoto ? "manca" : "calam", { consiglio: "serve", profili: ["veloce"] }),
    m("cohere", "Cohere Transcribe 2.0", "14 lingue", "ottima", "Apache-2.0", 4300, 48, 720, "manca", { consiglio: "facoltativo", profili: ["preciso"] }),
    m("parakeet", "Parakeet TDT 0.6B v3", "25 lingue europee", "molto buona", "CC-BY-4.0", 2510, 65, 240, "manca", { profili: ["veloce", "preciso"] }),
    m("whisper-turbo", "Whisper Large V3 Turbo", "circa 100 lingue", "molto buona", "MIT", 1620, 120, 900, "manca", { profili: ["veloce", "preciso"] }),
    m("whisper-small", "Whisper small", "circa 100 lingue", "discreta", "MIT", 490, null, 900, vuoto ? "manca" : "altrove"),
  ] : [
    m("cohere", "Cohere Transcribe 2.0", "14 lingue", "ottima", "Apache-2.0", 4300, 48, 720, vuoto ? "manca" : "calam", { consiglio: "serve", profili: ["veloce", "preciso"] }),
    m("whisper-large", "Whisper Large V3", "circa 100 lingue", "molto buona", "MIT", 3090, 360, null, vuoto ? "manca" : "altrove", { profili: ["veloce", "preciso"] }),
    m("whisper-turbo", "Whisper Large V3 Turbo", "circa 100 lingue", "molto buona", "MIT", 1620, 120, 900, "manca"),
    m("cohere-nano", "Cohere Transcribe 2.0 nano", "14 lingue", "molto buona", "Apache-2.0", 920, 18, 277, "manca"),
    m("whisper-small", "Whisper small", "circa 100 lingue", "discreta", "MIT", 490, null, 900, "manca"),
    m("parakeet", "Parakeet TDT 0.6B v3", "25 lingue europee", "molto buona", "CC-BY-4.0", 2510, 65, 240, p.get("scarico") ? "manca" : "calam"),
    m("sortformer", "Sortformer 4spk v2", "tutte", "da misurare", "CC-BY-4.0", 471, 33, 150, prova === "persone" ? "calam" : "manca", { tipo: "persone" }),
  ];
  if (p.get("scarico")) righe.find((x) => x.nome === "parakeet").lavoro = { cosa: "scarico", fatti: 1050e6, totale: 2510e6 };
  const diCohere = ["ar", "de", "el", "en", "es", "fr", "it", "ja", "ko", "nl", "pl", "pt", "vi", "zh"];
  const diParakeet = ["bg", "hr", "cs", "da", "nl", "en", "et", "fi", "fr", "de", "el", "hu", "it", "pl", "pt", "ro", "ru", "sk", "sl", "es", "sv", "uk"];
  for (const x of righe) x.codici = x.nome.startsWith("cohere") ? diCohere : x.nome === "parakeet" ? diParakeet : null;
  const pocaMemoria = pcSenza && info.ram_gb < 16;
  const scelte = pcSenza
    ? { veloce: ["cohere-nano", "parakeet", "whisper-turbo"], preciso: [pocaMemoria ? "cohere-nano" : "cohere", "parakeet", "whisper-turbo"] }
    : { veloce: ["cohere", "whisper-large"], preciso: ["cohere", "whisper-large"] };
  // quello che serve davvero: il modello di base, più quello per le lingue segnate che Cohere non conosce
  const servono = () => Object.fromEntries(Object.entries(scelte).map(([nome, ordine]) => {
    const altre = info.lingue.filter((c) => !diCohere.includes(c));
    const extra = !altre.length ? [] : pcSenza && altre.every((c) => diParakeet.includes(c)) ? [ordine[1]] : [ordine[ordine.length - 1]];
    return [nome, [ordine[0], ...extra]];
  }));
  if (p.get("aggiunto")) righe.push(m("hf:autore/whisper-large-v3-italiano", "whisper-large-v3-italiano", "circa 100 lingue", "da misurare", "apache-2.0", 3090, null, null, "manca",
    { aggiunto: true, repo: "autore/whisper-large-v3-italiano", codici: null }));
  if (p.get("misure")) for (const x of righe) { x.misurato = x[pcSenza ? "misurato_cpu" : "misurato_gpu"] = x.dove === "calam"; if (x.ora_gpu) x.ora_gpu = Math.round(x.ora_gpu * 1.4); if (x.ora_cpu) x.ora_cpu = Math.round(x.ora_cpu * 1.4); }
  const voti = pcSenza
    ? { veloce: { qualita: 4, velocita: 4 }, preciso: pocaMemoria ? { qualita: 4, velocita: 4 } : { qualita: 5, velocita: 3 } }
    : { veloce: { qualita: 5, velocita: 5 }, preciso: { qualita: 5, velocita: 5 } };
  const provato = p.get("provato");
  const consigliataDopo = () => !pcSenza ? "preciso" : info.ram_gb >= 24 ? "preciso" : "veloce";
  const modelli = { cartella: info.cartella_modelli, libero_gb: 118.4, fissata: false, avviso_buzz: "", scelte, voti, servono: servono(),
    lingue_pronte: righe.some((x) => x.nome.startsWith("whisper") && x.dove !== "manca") ? null : [...new Set([...diCohere, ...(righe.some((x) => x.nome === "parakeet" && x.dove !== "manca") ? diParakeet : [])])],
    consigliata: provato ? consigliataDopo() : pcSenza ? "veloce" : "preciso", generale: pcSenza ? "veloce" : "preciso",
    verificato: !!provato || !!p.get("misure"), prova: { fattore: provato ? Number(provato) || 1.12 : null, in_corso: false },
    oltre: false, corretti: !!p.get("misure") || !!provato, righe };
  if (p.get("provando")) setTimeout(() => calam.evento({ tipo: "prova_pc", avanzamento: Number(p.get("provando")) }), 30);
  const testo = "[00:00:00] Allora, partiamo dai tempi di consegna: la proposta è chiudere entro fine gennaio con una prima versione da far provare a tre persone.\n\n[00:00:42] Poi la parte sui costi, che rivediamo la settimana prossima con i numeri veri.\n";
  const fai = (x) => Promise.resolve(x);
  const persone = { parola: info.lingua_app === "en" ? "Speaker" : "Persona", nomi: {}, uniti: {}, righe: [
    { persona: 0, secondi: 1260, inizio: 0, esempio: "Allora, partiamo dai tempi di consegna: la proposta è chiudere entro fine gennaio con una prima versione." },
    { persona: 1, secondi: 830, inizio: 42, esempio: "Poi la parte sui costi, che rivediamo la settimana prossima con i numeri veri." },
    { persona: 2, secondi: 95, inizio: 611, esempio: "Scusate, mi sentite adesso? Avevo le cuffie che non andavano." }] };
  persone.cambi = 0;
  const frasiEn = inglese && ["Let's start with the delivery dates: the plan is to finish by the end of January with a first version for three people to try.",
    "Then the costs, which we will go over next week with the real figures.", "Sorry, can you hear me now? My headphones were not working.",
    "Yes, we can hear you fine now.", "Great. Then let me explain the project from the start, so we agree on the costs.",
    "All right, I will take notes and send them to everyone."];
  if (inglese) persone.righe.forEach((x, k) => { x.esempio = frasiEn[k]; });
  if (p.get("pannello") === "persone") persone.nomi = { 0: "Marta", 1: "Luca", 2: "Sara" };
  persone.paragrafi = [[0, 0, "Allora, partiamo dai tempi di consegna: la proposta è chiudere entro fine gennaio con una prima versione da far provare a tre persone."],
    [42, 1, "Poi la parte sui costi, che rivediamo la settimana prossima con i numeri veri."], [611, 2, "Scusate, mi sentite adesso? Avevo le cuffie che non andavano."],
    [618, 0, "Sì, adesso ti sentiamo bene."], [624, 2, "Perfetto. Allora vi spiego il progetto dall'inizio, così ci capiamo sui costi."],
    [655, 1, "Va bene, intanto io prendo appunti e poi li giro a tutti."]].map(([inizio, persona, testo], k) => ({ inizio, fine: inizio + 5, persona, testo: frasiEn ? frasiEn[k] : testo }));
  const storiaCambi = [];
  // le registrazioni finte: un elenco, un microfono che sente, una registrazione che parte e si ferma davvero
  function registrazioniFinte() {
    const en = info.lingua_app === "en";
    const ora = new Date(), giorni = (g, h, m) => { const d = new Date(ora); d.setDate(d.getDate() - g); d.setHours(h, m, 0, 0); return d.toISOString(); };
    const nomeDel = (d) => `${en ? "Recording" : "Registrazione"} ${d.toLocaleDateString(en ? "en-GB" : "it-IT", { day: "numeric", month: "long" })} ${String(d.getHours()).padStart(2, "0")}.${String(d.getMinutes()).padStart(2, "0")}`;
    const ieri = giorni(1, 15, 30);
    const nomi = en ? [nomeDel(new Date(ieri)), "Project meeting", "Chemistry lecture", "Voice note", "Sustainability seminar"]
      : [nomeDel(new Date(ieri)), "Riunione di progetto", "Lezione di chimica", "Nota vocale", "Seminario sulla sostenibilità"];
    const cartella = "C:\\Users\\tu\\Documents\\Calam\\Registrazioni";
    let elenco = [
      { id: "r1", nome: nomi[0], inizio: ieri, secondi: 4320, fonte: "microfono", stato: "fatto" },
      { id: "r2", nome: nomi[1], inizio: giorni(1, 10, 2), secondi: 2820, fonte: "entrambi", stato: "corso", parte: 0.42 },
      { id: "r3", nome: nomi[2], inizio: giorni(2, 14, 15), secondi: 5460, fonte: "microfono", stato: "attesa" },
      { id: "r4", nome: nomi[3], inizio: giorni(3, 19, 40), secondi: 185, fonte: "microfono", stato: "fatto" },
      { id: "r5", nome: nomi[4], inizio: giorni(7, 9, 30), secondi: 7440, fonte: "entrambi", stato: "fatto" },
    ].map((r) => ({ ...r, file: `${cartella}\\${r.nome}.m4a` }));
    if (p.get("registrazioni") === "vuote") elenco = [];
    if (p.get("registrazioni") === "guasta") elenco[0].stato = "da_salvare";
    const manda = () => calam.evento({ tipo: "registrazioni", registrazioni: elenco, cartella, salvo: false });
    let giro = null, anteprima = null, secondi = 0, pausa = false;
    const voce = (k) => Math.max(0, Math.min(1, 0.42 + 0.3 * Math.sin(k / 3.1) * Math.sin(k / 7.3) + (Math.random() - 0.5) * 0.28));
    const avvia = (fonte) => {
      const partita = new Date(Date.now() - 1000 * Number(p.get("secondi") || 0));
      const riga = { id: `r${Date.now()}`, nome: nomeDel(partita), inizio: partita.toISOString(),
        secondi: 0, fonte, stato: "registra", file: `${cartella}\\nuova.m4a` };
      elenco.unshift(riga);
      secondi = Number(p.get("secondi") || 0); pausa = false;
      let k = 0;
      const pc = (x) => Math.max(0, voce(x + 40) - 0.25);
      if (p.get("secondi")) for (let j = 0; j < 160; j++) calam.evento({ tipo: "registra", stato: "registra", secondi, livelli: { microfono: voce(j), ...(fonte === "entrambi" ? { pc: pc(j) } : {}) } });
      giro = setInterval(() => {
        if (!pausa) secondi += 0.08;
        k++;
        calam.evento({ tipo: "registra", stato: pausa ? "pausa" : "registra", secondi, livelli: pausa ? { microfono: 0, pc: 0 } : { microfono: voce(k), ...(fonte === "entrambi" ? { pc: pc(k) } : {}) } });
      }, 80);
      setTimeout(manda, 30);
      return riga;
    };
    if (prova === "registra") setTimeout(() => avvia(p.get("fonte") || "entrambi"), 60);
    return {
      registrazioni: () => fai({ registrazioni: elenco, cartella, salvo: false }),
      microfoni: () => fai({ microfoni: [{ id: "m1", nome: "Gruppo microfoni (Realtek Audio)", predefinito: true }, { id: "m2", nome: "Cuffie USB" }], scelto: null }),
      anteprima_microfono: (si) => {
        clearInterval(anteprima);
        let k = 0;
        if (si) anteprima = setInterval(() => calam.evento({ tipo: "livello_microfono", livello: voce(k++) * 0.8 }), 90);
        return fai(true);
      },
      avvia_registrazione: (fonte) => new Promise((ok) => setTimeout(() => ok({ ok: true, id: avvia(fonte).id }), 500)),
      pausa_registrazione: (si) => { pausa = si; const r = elenco.find((x) => x.stato === "registra" || x.stato === "pausa"); if (r) r.stato = si ? "pausa" : "registra"; manda(); return fai(true); },
      ferma_registrazione: () => {
        clearInterval(giro);
        const r = elenco.find((x) => x.stato === "registra" || x.stato === "pausa");
        calam.evento({ tipo: "registra", stato: "salvo", secondi });
        setTimeout(() => { if (r) Object.assign(r, { stato: "attesa", secondi }); calam.evento({ tipo: "registra", stato: "fermo" }); manda(); }, 900);
        return fai({ ok: true });
      },
      togli_registrazione: (id) => { elenco = elenco.filter((x) => x.id !== id); manda(); return fai(true); },
      riprova_registrazione: (id) => { elenco.find((x) => x.id === id).stato = "da_trascrivere"; manda(); return fai({ ok: true }); },
      trascrivi_registrazione: () => fai({ ok: true }),
      apri_registrazione: () => fai({ ok: true, voce: "v1" }),
    };
  }
  // il testo da rivedere nel pannello (revisione.py): paragrafi con orari, due tratti incerti
  const LEZIONE = info.lingua_app === "en" ? [
    [0, "Good morning everyone. Today we pick up fire safety systems again and see how to choose the right detector for each room."],
    [72, "First a practical note: last week's slides are on the course portal, with the exercises prepared by Professor Ferrari."],
    [125, "The optical smoke detector works well in offices and corridors, where a fire almost always starts slowly and with a lot of smoke."],
    [220, "In kitchens a heat detector is used instead, because steam would set the alarm off all the time, ", "with a threshold of sixty-eight degrees", " as a rule."],
    [318, "We cover the standard on Thursday with Ferrari: today it is enough to know it sets the distance between one detector and the next."],
    [412, "One last thing: the group project. Groups ", "of four people at most", ", and the names go to Ferrari by Friday."],
  ] : [
    [0, "Buongiorno a tutti. Oggi riprendiamo il discorso sui sistemi antincendio e vediamo come si sceglie il rivelatore giusto per ogni ambiente."],
    [72, "Prima una cosa pratica: le slide della lezione scorsa sono sul portale, insieme agli esercizi che ha preparato il professor Ferrari."],
    [125, "Il rivelatore di fumo ottico va bene negli uffici e nei corridoi, dove un incendio parte quasi sempre lento e con tanto fumo."],
    [220, "Nelle cucine invece si usa quello termico, perché il vapore farebbe scattare l'allarme di continuo, ", "con una soglia di sessantotto gradi", " di solito."],
    [318, "Della norma parliamo giovedì con Ferrari: oggi ci basta sapere che fissa le distanze tra un rivelatore e l'altro."],
    [412, "Ultima cosa: il progetto di gruppo. Gruppi ", "di massimo quattro persone", ", e i nomi vanno mandati a Ferrari entro venerdì."],
  ];
  const riviste = new Map(), primaDi = new Map();
  const conta = (par) => par.reduce((n, x, k) => n + (x.pezzi.some((y) => y[1]) && !(k && par[k - 1].pezzi.at(-1)[1] && x.pezzi[0][1]) ? 1 : 0), 0);
  const rivista = (id) => {
    if (!riviste.has(id)) riviste.set(id, LEZIONE.map(([inizio, ...pezzi], k) => ({ inizio, fine: inizio + 60, persona: null,
      chi: prova === "persone" ? `${persone.parola} ${(k % 3) + 1}` : null, pezzi: pezzi.map((x, j) => [x, j === 1]) })));
    const paragrafi = riviste.get(id);
    return { paragrafi, incerti: conta(paragrafi) };
  };
  let silenzio = null;  // un minuto muto, per provare il lettore senza audio vero
  const muto = () => {
    if (silenzio) return silenzio;
    const n = 8000 * 60, b = new Uint8Array(44 + n), d = new DataView(b.buffer);
    [..."RIFF"].forEach((c, i) => (b[i] = c.charCodeAt(0))); d.setUint32(4, 36 + n, true);
    [..."WAVEfmt "].forEach((c, i) => (b[8 + i] = c.charCodeAt(0)));
    d.setUint32(16, 16, true); d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, 8000, true); d.setUint32(28, 8000, true);
    d.setUint16(32, 1, true); d.setUint16(34, 8, true); [..."data"].forEach((c, i) => (b[36 + i] = c.charCodeAt(0))); d.setUint32(40, n, true);
    b.fill(128, 44);
    let x = ""; for (let i = 0; i < b.length; i += 8192) x += String.fromCharCode(...b.subarray(i, i + 8192));
    return (silenzio = btoa(x));
  };
  const cambiaFinto = (inizio, persona) => { const par = persone.paragrafi.find((x) => x.inizio === inizio); if (par) { storiaCambi.push([par, par.persona]); par.persona = persona; } persone.cambi = storiaCambi.length; return fai({ ok: true, riscritti: 1, mancano: 0, persone }); };
  const testoPersone = "Persona 1: Allora, partiamo dai tempi di consegna: la proposta è chiudere entro fine gennaio con una prima versione da far provare a tre persone.\n\nPersona 2: Poi la parte sui costi, che rivediamo la settimana prossima con i numeri veri.\n\nPersona 3: Scusate, mi sentite adesso? Avevo le cuffie che non andavano.\n\nPersona 1: Sì, adesso ti sentiamo bene.\n";
  if (info.lavora) setTimeout(() => {
    calam.evento({ tipo: "testo", id: "v2", da: 0, blocchi: frasi });
    calam.evento({ tipo: "onda", id: "v2", onda: ondaDi("vera", BARRE).map((h, k) => Math.max(8, Math.round(h * (0.55 + 0.45 * Math.sin(k / 7) ** 2)))) });
  }, 30);
  return {
    stato_iniziale: () => fai(info), imposta: (chiave, valore) => { if (chiave === "lingue") modelli.servono = servono(); return fai(true); },
    scegli_file: () => fai([]), aggiungi: () => fai([]),
    togli: () => fai(true), modelli: () => fai(modelli), testo: () => fai(prova === "persone" ? testoPersone : testo),
    revisione: (id) => fai(rivista(id)),
    ...registrazioniFinte(),
    correggi: (id, modifiche) => {
      const par = rivista(id).paragrafi;
      primaDi.set(id, JSON.parse(JSON.stringify(par)));
      for (const [inizio, , testo] of modifiche) { const x = par.find((y) => y.inizio === inizio); if (x) x.pezzi = [[testo, false]]; }
      return fai({ ok: true, riscritti: 3, mancano: 0, revisione: rivista(id) });
    },
    annulla_correzione: (id) => { if (primaDi.has(id)) riviste.set(id, primaDi.get(id)); primaDi.delete(id); return fai({ ok: true, riscritti: 3, mancano: 0, revisione: rivista(id) }); },
    ascolta: (id, da) => new Promise((ok) => setTimeout(() => ok({ ok: true, da, pezzo: 60, durata: voci.find((v) => v.id === id)?.durata || 600, audio: muto(), tipo: "audio/wav" }), 250)),
    persone: () => fai(persone), imposta_persone: (id, nomi, uniti) => { Object.assign(persone, { nomi, uniti }); return fai({ ok: true, riscritti: 1, mancano: 0 }); },
    cambia_persona: (id, inizio, fine, persona) => cambiaFinto(inizio, persona),
    annulla_cambio: () => { const x = storiaCambi.pop(); if (x) x[0].persona = x[1]; persone.cambi = storiaCambi.length; return fai({ ok: true, riscritti: 1, mancano: 0, persone }); }, apri: () => fai(true), mostra_nella_cartella: () => fai(true),
    trascrivi: () => fai(false), ferma: () => fai(true), ferma_subito: () => fai(true), pausa: () => fai(true), riprendi: () => fai(true),
    annulla: () => fai(true), sposta: () => fai(true), svuota_fatti: () => fai(0), riprova: () => fai(null), fuoco: () => fai(null),
    imposta_modello: (id, nome) => fai({ ...voci.find((v) => v.id === id), modello_scelto: nome }),
    imposta_lingua: (id, codice) => fai({ ...voci.find((v) => v.id === id), lingua: codice, lingua_scelta: !!codice, stato: "attesa", codice: null }),
    scegli_cartella: () => fai({ ok: true, cartella: "D:\\Trascrizioni" }), salva_rapporto: () => fai({ ok: true, nome: "Calam 0.2.0 - rapporto di prova 2026-12-14 1030.txt" }), anteprima_telemetria: () => fai(JSON.stringify({ installazione: "…", versione: info.versione, pc: { windows: "Windows 11 (build 26100)", processore: "Intel Core i7-13700H", processori: 20, memoria_gb: info.ram_gb, schede: info.scheda ? [{ nome: `NVIDIA GeForce ${info.scheda}`, memoria_mb: 8188, driver: "591.44" }] : [] },
      eventi: [{ quando: "2026-12-18T10:02:11", tipo: "avvio" }, { quando: "2026-12-18T10:04:37", tipo: "file", stato: "fatto", modello: "cohere", dispositivo: info.dispositivo, lingua: null, durata: 2712, secondi: 41.3, incerte: 0.006, avviso: null, tipo_errore: null }] }, null, 1)), controlla_aggiornamenti: () => fai(p.get("versione") ? { versione: p.get("versione"), url: "" } : p.has("senzarete") ? { errore: true } : null),
    aggiorna_ora: () => { let f = 0; const passo = () => { f += 9e6; window.calam.evento(f < 54e6 ? { tipo: "aggiorno", fatti: f, totale: 54e6 } : { tipo: "aggiorno", installo: true }); if (f < 54e6) setTimeout(passo, 400); }; setTimeout(passo, 300); return fai({ ok: true, codice: "scarico" }); },
    prova_pc: () => {
      let q = 0;
      const passo = () => {
        q += 0.08;
        if (q < 1) { calam.evento({ tipo: "prova_pc", avanzamento: q }); setTimeout(passo, 300); return; }
        Object.assign(modelli, { prova: { fattore: 1.12, in_corso: false }, verificato: true, corretti: true, consigliata: consigliataDopo() });
        calam.evento({ tipo: "prova_pc", esito: { ok: true, fattore: 1.12 } });
      };
      setTimeout(passo, 300);
      return fai({ ok: true, codice: "partita" });
    },
    apri_pagina_rilasci: () => fai(true), scarica_modello: () => fai(true), importa_modello: () => fai(true), verifica_modello: () => fai(true),
    riscarica_modello: () => fai(true), annulla_lavoro: () => fai(true), cancella_modello: () => fai({ ok: true, byte: 0 }),
    controlla_modello: (testo) => fai(/whisper/i.test(testo) ? { ok: true, repo: testo.replace(/^.*\.co\//, ""), mega: 3090, licenza: "apache-2.0" }
      : { ok: false, codice: testo.includes("/") ? "tipo" : "forma" }),
    aggiungi_modello: (repo, mega) => { righe.push(m(`hf:${repo.toLowerCase()}`, repo.split("/").pop(), "circa 100 lingue", "da misurare", "apache-2.0", mega, null, null, "manca", { aggiunto: true, repo, codici: null })); return fai({ ok: true }); },
    togli_modello: (nome) => { righe.splice(righe.findIndex((x) => x.nome === nome), 1); return fai({ ok: true }); },
  };
}
