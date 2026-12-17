// Riceve la telemetria delle versioni 0.x di Calam e la scrive nel database D1. Vedi LEGGIMI.md.
// Tiene solo quello che Calam manda (mai audio, testi o nomi di file): niente indirizzo IP, niente cookie.

const MASSIMO_BYTE = 512 * 1024;
const MASSIMO_EVENTI = 200;
const MASSIMO_RIGA = 4000;
const INSTALLAZIONE = /^[0-9a-f]{32}$/;
const VERSIONE = /^0\.[0-9A-Za-z.+-]{1,30}$/;
const TIPO = /^[a-z_]{1,40}$/;

export default {
  async fetch(richiesta, env) {
    if (richiesta.method !== "POST") return new Response("Calam: telemetria delle versioni di prova.\n", { status: 405 });
    const lunghezza = Number(richiesta.headers.get("content-length") || 0);
    if (lunghezza > MASSIMO_BYTE) return new Response("troppo grande", { status: 413 });
    let pacco;
    try {
      const testo = await richiesta.text();
      if (testo.length > MASSIMO_BYTE) return new Response("troppo grande", { status: 413 });
      pacco = JSON.parse(testo);
    } catch {
      return new Response("non è JSON", { status: 400 });
    }
    const errore = controlla(pacco);
    if (errore) return new Response(errore, { status: 400 });

    const adesso = new Date().toISOString();
    const pc = JSON.stringify(pacco.pc ?? {}).slice(0, MASSIMO_RIGA);
    const scritture = [
      env.DB.prepare(
        "INSERT INTO pc (installazione, versione, dati, primo, ultimo) VALUES (?1, ?2, ?3, ?4, ?4) " +
        "ON CONFLICT (installazione) DO UPDATE SET versione = ?2, dati = ?3, ultimo = ?4",
      ).bind(pacco.installazione, pacco.versione, pc, adesso),
    ];
    const inserisci = env.DB.prepare(
      "INSERT INTO eventi (ricevuto, installazione, versione, tipo, quando, dati) VALUES (?, ?, ?, ?, ?, ?)");
    for (const e of pacco.eventi) {
      const { tipo, quando, ...resto } = e;
      scritture.push(inserisci.bind(adesso, pacco.installazione, pacco.versione, tipo,
        typeof quando === "string" ? quando.slice(0, 30) : null, JSON.stringify(resto).slice(0, MASSIMO_RIGA)));
    }
    await env.DB.batch(scritture);
    return new Response(null, { status: 204 });
  },
};

export function controlla(pacco) {
  if (!pacco || typeof pacco !== "object") return "manca il pacco";
  if (!INSTALLAZIONE.test(pacco.installazione ?? "")) return "installazione non valida";
  if (!VERSIONE.test(pacco.versione ?? "")) return "versione non valida";
  if (!Array.isArray(pacco.eventi) || pacco.eventi.length === 0 || pacco.eventi.length > MASSIMO_EVENTI) return "eventi non validi";
  for (const e of pacco.eventi) {
    if (!e || typeof e !== "object" || Array.isArray(e) || !TIPO.test(e.tipo ?? "")) return "evento non valido";
  }
  return null;
}
