/* Calam · la pagina della finestra.
   Parla con Python attraverso window.pywebview.api (vedi ponte.py); Python risponde con calam.evento({...}).
   Aperta da file (o con ?prova nell'indirizzo) usa dati di prova, per vederla in un browser qualsiasi.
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
  const u = document.createElementNS(SVG, "use");
  u.setAttribute("href", `#i-${nome}`);
  s.append(u);
  return s;
};

/* --- parole e numeri ---------------------------------------------------------------------------------------------- */
const LINGUE = { it: "italiano", en: "inglese", fr: "francese", de: "tedesco", es: "spagnolo", pt: "portoghese",
  nl: "olandese", pl: "polacco", el: "greco", ar: "arabo", ja: "giapponese", zh: "cinese", ko: "coreano",
  vi: "vietnamita", ru: "russo", uk: "ucraino", ro: "rumeno", sv: "svedese", da: "danese", fi: "finlandese",
  cs: "ceco", hu: "ungherese", tr: "turco", ca: "catalano", hr: "croato", sk: "slovacco", sl: "sloveno" };
const lingua = (c) => (c ? LINGUE[c] || c : null);
const PROFILI = { veloce: "Veloce", equilibrato: "Equilibrato", preciso: "Preciso" };

function durata(s) {
  s = Math.round(s || 0);
  if (s >= 3600) return `${Math.floor(s / 3600)}h${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}`;
  if (s >= 60) return `${Math.round(s / 60)} min`;
  return `${s} s`;
}
function circa(s) {
  if (s == null) return "tempo da misurare";
  if (s < 60) return `circa ${Math.max(5, Math.round(s / 5) * 5)} s`;
  return `circa ${durata(s)}`;
}
function oreMinuti(s) {
  const m = Math.round(s / 60), h = Math.floor(m / 60), r = m % 60;
  const parti = [];
  if (h) parti.push(h === 1 ? "1 ora" : `${h} ore`);
  if (r || !h) parti.push(r === 1 ? "1 minuto" : `${r} minuti`);
  return parti.join(" e ");
}
const ora = (d) => d.toLocaleTimeString("it-IT", { hour: "2-digit", minute: "2-digit" });
const senzaEstensione = (n) => n.replace(/\.[^.]+$/, "");
const esperto = () => stato.info.modalita === "esperto";

/* --- stato ----------------------------------------------------------------------------------------------------------- */
const stato = { voci: [], info: {}, scelta: null, lavora: false, fermando: false, allargato: false, schermo: "coda", modelli: null };
let api = null;

function frazione(v) {
  if (v.stato === "fatto") return 1;
  if (v.stato === "corso" && v.pezzi) return Math.min(1, v.fatti / v.pezzi);
  return 0;
}
function restante(v) {
  if (v.stato === "attesa" || v.stato === "lingua") return v.stima || 0;
  if (v.stato === "corso") {
    if (!v.stima) return 0;
    const f = frazione(v);
    if (f > 0.03 && v.partito) {  // misura vera: quanto ci sta mettendo questo file
      const trascorsi = Date.now() / 1000 - v.partito;
      return Math.max(0, trascorsi / f - trascorsi);
    }
    return v.stima * (1 - f);
  }
  return 0;
}
const corrente = () => stato.voci.find((v) => v.stato === "corso") || stato.voci.find((v) => v.stato === "lingua");

/* --- tema, modalità e schermate -------------------------------------------------------------------------------------- */
const scuroDiWindows = matchMedia("(prefers-color-scheme: dark)");
function applicaTema() {
  const t = stato.info.tema === "sistema" ? (scuroDiWindows.matches ? "scuro" : "chiaro") : stato.info.tema || "chiaro";
  document.documentElement.dataset.tema = t;
  $("#cambia-tema use").setAttribute("href", t === "scuro" ? "#i-sole" : "#i-luna");
}
scuroDiWindows.addEventListener("change", applicaTema);

function applicaModalita() {
  document.documentElement.dataset.modalita = stato.info.modalita || "facile";
  $$(".interruttore button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.modalita === stato.info.modalita)));
}

function imposta(chiave, valore) {
  stato.info[chiave] = valore;
  api.imposta(chiave, valore).then(() => {
    if (chiave === "profilo") api.stato_iniziale().then((i) => { stato.voci = i.voci; disegnaCoda(); });
  });
  disegna();
}

function vai(schermo) {
  stato.schermo = schermo;
  $$(".schede button").forEach((b) => {
    if (b.dataset.vai === schermo) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  for (const s of ["coda", "modelli", "impostazioni"]) $(`#schermo-${s}`).hidden = s !== schermo;
  if (schermo === "modelli" && !stato.modelli) api.modelli().then((m) => { stato.modelli = m; disegnaModelli(); });
  disegna();
}

/* --- disegno -------------------------------------------------------------------------------------------------------- */
function disegna() {
  applicaTema();
  applicaModalita();
  const i = stato.info;
  $("#pc").replaceChildren(i.scheda ? el("b", {}, i.scheda) : "Processore", " · profilo ", el("b", {}, PROFILI[i.profilo] || ""));
  $$(".scelta").forEach((g) => $$("button", g).forEach((b) =>
    b.setAttribute("aria-pressed", String(i[g.dataset.imposta] === b.dataset.valore))));
  disegnaCoda();
}

function disegnaCoda() {
  const voci = stato.voci;
  const vuota = voci.length === 0;
  $("#coda-vuota").hidden = !vuota;
  $("#coda-cima").hidden = vuota;
  $("#coda-corpo").hidden = vuota;
  if (vuota) return;

  const totale = voci.reduce((a, v) => a + (v.durata || 0), 0);
  const attesa = voci.some((v) => v.stato === "attesa");
  const resto = voci.reduce((a, v) => a + restante(v), 0);
  const fine = el("em", {}, ora(new Date(Date.now() + resto * 1000)));
  const riepilogo = `${voci.length} file · ${oreMinuti(totale)} di audio`;
  const titolo = $("#titolo-coda"), sotto = $("#riassunto");
  const mostrata = voceDelTesto();
  if (stato.allargato && mostrata) {
    titolo.textContent = senzaEstensione(mostrata.nome);
    sotto.replaceChildren(stato.lavora && resto > 0 ? `Finisce verso le ${fine.textContent} · ${voci.length} file` : riepilogo);
  } else {
    if (stato.lavora && resto > 0) titolo.replaceChildren("Finisce verso le ", fine);
    else if (stato.lavora) titolo.textContent = "Quasi finito";
    else if (attesa) titolo.textContent = resto ? `Pronta: ${circa(resto)} di lavoro` : "Pronta a trascrivere";
    else titolo.textContent = "Tutto trascritto";
    sotto.textContent = riepilogo;
  }

  // pulsanti: mai un principale spento
  const avvia = $("#avvia"), aggiungi = $("#aggiungi"), ferma = $("#ferma");
  avvia.hidden = stato.lavora || !attesa;
  ferma.hidden = !stato.lavora;
  ferma.disabled = stato.fermando;
  ferma.lastChild.textContent = stato.fermando ? "Mi fermo dopo questo file" : "Ferma dopo questo file";
  aggiungi.classList.toggle("primario", !avvia.hidden ? false : true);
  $("#torna").hidden = !stato.allargato;

  disegnaTempo(totale);
  disegnaRighe();
  disegnaTesto();
}

/* Mette nel contenitore un elemento per ogni voce, creandolo solo la prima volta. */
function allinea(contenitore, mappa, crea, aggiorna) {
  const vivi = new Set();
  const ordine = stato.voci.map((v) => {
    vivi.add(v.id);
    let x = mappa.get(v.id);
    if (!x) { x = crea(v); mappa.set(v.id, x); }
    aggiorna(v, x);
    return x.el;
  });
  for (const id of [...mappa.keys()]) if (!vivi.has(id)) mappa.delete(id);
  const figli = [...contenitore.children];
  if (figli.length !== ordine.length || figli.some((f, k) => f !== ordine[k])) contenitore.replaceChildren(...ordine);
}

const tratti = new Map();
function disegnaTempo(totale) {
  allinea($("#tratti"), tratti, (v) => {
    const riempito = el("i", { class: "riempito" });
    const nome = senzaEstensione(v.nome);
    const sotto = el("span", { class: "etichetta" }, nome), sopra = el("span", { class: "etichetta su", "aria-hidden": "true" }, nome);
    const b = el("button", { class: "tratto", onclick: () => { stato.scelta = v.id; disegnaCoda(); } }, riempito, sotto, sopra);
    return { el: b, riempito, sopra };
  }, (v, x) => {
    const f = (frazione(v) * 100).toFixed(1);
    x.el.style.flex = `${Math.max(v.durata || 1, totale / 60)} 1 0`;
    x.el.title = `${v.nome} · ${v.durata ? durata(v.durata) : "durata sconosciuta"}`;
    x.el.classList.toggle("errore", v.stato === "errore");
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

const BARRE = 110;
let ondaDi_ = null;  // id del file di cui è disegnata l'onda
function disegnaOnda() {
  const v = corrente() || stato.voci.find((x) => x.id === stato.scelta) || stato.voci[0];
  const onda = $("#onda");
  if (ondaDi_ !== v.id) {
    ondaDi_ = v.id;
    onda.replaceChildren(...ondaDi(v.nome, BARRE).map((h) => el("i", { style: `height:${h}%` })));
    const p = document.createElementNS(SVG, "svg");
    p.setAttribute("class", "pennino"); p.setAttribute("viewBox", "0 0 44 150"); p.setAttribute("aria-hidden", "true");
    const u = document.createElementNS(SVG, "use"); u.setAttribute("href", "#i-pennino");
    p.append(u); onda.append(p);
  }
  const f = frazione(v), pieni = Math.round(f * BARRE);
  $$("i", onda).forEach((b, k) => b.classList.toggle("inchiostro", k < pieni));
  const pennino = $(".pennino", onda);
  pennino.style.left = `${(f * 100).toFixed(2)}%`;
  pennino.style.visibility = v.stato === "corso" ? "visible" : "hidden";

  const parti = [];
  if (v.lingua) parti.push(lingua(v.lingua) + (v.sicurezza && esperto() ? ` ${Math.round(v.sicurezza * 100)}%` : ""));
  if (v.titolo_motore && esperto()) parti.push(v.titolo_motore);
  if (v.stato === "corso") parti.push(`${durata(f * v.durata)} di ${durata(v.durata)}`, circa(restante(v)));
  else if (v.stato === "lingua") parti.push("riconosco la lingua");
  else if (v.stato === "fatto") parti.push(`fatto in ${durata(v.secondi)}`);
  else if (v.stato === "attesa") parti.push(`in attesa · ${circa(v.stima)}`);
  else if (v.messaggio) parti.push(v.messaggio);
  $("#dida").replaceChildren(el("b", {}, senzaEstensione(v.nome)), el("span", { class: "tenue" }, parti.join(" · ")));
}
function ondaDi(nome, n) {  // una forma d'onda fissa per ogni file, ricavata dal nome
  let h = 2166136261;
  for (const c of nome) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  const r = () => ((h = Math.imul(h ^ (h >>> 15), 2246822507) ^ Math.imul(h ^ (h >>> 13), 3266489909)) >>> 0) / 4294967296;
  let livello = 0.5;
  return Array.from({ length: n }, () => {
    livello = Math.min(0.95, Math.max(0.2, livello + (r() - 0.5) * 0.35));
    return Math.round((0.25 + 0.75 * livello * (0.55 + 0.45 * r())) * 100);
  });
}

function cellaStato(v) {
  switch (v.stato) {
    case "attesa": return [el("span", { class: "tenue" }, v.lingua ? `in attesa · ${circa(v.stima)}` : "in attesa")];
    case "lingua": return [el("span", { class: "tenue" }, "riconosco la lingua")];
    case "corso": return [el("b", {}, `${Math.round(frazione(v) * 100)}%`), el("span", { class: "tenue" }, ` · ${circa(restante(v))}`)];
    case "fatto": return [el("span", { class: "pastiglia ok" }, `Fatto in ${durata(v.secondi)}`)];
    case "errore": return [el("span", { class: "pastiglia errore" }, "Non letto")];
    case "saltato": return [el("span", { class: "pastiglia avviso" }, "Saltato")];
  }
  return [];
}

const righe = new Map();
function disegnaRighe() {
  allinea($("#righe"), righe, (v) => {
    const c = { file: el("td"), lingua: el("td"), durata: el("td"), stato: el("td"), azioni: el("td", { class: "azioni-riga" }) };
    const tr = el("tr", { onclick: () => { stato.scelta = v.id; disegnaCoda(); } }, c.file, c.lingua, c.durata, c.stato, c.azioni);
    return { el: tr, c, statoAzioni: null };
  }, (v, x) => {
    const { c } = x;
    x.el.className = [v.stato === "corso" && "attiva", v.id === stato.scelta && v.stato !== "corso" && "scelta"].filter(Boolean).join(" ");
    c.file.textContent = v.nome; c.file.title = v.nome;
    c.lingua.replaceChildren(...[v.lingua ? lingua(v.lingua) : el("span", { class: "tenue" }, v.stato === "attesa" ? "da riconoscere" : "—"),
      v.sicurezza && el("span", { class: "tenue solo-esperto" }, ` ${Math.round(v.sicurezza * 100)}%`),
      v.titolo_motore && el("span", { class: "modello-riga solo-esperto" }, v.titolo_motore)].filter(Boolean));
    c.durata.replaceChildren(v.durata ? durata(v.durata) : el("span", { class: "tenue" }, "—"));
    c.stato.replaceChildren(...cellaStato(v));
    if (v.stato === "errore" || v.stato === "saltato") c.stato.append(el("span", { class: "motivo" }, v.messaggio));
    c.stato.title = v.messaggio || "";
    if (x.statoAzioni !== v.stato) {  // le azioni si rifanno solo quando cambia lo stato: il fuoco resta
      x.statoAzioni = v.stato;
      const testo = v.uscite && v.uscite.find((u) => u.endsWith(".txt"));
      c.azioni.replaceChildren(...(v.stato === "fatto" && testo
        ? [el("button", { class: "collegamento", onclick: (e) => { e.stopPropagation(); api.apri(testo); } }, "Apri"),
           el("button", { class: "collegamento", onclick: (e) => { e.stopPropagation(); copia(v.id, e.currentTarget); } }, "Copia")]
        : v.stato === "corso" || v.stato === "lingua" ? []
        : [el("button", { class: "togli", title: "Togli dalla coda", "aria-label": `Togli ${v.nome} dalla coda`,
            onclick: (e) => { e.stopPropagation(); togli(v.id); } }, icona("x"))]));
    }
  });
}

const testi = new Map();  // id → testo già letto
let testoDi = null;  // "id:stato" del testo mostrato
function voceDelTesto() {
  return stato.voci.find((x) => x.id === stato.scelta && x.stato === "fatto") || corrente()
    || stato.voci.find((x) => x.id === stato.scelta) || [...stato.voci].reverse().find((x) => x.stato === "fatto");
}
function disegnaTesto() {
  const v = voceDelTesto();
  const scritto = $("#scritto");
  const chiave = v ? `${v.id}:${v.stato}:${testi.has(v.id)}` : "";
  $("#testo-di").textContent = v ? `${senzaEstensione(v.nome)}${v.lingua ? " · " + lingua(v.lingua) : ""}` : "";
  $("#copia-testo").disabled = !(v && v.stato === "fatto");
  scritto.classList.toggle("in-corso", !!v && v.stato === "corso" && !!v.testo_parziale);

  if (v && v.stato === "corso" && v.testo_parziale) {  // aggiunge solo i paragrafi nuovi
    if (testoDi !== chiave) { scritto.replaceChildren(); testoDi = chiave; }
    const vicino = scritto.scrollHeight - scritto.scrollTop - scritto.clientHeight < 40;
    for (const [t, x] of v.testo_parziale.slice(scritto.children.length)) scritto.append(el("p", {}, el("span", { class: "orario" }, t), x));
    if (vicino) scritto.scrollTop = scritto.scrollHeight;
    return;
  }
  if (testoDi === chiave) return;
  testoDi = chiave;
  if (!v) return scritto.replaceChildren(el("div", { class: "vuoto" }, "Il testo compare qui."));
  if (v.stato !== "fatto") {
    const msg = v.stato === "errore" ? `Non sono riuscito a leggere questo file: ${v.messaggio}`
      : v.stato === "saltato" ? v.messaggio
      : v.stato === "corso" ? "Calam sta scrivendo questo file: il testo compare qui appena è pronto."
      : "Il testo compare qui quando il file è trascritto.";
    return scritto.replaceChildren(el("div", { class: "vuoto" }, msg));
  }
  if (!testi.has(v.id)) {
    scritto.replaceChildren(el("div", { class: "vuoto" }, "Apro il testo…"));
    api.testo(v.id).then((t) => { testi.set(v.id, t); testoDi = null; disegnaTesto(); });
    return;
  }
  scritto.replaceChildren(...testi.get(v.id).split(/\n+/).filter((r) => r.trim()).map((r) => {
    const m = r.match(/^\[?(\d{1,2}:\d{2}(?::\d{2})?)\]?\s+(.*)$/);
    return m ? el("p", {}, el("span", { class: "orario" }, m[1]), m[2]) : el("p", {}, r);
  }));
  scritto.scrollTop = 0;
}

function disegnaModelli() {
  const m = stato.modelli || [];
  const inCalam = m.filter((x) => x.dove === "calam").length;
  $("#modelli-sotto").textContent = `${inCalam} di ${m.length} pronti sul PC`;
  $("#elenco-modelli").replaceChildren(...m.map((x) => {
    const dove = x.dove === "calam" ? el("span", { class: "pastiglia ok" }, "Pronto")
      : x.dove === "altrove" ? el("span", { class: "pastiglia avviso" }, `Sul PC (${x.fonte}), da importare`)
      : el("span", { class: "pastiglia" }, "Da scaricare");
    const tempi = [x.ora_gpu && `scheda video ${circa(x.ora_gpu)}`, x.ora_cpu && `processore ${circa(x.ora_cpu)}`].filter(Boolean);
    return el("article", { class: "foglio modello" },
      el("h2", {}, x.titolo),
      el("div", { class: "lato" }, dove, el("span", { class: "tenue" }, `${(x.mega / 1000).toFixed(1).replace(".", ",")} GB`)),
      el("p", { class: "uso" }, x.uso.charAt(0).toUpperCase() + x.uso.slice(1) + "."),
      el("div", { class: "fatti" },
        el("span", {}, "Lingue ", el("b", {}, x.lingue)),
        el("span", {}, "Qualità ", el("b", {}, x.qualita)),
        el("span", {}, "1 ora di audio ", el("b", {}, tempi.join(" · ") || "da misurare")),
        el("span", { class: "solo-esperto" }, "Licenza ", el("b", {}, x.licenza)),
        el("span", { class: "solo-esperto" }, "Nome ", el("b", {}, x.nome))));
  }));
}

/* --- azioni --------------------------------------------------------------------------------------------------------- */
function annuncia(testo) { $("#annuncio").textContent = testo; }
function aggiunte(nuove) {
  for (const v of nuove) if (!stato.voci.some((x) => x.id === v.id)) stato.voci.push(v);
  if (nuove.length) annuncia(nuove.length === 1 ? `Aggiunto ${nuove[0].nome}` : `Aggiunti ${nuove.length} file`);
  disegna();
}
function togli(id) {
  api.togli(id).then((ok) => { if (ok) { stato.voci = stato.voci.filter((v) => v.id !== id); disegna(); } });
}
async function copia(id, bottone) {
  const t = testi.get(id) ?? await api.testo(id);
  testi.set(id, t);
  try { await navigator.clipboard.writeText(t); } catch { return; }
  annuncia("Testo copiato");
  if (bottone && bottone.textContent) {
    const prima = bottone.textContent;
    bottone.textContent = "Copiato";
    setTimeout(() => (bottone.textContent = prima), 1400);
  }
}
function allarga(si) {
  stato.allargato = si;
  $("#coda-corpo").classList.toggle("allargato", si);
  $("#allarga use").setAttribute("href", si ? "#i-riduci" : "#i-allarga");
  $("#allarga").setAttribute("aria-label", si ? "Torna alla coda" : "Allarga il testo");
  $("#allarga").title = si ? "Torna alla coda" : "Allarga";
  disegnaCoda();
}

window.calam = {
  evento(e) {
    if (e.tipo === "voce") {
      const i = stato.voci.findIndex((v) => v.id === e.voce.id);
      if (i >= 0) {
        const prima = stato.voci[i].stato;
        stato.voci[i] = { ...stato.voci[i], ...e.voce };
        if (e.voce.stato === "fatto" && prima !== "fatto") { testi.delete(e.voce.id); annuncia(`${e.voce.nome} trascritto`); }
        if (e.voce.stato === "errore" && prima !== "errore") annuncia(`${e.voce.nome}: ${e.voce.messaggio}`);
      }
    } else if (e.tipo === "avanzamento") {
      const v = stato.voci.find((x) => x.id === e.id);
      if (v) Object.assign(v, { fatti: e.fatti, pezzi: e.pezzi });
    } else if (e.tipo === "aggiunte") return aggiunte(e.voci);
    else if (e.tipo === "via") {
      stato.lavora = true;
      for (const v of stato.voci) if (e.ids.includes(v.id)) v.stato = "lingua";
    } else if (e.tipo === "finito") { stato.lavora = false; stato.fermando = false; }
    disegnaCoda();
  },
};

function collega() {
  $$("[data-vai]").forEach((b) => b.addEventListener("click", () => vai(b.dataset.vai)));
  $$(".interruttore button").forEach((b) => b.addEventListener("click", () => imposta("modalita", b.dataset.modalita)));
  $$(".scelta").forEach((g) => $$("button", g).forEach((b) => b.addEventListener("click", () => imposta(g.dataset.imposta, b.dataset.valore))));
  $("#cambia-tema").addEventListener("click", () => imposta("tema", document.documentElement.dataset.tema === "scuro" ? "chiaro" : "scuro"));
  document.addEventListener("click", (e) => { if (e.target.closest("[data-azione=scegli]")) api.scegli_file().then(aggiunte); });
  $("#avvia").addEventListener("click", () => api.trascrivi().then((ok) => { if (ok) { stato.lavora = true; disegnaCoda(); } }));
  $("#ferma").addEventListener("click", () => api.ferma().then((ok) => { if (ok) { stato.fermando = true; disegnaCoda(); } }));
  $("#allarga").addEventListener("click", () => allarga(!stato.allargato));
  $("#torna").addEventListener("click", () => allarga(false));
  $("#copia-testo").addEventListener("click", (e) => { const v = voceDelTesto(); if (v && v.stato === "fatto") copia(v.id, null); });
  // trascinare: Python legge i percorsi veri (vedi __init__.py); qui solo l'evidenza e niente apertura del file
  let dentro = 0;
  document.addEventListener("dragenter", (e) => { e.preventDefault(); dentro++; document.body.classList.add("trascinando"); });
  document.addEventListener("dragleave", () => { if (--dentro <= 0) { dentro = 0; document.body.classList.remove("trascinando"); } });
  document.addEventListener("dragover", (e) => e.preventDefault());
  document.addEventListener("drop", (e) => { e.preventDefault(); dentro = 0; document.body.classList.remove("trascinando"); });
  addEventListener("resize", () => { for (const x of tratti.values()) x.el.classList.toggle("stretto", x.el.offsetWidth < 72); });
  setInterval(() => { if (stato.lavora && stato.schermo === "coda") disegnaCoda(); }, 1000);
}

async function avvia(ponte) {
  api = ponte;
  stato.info = await api.stato_iniziale();
  stato.voci = stato.info.voci || [];
  stato.lavora = stato.voci.some((v) => v.stato === "corso" || v.stato === "lingua");
  collega();
  disegna();
}

const parametri = new URLSearchParams(location.search);
if (location.protocol === "file:" || parametri.has("prova")) {
  avvia(provaApi(parametri)).then(() => {
    if (parametri.get("schermo")) vai(parametri.get("schermo"));
    if (parametri.get("allargato")) allarga(true);
  });
} else {
  window.addEventListener("pywebviewready", () => avvia(window.pywebview.api));
}

/* --- dati di prova (solo nel browser) --------------------------------------------------------------------------------- */
function provaApi(p) {
  const adesso = Date.now() / 1000;
  const voci = p.get("prova") === "vuota" ? [] : [
    { id: "v1", nome: "Nota vocale 9 dicembre.m4a", durata: 480, stato: "fatto", lingua: "it", sicurezza: 0.99, secondi: 9,
      titolo_motore: "Cohere Transcribe 2.0", uscite: ["Nota vocale 9 dicembre.txt"] },
    { id: "v2", nome: "Seminario sulla sostenibilità 26 novembre.mp4", durata: 4500, stato: "corso", lingua: "en", sicurezza: 0.97,
      stima: 60, fatti: 62, pezzi: 100, partito: adesso - 37, titolo_motore: "Cohere Transcribe 2.0",
      testo_parziale: [
        ["41:05", "Before the break someone asked whether the cheaper supplier is also the cleaner one, and the honest answer is that it depends on what you measure."],
        ["41:58", "If you only count the kilograms of waste per kilogram of product, supplier B wins easily, almost by a factor of two."],
        ["42:40", "But supplier B ships from much further away and uses a solvent that has to be recovered with a lot of heat."],
        ["44:12", "So the point about life cycle assessment is that you cannot look at the solvent alone, you have to look at where it ends up after the reaction."],
        ["44:41", "If we take last week's example, the ethyl acetate route looked greener on paper, but once you count the energy for the distillation the picture changes completely."],
        ["45:18", "That is why the metrics we use in this course always come in pairs: one for the mass, one for the energy."],
        ["45:52", "Let me show you the table for the three routes, and then we will discuss which one you would choose"]] },
    { id: "v3", nome: "Riunione di progetto 4 dicembre.mp4", durata: 9180, stato: "attesa", stima: 122 },
    { id: "v4", nome: "Lezione di storia 3 dicembre.mp4", durata: 5280, stato: "attesa", stima: 70 },
    { id: "v5", nome: "Intervista registrata male.wav", durata: 0, stato: "errore", messaggio: "il file è vuoto o rovinato" },
  ];
  const info = { versione: "prova", scheda: "RTX 4060 Laptop GPU", memoria_scheda_gb: 8, dispositivo: "cuda", profilo: "preciso",
    tema: p.get("tema") || "chiaro", modalita: p.get("modalita") || "facile", voci };
  const modelli = [
    { nome: "cohere", titolo: "Cohere Transcribe 2.0", uso: "il più preciso; per le sue lingue con la scheda video", lingue: "14 lingue", qualita: "ottima", licenza: "Apache-2.0", mega: 4300, ora_gpu: 48, ora_cpu: null, dove: "calam" },
    { nome: "whisper-turbo", titolo: "Whisper Large V3 Turbo", uso: "riconosce la lingua di ogni file; trascrive le altre lingue", lingue: "circa 100 lingue", qualita: "molto buona", licenza: "MIT", mega: 1620, ora_gpu: 120, ora_cpu: 1200, dove: "calam" },
    { nome: "cohere-nano", titolo: "Cohere Transcribe 2.0 nano", uso: "versione piccola di Cohere, candidata per i PC senza scheda video; non ancora provata", lingue: "14 lingue", qualita: "da misurare", licenza: "Apache-2.0", mega: 920, ora_gpu: null, ora_cpu: null, dove: "manca" },
  ];
  const testo = "[00:00] Allora, partiamo dai tempi di consegna: la proposta è chiudere entro fine gennaio con una prima versione da far provare a tre persone.\n[00:42] Poi la parte sui costi, che rivediamo la settimana prossima con i numeri veri.";
  const fai = (x) => Promise.resolve(x);
  return {
    stato_iniziale: () => fai(info), imposta: () => fai(true), scegli_file: () => fai([]), aggiungi: () => fai([]),
    togli: () => fai(true), modelli: () => fai(modelli), testo: () => fai(testo), apri: () => fai(true),
    trascrivi: () => fai(false), ferma: () => fai(true),
  };
}
