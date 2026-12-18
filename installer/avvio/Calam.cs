// Calam.exe: il programma di avvio che l'installer mette nel menu Start.
//
// Al primo avvio prepara l'ambiente di Calam: riconosce la scheda video NVIDIA, dice cosa scaricherà e quanto pesa,
// chiede conferma e poi, con uv, scarica Python e i componenti giusti (PyTorch per la scheda video o solo per il
// processore). Se la preparazione si interrompe, al prossimo avvio riparte da dove era arrivata: uv tiene nella
// cartella "scaricati" quello che ha già scaricato.
// Agli avvii successivi apre subito la finestra di Calam (Scripts\calam-finestra.exe dell'ambiente), con la cartella
// di ffmpeg nel PATH.
//
// È scritto in C# 5 per il compilatore che Windows ha già (.NET Framework 4.8): costruisci.ps1 lo compila con csc.exe.
// Niente console: è un programma a finestre (/target:winexe).

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Calam")]
[assembly: AssemblyProduct("Calam")]
[assembly: AssemblyDescription("Calam: trascrizione locale di audio e video")]
[assembly: AssemblyCopyright("GPL-3.0")]

namespace Calam
{
    // Le scelte possibili per PyTorch: il nome è quello di "uv pip install --torch-backend".
    static class Scelte
    {
        public const string Scheda = "cu128";
        public const string Processore = "cpu";
    }

    // Quanto si scarica e quanto spazio serve. Sono stime: vanno ricontrollate con un'installazione vera
    // (vedi installer/LEGGIMI.md). Python 3.13 e i pacchetti comuni sono compresi.
    // Il pacchetto di Calam si riconosce dal nome e dall'impronta: anche con lo stesso numero di versione, un
    // pacchetto cambiato (una prova, una correzione) va reinstallato.
    static class Pacchetto
    {
        public static string Firma(string wheel)
        {
            using (var sha = System.Security.Cryptography.SHA256.Create())
            using (var f = File.OpenRead(wheel))
                return Path.GetFileName(wheel) + " " + BitConverter.ToString(sha.ComputeHash(f)).Replace("-", "").Substring(0, 16).ToLowerInvariant();
        }
    }

    static class Pesi
    {
        public const double ScaricaSchedaGB = 2.8;
        public const double DiscoSchedaGB = 5.0;    // misurato il 12/12/2026: 4,8 GB (ambiente e Python)
        public const double ScaricaProcessoreMB = 400;
        public const double DiscoProcessoreGB = 1.5;
        // Spazio in più durante l'installazione: i file scaricati restano nella cartella "scaricati" finché non è finita.
        public const double MargineSchedaGB = 3.0;
        public const double MargineProcessoreGB = 0.6;
    }

    static class Testi
    {
        static readonly bool Italiano = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "it";

        public static string T(string italiano, string inglese)
        {
            return Italiano ? italiano : inglese;
        }

        public static string Numero(double n)
        {
            return n.ToString("0.#", Italiano ? new CultureInfo("it-IT") : CultureInfo.InvariantCulture);
        }
    }

    // Le cartelle dentro la cartella del programma ({localappdata}\Programs\Calam). La disinstallazione le toglie tutte.
    sealed class Cartelle
    {
        public readonly string Programma;
        public readonly string Ambiente;       // l'ambiente Python di Calam (uv venv)
        public readonly string Python;         // Python scaricato da uv
        public readonly string Scaricati;      // la cache di uv: permette di riprendere se ci si interrompe
        public readonly string Pacchetti;      // il wheel di Calam
        public readonly string Ffmpeg;
        public readonly string Uv;
        public readonly string Registro;       // il registro della preparazione, utile se qualcosa va storto
        public readonly string FilePronto;     // c'è solo quando l'ambiente è completo
        public readonly string FileScelta;     // la scelta fatta (cu128 o cpu), scritta prima di cominciare

        public Cartelle()
        {
            Programma = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
            Ambiente = Path.Combine(Programma, "ambiente");
            Python = Path.Combine(Programma, "python");
            Scaricati = Path.Combine(Programma, "scaricati");
            Pacchetti = Path.Combine(Programma, "pacchetti");
            Ffmpeg = Path.Combine(Programma, "ffmpeg");
            Uv = Path.Combine(Programma, "uv", "uv.exe");
            Registro = Path.Combine(Programma, "preparazione.log");
            FilePronto = Path.Combine(Ambiente, "calam-pronto.txt");
            FileScelta = Path.Combine(Programma, "scelta.txt");
        }

        public string FinestraCalam { get { return Path.Combine(Ambiente, "Scripts", "calam-finestra.exe"); } }
        public string PythonAmbiente { get { return Path.Combine(Ambiente, "Scripts", "python.exe"); } }

        // Il wheel di Calam che l'installer ha messo in "pacchetti" (uno solo: l'installer toglie i vecchi).
        public string Wheel()
        {
            if (!Directory.Exists(Pacchetti)) return null;
            return Directory.GetFiles(Pacchetti, "calam-*.whl").OrderBy(f => f).LastOrDefault();
        }

        public string Escludi(string scelta)
        {
            return Path.Combine(Programma, scelta == Scelte.Scheda ? "escludi-scheda.txt" : "escludi-processore.txt");
        }

        public static string Leggi(string file)
        {
            try { return File.Exists(file) ? File.ReadAllText(file).Trim() : null; }
            catch (IOException) { return null; }
        }
    }

    // La scheda video NVIDIA letta con nvidia-smi, come fa src/calam/pc.py.
    sealed class SchedaVideo
    {
        public string Nome;
        public int MemoriaMB;
        public string Driver;

        // Sotto i 6 GB Cohere non ci sta: come MEMORIA_PER_COHERE_MB in pc.py.
        public const int MemoriaMinimaMB = 6 * 1024;
        // Il driver più vecchio con cui funzionano i programmi per CUDA 12 (compatibilità tra versioni minori).
        public const int DriverMinimo = 528;

        public bool BastaMemoria { get { return MemoriaMB >= MemoriaMinimaMB; } }

        public bool DriverRecente
        {
            get
            {
                int principale;
                string prima = (Driver ?? "").Split('.')[0];
                return int.TryParse(prima, out principale) && principale >= DriverMinimo;
            }
        }

        // Capacità di calcolo (7.5 = Turing, RTX 20). 0 se nvidia-smi è troppo vecchio per dirla.
        public double Capacita;
        // PyTorch per CUDA 12.8 non comprende più le schede più vecchie di Turing (GTX 10, Titan V).
        public const double CapacitaMinima = 7.5;

        public bool ArchitetturaRecente { get { return Capacita == 0 || Capacita >= CapacitaMinima; } }

        public bool Adatta { get { return BastaMemoria && DriverRecente && ArchitetturaRecente; } }

        // Righe come "NVIDIA GeForce RTX 4060, 8188, 581.57, 8.9": nome, memoria in MB, versione del driver
        // e, se nvidia-smi la sa dire, capacità di calcolo.
        public static List<SchedaVideo> LeggiNvidiaSmi(string testo)
        {
            var schede = new List<SchedaVideo>();
            foreach (string riga in (testo ?? "").Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries))
            {
                string[] parti = riga.Split(',').Select(p => p.Trim()).ToArray();
                int memoria;
                if (parti.Length >= 3 && int.TryParse(parti[1], NumberStyles.None, CultureInfo.InvariantCulture, out memoria))
                {
                    double capacita;
                    if (parti.Length < 4 || !double.TryParse(parti[3], NumberStyles.Float, CultureInfo.InvariantCulture, out capacita))
                        capacita = 0;
                    schede.Add(new SchedaVideo { Nome = parti[0], MemoriaMB = memoria, Driver = parti[2], Capacita = capacita });
                }
            }
            return schede;
        }

        // La scheda NVIDIA con più memoria, o null se non ce n'è (o se nvidia-smi non c'è).
        // I driver vecchi non conoscono compute_cap: allora si chiede senza.
        public static SchedaVideo Riconosci()
        {
            return Chiedi("name,memory.total,driver_version,compute_cap") ?? Chiedi("name,memory.total,driver_version");
        }

        static SchedaVideo Chiedi(string campi)
        {
            try
            {
                var info = new ProcessStartInfo("nvidia-smi", "--query-gpu=" + campi + " --format=csv,noheader,nounits")
                {
                    UseShellExecute = false, CreateNoWindow = true,
                    RedirectStandardOutput = true, RedirectStandardError = true,
                };
                using (var p = Process.Start(info))
                {
                    string uscita = p.StandardOutput.ReadToEnd();
                    if (!p.WaitForExit(15000) || p.ExitCode != 0) return null;
                    return LeggiNvidiaSmi(uscita).OrderByDescending(s => s.MemoriaMB).FirstOrDefault();
                }
            }
            catch (Exception) { return null; }   // niente driver NVIDIA
        }
    }

    static class Programma
    {
        [DllImport("user32.dll")]
        static extern bool SetProcessDPIAware();

        [STAThread]
        static int Main(string[] argomenti)
        {
            var c = new Cartelle();
            bool daCapo = argomenti.Any(a => a == "--prepara-di-nuovo");
            // i file e le cartelle da mettere in coda («Trascrivi con Calam» dal tasto destro di Esplora file)
            string file = string.Join(" ", argomenti.Where(a => a != "--prepara-di-nuovo").Select(Virgolette).ToArray());

            string wheel = c.Wheel();
            string pronto = Cartelle.Leggi(c.FilePronto);
            bool aggiornato = wheel != null && pronto != null && pronto.Contains("pacchetto=" + Pacchetto.Firma(wheel));
            if (!daCapo && aggiornato && File.Exists(c.FinestraCalam))
                return ApriCalam(c, file) ? 0 : 1;

            try { SetProcessDPIAware(); } catch (Exception) { }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool primo;
            using (var unico = new Mutex(true, "Local\\CalamPreparazione", out primo))
            {
                if (!primo)
                {
                    MessageBox.Show(Testi.T("Calam si sta già preparando in un'altra finestra.",
                                            "Calam is already getting ready in another window."), "Calam");
                    return 0;
                }
                if (wheel == null)
                {
                    MessageBox.Show(Testi.T("Manca il pacchetto di Calam nella cartella del programma. Reinstalla Calam.",
                                            "The Calam package is missing from the program folder. Please reinstall Calam."),
                                    "Calam", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    return 1;
                }
                if (daCapo)
                {
                    TryDelete(c.FilePronto);
                    TryDelete(c.FileScelta);
                }
                // Un aggiornamento di Calam (ambiente già pronto, wheel nuovo): niente domande, si installa e basta.
                string sceltaFatta = Cartelle.Leggi(c.FileScelta);
                bool soloAggiornamento = pronto != null && (sceltaFatta == Scelte.Scheda || sceltaFatta == Scelte.Processore);
                var finestra = new FinestraPreparazione(c, wheel, soloAggiornamento ? sceltaFatta : null);
                Application.Run(finestra);
                if (!finestra.Riuscita) return 1;
            }
            return ApriCalam(c, file) ? 0 : 1;
        }

        // Un argomento per la riga di comando di Windows, con le virgolette quando servono.
        static string Virgolette(string s)
        {
            if (s.Length > 0 && s.IndexOfAny(new[] { ' ', '\t', '"' }) < 0) return s;
            var b = new StringBuilder("\"");
            int barre = 0;
            foreach (char ch in s)
            {
                if (ch == '\\') { barre++; continue; }
                if (ch == '"') { b.Append('\\', barre * 2 + 1); b.Append('"'); }
                else { b.Append('\\', barre); b.Append(ch); }
                barre = 0;
            }
            b.Append('\\', barre * 2);
            b.Append('"');
            return b.ToString();
        }

        static void TryDelete(string file)
        {
            try { if (File.Exists(file)) File.Delete(file); } catch (Exception) { }
        }

        // Apre la finestra di Calam (lo script calam-finestra dell'ambiente, senza console) con ffmpeg nel PATH.
        // Se è già aperta, calam-finestra le passa i file e si chiude subito (vedi interfaccia/unica.py).
        // Non "pythonw -m calam": sotto pythonw sys.stdout è None e cli.main lo riconfigura.
        public static bool ApriCalam(Cartelle c, string file = "")
        {
            try
            {
                var info = new ProcessStartInfo(c.FinestraCalam, file ?? "")
                {
                    UseShellExecute = false,
                    WorkingDirectory = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                };
                info.EnvironmentVariables["PATH"] = c.Ffmpeg + ";" + (Environment.GetEnvironmentVariable("PATH") ?? "");
                Process.Start(info);
                return true;
            }
            catch (Exception e)
            {
                MessageBox.Show(Testi.T("Non riesco ad aprire Calam: ", "Cannot open Calam: ") + e.Message + "\n\n" +
                                Testi.T("Prova a prepararlo di nuovo: Calam.exe --prepara-di-nuovo",
                                        "Try preparing it again: Calam.exe --prepara-di-nuovo"),
                                "Calam", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return false;
            }
        }
    }

    // L'aspetto di Calam anche qui: carta, legno e inchiostro, con i caratteri dell'app. I file .ttf sono dentro
    // Calam.exe come risorse (costruisci.ps1 li aggiunge): si caricano in memoria sia per GDI+ sia per GDI, che è
    // quello con cui disegnano le etichette di Windows Forms. Se mancano si usano Georgia e Segoe UI.
    static class Stile
    {
        public static readonly Color Fondo = ColorTranslator.FromHtml("#f5efe4");
        public static readonly Color Foglio = ColorTranslator.FromHtml("#fbf8f1");
        public static readonly Color Filo = ColorTranslator.FromHtml("#e6dccb");
        public static readonly Color FiloForte = ColorTranslator.FromHtml("#cdb995");
        public static readonly Color Inchiostro = ColorTranslator.FromHtml("#1b1714");
        public static readonly Color SulInchiostro = ColorTranslator.FromHtml("#f6efe2");
        public static readonly Color Testo2 = ColorTranslator.FromHtml("#4a3f34");
        public static readonly Color Tenue = ColorTranslator.FromHtml("#6f6254");
        public static readonly Color Legno = ColorTranslator.FromHtml("#3b2619");
        public static readonly Color LegnoTesto = ColorTranslator.FromHtml("#eadcc3");
        public static readonly Color Segno = ColorTranslator.FromHtml("#f3ead8");
        public static readonly Color Quercia = ColorTranslator.FromHtml("#b5824d");
        public static readonly Color Ok = ColorTranslator.FromHtml("#3d5a2f");
        public static readonly Color OkFondo = ColorTranslator.FromHtml("#e3e9d7");
        public static readonly Color Errore = ColorTranslator.FromHtml("#9a3324");
        public static readonly Color ErroreFondo = ColorTranslator.FromHtml("#f4e0d9");

        [DllImport("gdi32.dll")]
        static extern IntPtr AddFontMemResourceEx(IntPtr dati, uint lunghezza, IntPtr riservato, ref uint quanti);

        static readonly System.Drawing.Text.PrivateFontCollection caratteri = new System.Drawing.Text.PrivateFontCollection();
        static bool caricati;

        static void Carica()
        {
            if (caricati) return;
            caricati = true;
            var programma = Assembly.GetExecutingAssembly();
            foreach (string nome in new[] { "IMFellEnglish-Regular.ttf", "AtkinsonHyperlegibleNext.ttf" })
            {
                try
                {
                    using (var flusso = programma.GetManifestResourceStream(nome))
                    {
                        if (flusso == null) continue;
                        var dati = new MemoryStream();
                        flusso.CopyTo(dati);
                        byte[] byte_ = dati.ToArray();
                        // la memoria resta allocata finché Calam.exe è aperto: GDI e GDI+ la leggono quando disegnano
                        IntPtr p = Marshal.AllocCoTaskMem(byte_.Length);
                        Marshal.Copy(byte_, 0, p, byte_.Length);
                        caratteri.AddMemoryFont(p, byte_.Length);
                        uint quanti = 0;
                        AddFontMemResourceEx(p, (uint)byte_.Length, IntPtr.Zero, ref quanti);
                    }
                }
                catch (Exception) { }
            }
        }

        static FontFamily Famiglia(string nome)
        {
            Carica();
            return caratteri.Families.FirstOrDefault(f => f.Name == nome);
        }

        public static Font Titoli(float punti)
        {
            var f = Famiglia("IM FELL English");
            return f != null ? new Font(f, punti) : new Font("Georgia", punti);
        }

        public static Font Testo(float punti, bool grassetto = false)
        {
            var f = Famiglia("Atkinson Hyperlegible Next");
            var stile = grassetto ? FontStyle.Bold : FontStyle.Regular;
            if (f != null && f.IsStyleAvailable(stile)) return new Font(f, punti, stile);
            return new Font("Segoe UI", punti, stile);
        }

        public static GraphicsPath Arrotondato(RectangleF r, float raggio)
        {
            float d = Math.Min(raggio * 2, Math.Min(r.Width, r.Height));
            var p = new GraphicsPath();
            if (d <= 0) { p.AddRectangle(r); return p; }
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        public static Color Mescola(Color a, Color b, float quanto)
        {
            return Color.FromArgb((int)(a.R + (b.R - a.R) * quanto), (int)(a.G + (b.G - a.G) * quanto), (int)(a.B + (b.B - a.B) * quanto));
        }
    }

    // Un controllo disegnato da Calam: niente sfarfallio, e le misure seguono la scala dello schermo.
    abstract class Disegnato : Control
    {
        protected Disegnato()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint |
                     ControlStyles.ResizeRedraw | ControlStyles.SupportsTransparentBackColor, true);
        }

        protected float S { get { return DeviceDpi / 96f; } }
    }

    // La striscia di legno in cima, come la barra della finestra di Calam: il segno (l'onda e il pennino) e il nome.
    sealed class Intestazione : Disegnato
    {
        public Intestazione()
        {
            Font = Stile.Titoli(18f);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            float s = S;
            g.Clear(Stile.Legno);
            // le venature del legno: sempre le stesse
            var caso = new Random(7);
            for (int i = 0; i < 46; i++)
            {
                float y = (float)(caso.NextDouble() * Height);
                using (var penna = new Pen(Color.FromArgb(caso.Next(14, 40), 12, 6, 2), (float)(0.6 + caso.NextDouble() * 2.4) * s))
                    g.DrawLine(penna, -10, y, Width + 10, y + (float)(caso.NextDouble() * 6 - 3) * s);
            }
            g.SmoothingMode = SmoothingMode.AntiAlias;
            // il segno di Calam, dalle coordinate del logo (200 x 200)
            float lato = 30 * s, x0 = 22 * s, y0 = (Height - lato) / 2f, k = lato / 200f;
            Func<float, float, PointF> P = (x, y) => new PointF(x0 + x * k, y0 + y * k);
            using (var pennello = new SolidBrush(Stile.Segno))
            {
                foreach (var r in new[] { new RectangleF(22, 80, 16, 40), new RectangleF(46, 58, 16, 84),
                                          new RectangleF(70, 72, 16, 56), new RectangleF(94, 46, 16, 108) })
                    using (var barra = Stile.Arrotondato(new RectangleF(x0 + r.X * k, y0 + r.Y * k, r.Width * k, r.Height * k), 8 * k))
                        g.FillPath(pennello, barra);
                using (var pennino = new GraphicsPath())
                {
                    pennino.AddBezier(P(142, 30), P(150, 30), P(155, 35), P(155, 43));
                    pennino.AddLine(P(155, 43), P(156, 84));
                    pennino.AddBezier(P(156, 84), P(159, 92), P(160, 98), P(159, 106));
                    pennino.AddBezier(P(159, 106), P(152, 124), P(146, 144), P(142, 168));
                    pennino.AddBezier(P(142, 168), P(138, 144), P(132, 124), P(125, 106));
                    pennino.AddBezier(P(125, 106), P(124, 98), P(125, 92), P(128, 84));
                    pennino.AddLine(P(128, 84), P(129, 43));
                    pennino.AddBezier(P(129, 43), P(129, 35), P(134, 30), P(142, 30));
                    pennino.CloseFigure();
                    g.FillPath(pennello, pennino);
                }
            }
            using (var taglio = new Pen(Stile.Legno, 5 * k))
                g.DrawLine(taglio, P(142, 110), P(142, 165));
            var spazio = new Rectangle((int)(x0 + lato + 10 * s), 0, Width, Height - (int)(2 * s));
            TextRenderer.DrawText(g, "Calam", Font, spazio, Stile.LegnoTesto,
                                  TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine | TextFormatFlags.NoPadding);
        }
    }

    // I pulsanti di Calam: pieno d'inchiostro quello principale, di carta con il filo l'altro.
    sealed class Pulsante : Button
    {
        public bool Primario;
        bool sopra;

        public Pulsante()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint, true);
            FlatStyle = FlatStyle.Flat;
            Cursor = Cursors.Hand;
            Font = Stile.Testo(10f, true);
        }

        protected override void OnMouseEnter(EventArgs e) { sopra = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { sopra = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnGotFocus(EventArgs e) { Invalidate(); base.OnGotFocus(e); }
        protected override void OnLostFocus(EventArgs e) { Invalidate(); base.OnLostFocus(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            float s = DeviceDpi / 96f;
            g.Clear(Parent != null ? Parent.BackColor : Stile.Fondo);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            var r = new RectangleF(0.5f, 0.5f, Width - 1.5f, Height - 1.5f);
            Color fondo = Primario ? (sopra ? Stile.Mescola(Stile.Inchiostro, Stile.Quercia, 0.14f) : Stile.Inchiostro) : Stile.Foglio;
            Color bordo = Primario ? fondo : (sopra ? Stile.FiloForte : Stile.Filo);
            Color scritta = Primario ? Stile.SulInchiostro : Stile.Inchiostro;
            if (!Enabled) { fondo = Stile.Mescola(fondo, Stile.Fondo, 0.5f); scritta = Stile.Mescola(scritta, fondo, 0.5f); }
            using (var forma = Stile.Arrotondato(r, 9 * s))
            using (var pennello = new SolidBrush(fondo))
            using (var penna = new Pen(bordo, 1f))
            {
                g.FillPath(pennello, forma);
                g.DrawPath(penna, forma);
            }
            if (Focused && ShowFocusCues)
                using (var anello = Stile.Arrotondato(new RectangleF(3 * s, 3 * s, Width - 1 - 6 * s, Height - 1 - 6 * s), 6 * s))
                using (var penna = new Pen(Primario ? Stile.Quercia : Stile.FiloForte, 1.5f * s) { DashStyle = DashStyle.Dot })
                    g.DrawPath(penna, anello);
            TextRenderer.DrawText(g, Text, Font, ClientRectangle, scritta,
                                  TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine);
        }
    }

    // La barra d'avanzamento: un tratto d'inchiostro che scorre sul filo finché il passo in corso lavora.
    sealed class Barra : Disegnato
    {
        readonly System.Windows.Forms.Timer battito = new System.Windows.Forms.Timer { Interval = 16 };
        readonly Stopwatch tempo = Stopwatch.StartNew();

        public Barra()
        {
            battito.Tick += delegate { Invalidate(); };
        }

        public bool Attiva
        {
            get { return battito.Enabled; }
            set { battito.Enabled = value; Invalidate(); }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.Clear(Parent != null ? Parent.BackColor : Stile.Fondo);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            var pista = new RectangleF(0, 0, Width, Height);
            using (var forma = Stile.Arrotondato(pista, Height / 2f))
            {
                using (var pennello = new SolidBrush(Stile.Filo)) g.FillPath(pennello, forma);
                if (!Attiva) return;
                double t = (tempo.Elapsed.TotalSeconds % 1.9) / 1.9;
                double morbido = t < 0.5 ? 2 * t * t : 1 - Math.Pow(-2 * t + 2, 2) / 2;
                float largo = Width * 0.3f;
                float x = (float)(-largo + (Width + largo) * morbido);
                g.SetClip(forma);
                using (var tratto = Stile.Arrotondato(new RectangleF(x, 0, largo, Height), Height / 2f))
                using (var pennello = new SolidBrush(Stile.Inchiostro))
                    g.FillPath(pennello, tratto);
                g.ResetClip();
            }
        }

        protected override void Dispose(bool tutto)
        {
            if (tutto) battito.Dispose();
            base.Dispose(tutto);
        }
    }

    // I passi della preparazione, uno per riga: fatti (spunta verde), in corso (cerchio d'inchiostro, con il tempo),
    // da fare (cerchio vuoto). Se la preparazione si ferma, il passo in corso diventa quello non riuscito.
    sealed class Passi : Disegnato
    {
        string[] nomi = new string[0];
        int corrente = -1;
        string tempo = "";
        bool fermo;
        readonly Font normale = Stile.Testo(10f);
        readonly Font forte = Stile.Testo(10f, true);

        public string[] Nomi { get { return nomi; } set { nomi = value; Invalidate(); } }
        public int Corrente { get { return corrente; } set { corrente = value; Invalidate(); } }
        public string Tempo { get { return tempo; } set { if (tempo != value) { tempo = value; Invalidate(); } } }
        public bool Fermo { get { return fermo; } set { fermo = value; Invalidate(); } }
        public int Riga { get { return (int)(30 * S); } }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            float s = S;
            g.Clear(Parent != null ? Parent.BackColor : Stile.Fondo);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            float d = 18 * s;
            for (int i = 0; i < nomi.Length; i++)
            {
                int y = i * Riga;
                var tondo = new RectangleF(1, y + (Riga - d) / 2f, d, d);
                bool fatto = i < corrente, ora = i == corrente, sbagliato = ora && fermo;
                if (fatto)
                {
                    using (var pennello = new SolidBrush(Stile.OkFondo)) g.FillEllipse(pennello, tondo);
                    using (var penna = new Pen(Stile.Ok, 1.8f * s) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                        g.DrawLines(penna, new[] { new PointF(tondo.X + d * 0.28f, tondo.Y + d * 0.52f),
                                                   new PointF(tondo.X + d * 0.44f, tondo.Y + d * 0.67f),
                                                   new PointF(tondo.X + d * 0.73f, tondo.Y + d * 0.35f) });
                }
                else if (sbagliato)
                {
                    using (var pennello = new SolidBrush(Stile.ErroreFondo)) g.FillEllipse(pennello, tondo);
                    using (var penna = new Pen(Stile.Errore, 1.8f * s) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                    {
                        float c = tondo.X + d / 2f;
                        g.DrawLine(penna, c, tondo.Y + d * 0.27f, c, tondo.Y + d * 0.56f);
                        g.DrawLine(penna, c, tondo.Y + d * 0.73f, c, tondo.Y + d * 0.74f);
                    }
                }
                else if (ora)
                {
                    using (var penna = new Pen(Stile.Inchiostro, 1.8f * s)) g.DrawEllipse(penna, Riduci(tondo, 0.9f * s));
                    using (var pennello = new SolidBrush(Stile.Inchiostro)) g.FillEllipse(pennello, Riduci(tondo, 5.5f * s));
                }
                else
                {
                    using (var penna = new Pen(Stile.FiloForte, 1.4f * s)) g.DrawEllipse(penna, Riduci(tondo, 0.7f * s));
                }
                var testo = new Rectangle((int)(d + 12 * s), y, Width - (int)(d + 12 * s), Riga);
                Color colore = ora ? (sbagliato ? Stile.Errore : Stile.Inchiostro) : (fatto ? Stile.Testo2 : Stile.Tenue);
                var modo = TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine | TextFormatFlags.EndEllipsis | TextFormatFlags.NoPadding;
                if (ora && !fermo && tempo.Length > 0)
                {
                    TextRenderer.DrawText(g, tempo, normale, testo, Stile.Tenue, modo | TextFormatFlags.Right);
                    testo.Width -= TextRenderer.MeasureText(tempo, normale).Width + (int)(12 * s);
                }
                TextRenderer.DrawText(g, nomi[i], ora ? forte : normale, testo, colore, modo);
            }
        }

        static RectangleF Riduci(RectangleF r, float di)
        {
            return new RectangleF(r.X + di, r.Y + di, r.Width - 2 * di, r.Height - 2 * di);
        }

        protected override void Dispose(bool tutto)
        {
            if (tutto) { normale.Dispose(); forte.Dispose(); }
            base.Dispose(tutto);
        }
    }

    // Un collegamento sottolineato, come «Rifai la prova» nella finestra di Calam.
    sealed class Collegamento : LinkLabel
    {
        public Collegamento()
        {
            AutoSize = true;
            Font = Stile.Testo(9.5f, true);
            LinkColor = VisitedLinkColor = Stile.Inchiostro;
            ActiveLinkColor = Stile.Quercia;
            LinkBehavior = LinkBehavior.AlwaysUnderline;
            UseMnemonic = false;
            Cursor = Cursors.Hand;
        }
    }

    // La finestra del primo avvio: prima la domanda (cosa scarica e quanto pesa), poi l'avanzamento passo per passo.
    sealed class FinestraPreparazione : Form
    {
        readonly Cartelle c;
        readonly string wheel;
        SchedaVideo scheda;
        string scelta;
        readonly bool soloAggiornamento;

        readonly Intestazione intestazione = new Intestazione();
        readonly Label titolo = new Label();
        readonly Label testo = new Label();
        readonly CheckBox soloProcessore = new CheckBox();
        readonly Label notaProcessore = new Label();
        readonly Passi passi = new Passi();
        readonly Barra barra = new Barra();
        readonly Label ultima = new Label();
        readonly Panel cornice = new Panel();
        readonly TextBox dettagli = new TextBox();
        readonly Pulsante principale = new Pulsante { Primario = true };
        readonly Pulsante secondario = new Pulsante();
        readonly Collegamento vediDettagli = new Collegamento();
        readonly Collegamento registro = new Collegamento();

        Thread lavoro;
        volatile Process inCorso;
        volatile bool interrotta;
        bool lavorando;
        DateTime inizio, inizioPasso;
        readonly System.Windows.Forms.Timer orologio = new System.Windows.Forms.Timer { Interval = 1000 };
        string ultimaRiga = "";

        public bool Riuscita { get; private set; }

        public FinestraPreparazione(Cartelle cartelle, string wheel, string sceltaFatta)
        {
            c = cartelle;
            this.wheel = wheel;
            soloAggiornamento = sceltaFatta != null;
            scelta = sceltaFatta;
            scheda = soloAggiornamento ? null : SchedaVideo.Riconosci();

            Text = "Calam";
            try { Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location); } catch (Exception) { }
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            // le misure le prende Impagina dalla scala dello schermo: niente scala automatica di Windows Forms
            AutoScaleMode = AutoScaleMode.None;
            BackColor = Stile.Fondo;
            ForeColor = Stile.Inchiostro;
            Font = Stile.Testo(10.5f);

            titolo.Font = Stile.Titoli(22f);
            testo.ForeColor = Stile.Testo2;
            foreach (var l in new[] { titolo, testo, notaProcessore, ultima }) l.UseMnemonic = false;
            soloProcessore.Text = Testi.T("Usa solo il processore", "Use the processor only");
            soloProcessore.AutoSize = true;
            soloProcessore.Font = Stile.Testo(10f, true);
            soloProcessore.Cursor = Cursors.Hand;
            notaProcessore.AutoSize = true;
            notaProcessore.ForeColor = Stile.Tenue;
            notaProcessore.Font = Stile.Testo(9.5f);
            notaProcessore.Text = Testi.T("Scaricamento più piccolo, trascrizioni più lente.",
                                          "Smaller download, slower transcriptions.");
            ultima.ForeColor = Stile.Tenue;
            ultima.Font = Stile.Testo(9f);
            ultima.AutoEllipsis = true;

            // il registro dei comandi, nascosto finché non si chiede: per chi vuole vedere cosa succede
            cornice.BackColor = Stile.Foglio;
            cornice.Paint += (o, e) =>
            {
                using (var penna = new Pen(Stile.Filo)) e.Graphics.DrawRectangle(penna, 0, 0, cornice.Width - 1, cornice.Height - 1);
            };
            dettagli.Multiline = true;
            dettagli.ReadOnly = true;
            dettagli.ScrollBars = ScrollBars.Vertical;
            dettagli.Font = new Font("Consolas", 8.5f);
            dettagli.BackColor = Stile.Foglio;
            dettagli.ForeColor = Stile.Testo2;
            dettagli.BorderStyle = BorderStyle.None;
            cornice.Controls.Add(dettagli);
            cornice.Visible = false;

            vediDettagli.Text = Testi.T("Mostra i dettagli", "Show details");
            registro.Text = Testi.T("Apri il registro", "Open the log");

            Controls.AddRange(new Control[] { intestazione, titolo, testo, soloProcessore, notaProcessore, passi, barra, ultima,
                                              cornice, principale, secondario, vediDettagli, registro });
            principale.Click += delegate { Principale(); };
            secondario.Click += delegate { Close(); };
            registro.LinkClicked += delegate { ApriRegistro(); };
            vediDettagli.LinkClicked += delegate { MostraDettagli(!cornice.Visible); };
            orologio.Tick += delegate { AggiornaStato(); };
            Load += delegate { Impagina(); };
            FormClosing += Chiusura;
            AcceptButton = principale;

            if (soloAggiornamento) Shown += delegate { Comincia(); };
            else MostraDomanda();
        }

        int U(float n)
        {
            return (int)Math.Round(n * DeviceDpi / 96f);
        }

        static int Alto(Label l, int largo)
        {
            return TextRenderer.MeasureText(l.Text.Length > 0 ? l.Text : "Ag", l.Font, new Size(largo, 0),
                                            TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl).Height;
        }

        // Mette in colonna quello che si vede e allunga la finestra quanto serve, con i pulsanti sempre in fondo.
        // Le misure si prendono dal carattere vero, dopo la scala dello schermo: a 125-150% nulla si taglia.
        void Impagina()
        {
            int margine = U(30), largo = U(580), dentro = largo - 2 * margine;
            SuspendLayout();
            intestazione.SetBounds(0, 0, largo, U(54));
            int y = intestazione.Bottom + U(24);
            // il carattere grande ha più margine a sinistra: si sposta perché il titolo stia in riga con il testo
            titolo.SetBounds(margine - U(4), y, dentro + U(4), Alto(titolo, dentro + U(4)));
            y = titolo.Bottom + U(6);
            testo.SetBounds(margine, y, dentro, Alto(testo, dentro));
            y = testo.Bottom;
            if (soloProcessore.Visible)
            {
                soloProcessore.Location = new Point(margine, y + U(16));
                notaProcessore.Location = new Point(margine + U(20), soloProcessore.Bottom + U(1));
                y = notaProcessore.Bottom;
            }
            if (passi.Visible)
            {
                passi.SetBounds(margine, y + U(18), dentro, passi.Nomi.Length * passi.Riga);
                y = passi.Bottom;
            }
            if (barra.Visible)
            {
                barra.SetBounds(margine, y + U(14), dentro, U(6));
                ultima.SetBounds(margine, barra.Bottom + U(8), dentro, Alto(ultima, int.MaxValue));
                y = ultima.Bottom;
            }
            if (cornice.Visible)
            {
                cornice.SetBounds(margine, y + U(12), dentro, U(150));
                dettagli.SetBounds(U(10), U(8), cornice.Width - U(14), cornice.Height - U(14));
                y = cornice.Bottom;
            }

            y += U(26);
            int alto = U(38);
            int x = largo - margine;
            foreach (var b in new[] { principale, secondario })
            {
                if (!b.Visible) continue;
                int w = Math.Max(U(112), TextRenderer.MeasureText(b.Text, b.Font).Width + U(40));
                x -= w;
                b.SetBounds(x, y, w, alto);
                x -= U(10);
            }
            int sinistra = margine;
            foreach (var l in new[] { vediDettagli, registro })
            {
                if (!l.Visible) continue;
                l.Location = new Point(sinistra, y + (alto - l.Height) / 2);
                sinistra = l.Right + U(18);
            }
            ClientSize = new Size(largo, y + alto + U(24));
            ResumeLayout();
        }

        void MostraDettagli(bool si)
        {
            cornice.Visible = si;
            vediDettagli.Text = si ? Testi.T("Nascondi i dettagli", "Hide details") : Testi.T("Mostra i dettagli", "Show details");
            Impagina();
            if (si) { dettagli.SelectionStart = dettagli.TextLength; dettagli.ScrollToCaret(); }
        }

        // --- 1. La domanda ---------------------------------------------------------------------------------------

        void MostraDomanda()
        {
            bool ripresa = Cartelle.Leggi(c.FileScelta) != null || Directory.Exists(c.Scaricati);
            titolo.Text = Testi.T("Prepariamo Calam", "Let's get Calam ready");
            var t = new StringBuilder();
            if (scheda != null && scheda.Adatta)
            {
                t.AppendFormat(Testi.T("Per trascrivere con la scheda video {0} Calam deve scaricare il suo motore di trascrizione: " +
                                       "circa {1} GB, una volta sola ({2} GB sul disco).",
                                       "To transcribe with the graphics card {0} Calam needs to download its transcription engine: " +
                                       "about {1} GB, only once ({2} GB on disk)."),
                               scheda.Nome, Testi.Numero(Pesi.ScaricaSchedaGB), Testi.Numero(Pesi.DiscoSchedaGB));
                soloProcessore.Visible = notaProcessore.Visible = true;
            }
            else
            {
                if (scheda == null)
                    t.Append(Testi.T("Non ho trovato una scheda video NVIDIA: Calam userà il processore. ",
                                     "No NVIDIA graphics card found: Calam will use the processor. "));
                else if (!scheda.BastaMemoria)
                    t.AppendFormat(Testi.T("La scheda video {0} ha {1} GB di memoria, ne servono almeno 6: Calam userà il processore. ",
                                           "The graphics card {0} has {1} GB of memory, at least 6 are needed: Calam will use the processor. "),
                                   scheda.Nome, Testi.Numero(scheda.MemoriaMB / 1024.0));
                else if (!scheda.ArchitetturaRecente)
                    t.AppendFormat(Testi.T("La scheda video {0} è troppo vecchia per il motore di trascrizione: Calam userà il processore. ",
                                           "The graphics card {0} is too old for the transcription engine: Calam will use the processor. "),
                                   scheda.Nome);
                else
                    t.AppendFormat(Testi.T("Il driver della scheda video {0} è troppo vecchio ({1}): Calam userà il processore. " +
                                           "Se aggiorni il driver NVIDIA, poi puoi rifare la preparazione con «Calam.exe --prepara-di-nuovo». ",
                                           "The driver of the graphics card {0} is too old ({1}): Calam will use the processor. " +
                                           "After updating the NVIDIA driver you can redo the setup with \"Calam.exe --prepara-di-nuovo\". "),
                                   scheda.Nome, scheda.Driver);
                t.AppendFormat(Testi.T("Per trascrivere deve scaricare il suo motore di trascrizione: circa {0} MB, una volta sola ({1} GB sul disco).",
                                       "To transcribe it needs to download its transcription engine: about {0} MB, only once ({1} GB on disk)."),
                               Testi.Numero(Pesi.ScaricaProcessoreMB), Testi.Numero(Pesi.DiscoProcessoreGB));
                soloProcessore.Visible = notaProcessore.Visible = false;
            }
            t.Append("\n\n");
            t.Append(Testi.T("Poi segni le lingue che trascrivi e Calam scarica il modello di trascrizione, con i tempi per " +
                             "questo PC. Dopo, internet non serve più.",
                             "Then you tick the languages you transcribe and Calam downloads the transcription model, with " +
                             "the times for this PC. After that no internet is needed."));
            if (ripresa)
                t.Append(Testi.T(" La preparazione si era interrotta: riparte da dove era arrivata.",
                                 " The setup was interrupted: it will resume where it stopped."));
            testo.Text = t.ToString();

            passi.Visible = barra.Visible = ultima.Visible = cornice.Visible = false;
            vediDettagli.Visible = registro.Visible = false;
            principale.Visible = true;
            principale.Text = Testi.T("Scarica", "Download");
            secondario.Text = Testi.T("Annulla", "Cancel");
            principale.Enabled = secondario.Enabled = true;
            if (IsHandleCreated) Impagina();
        }

        void Principale()
        {
            if (lavorando) return;
            if (scelta == null || !soloAggiornamento)
                scelta = (scheda != null && scheda.Adatta && !soloProcessore.Checked) ? Scelte.Scheda : Scelte.Processore;
            if (!SpazioBasta()) return;
            Comincia();
        }

        bool SpazioBasta()
        {
            double serveGB = scelta == Scelte.Scheda ? Pesi.DiscoSchedaGB + Pesi.MargineSchedaGB
                                                     : Pesi.DiscoProcessoreGB + Pesi.MargineProcessoreGB;
            try
            {
                var disco = new DriveInfo(Path.GetPathRoot(c.Programma));
                double liberoGB = disco.AvailableFreeSpace / Math.Pow(1024, 3);
                if (liberoGB >= serveGB) return true;
                MessageBox.Show(this, string.Format(
                    Testi.T("Sul disco {0} ci sono {1} GB liberi, ne servono circa {2}. Libera un po' di spazio e riprova.",
                            "Drive {0} has {1} GB free, about {2} GB are needed. Free up some space and try again."),
                    disco.Name, Testi.Numero(liberoGB), Testi.Numero(serveGB)),
                    "Calam", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return false;
            }
            catch (Exception) { return true; }   // se non si riesce a leggere lo spazio, si prova lo stesso
        }

        // --- 2. L'avanzamento ------------------------------------------------------------------------------------

        void Comincia()
        {
            MostraAvanzamento();
            orologio.Start();
            lavoro = new Thread(Prepara) { IsBackground = true };
            lavoro.Start();
        }

        // La finestra durante la preparazione: i quattro passi, la barra e l'ultima riga scritta da uv.
        void MostraAvanzamento()
        {
            lavorando = true;
            interrotta = false;
            inizio = DateTime.Now;
            titolo.Text = soloAggiornamento ? Testi.T("Aggiorno Calam", "Updating Calam")
                                            : Testi.T("Preparo Calam", "Getting Calam ready");
            testo.Text = Testi.T("Puoi continuare a usare il PC. Se chiudi questa finestra, alla prossima apertura di Calam " +
                                 "la preparazione riparte da dove è arrivata.",
                                 "You can keep using your PC. If you close this window, the setup resumes where it stopped " +
                                 "the next time you open Calam.");
            string motore = soloAggiornamento
                ? Testi.T("La nuova versione di Calam", "The new version of Calam")
                : scelta == Scelte.Scheda
                    ? string.Format(Testi.T("Calam e il motore, circa {0} GB", "Calam and the engine, about {0} GB"), Testi.Numero(Pesi.ScaricaSchedaGB))
                    : string.Format(Testi.T("Calam e il motore, circa {0} MB", "Calam and the engine, about {0} MB"), Testi.Numero(Pesi.ScaricaProcessoreMB));
            passi.Nomi = new[] { "Python 3.13", Testi.T("L'ambiente di Calam", "The Calam environment"), motore,
                                 Testi.T("Controllo finale", "Final check") };
            passi.Corrente = -1;
            passi.Fermo = false;
            passi.Tempo = "";
            ultimaRiga = "";
            ultima.Text = "";
            soloProcessore.Visible = notaProcessore.Visible = false;
            passi.Visible = barra.Visible = ultima.Visible = true;
            barra.Attiva = true;
            vediDettagli.Visible = true;
            registro.Visible = false;
            principale.Visible = false;
            secondario.Text = Testi.T("Interrompi", "Stop");
            secondario.Enabled = true;
            dettagli.Clear();
            if (IsHandleCreated) Impagina();
        }

        // Il passo successivo comincia (dal thread della finestra).
        void Avanza()
        {
            passi.Corrente++;
            inizioPasso = DateTime.Now;
            ultimaRiga = "";
            AggiornaStato();
        }

        void Prepara()
        {
            string errore = null;
            try
            {
                Directory.CreateDirectory(c.Programma);
                File.WriteAllText(c.FileScelta, scelta);
                Scrivi("== " + DateTime.Now.ToString("s") + "  " + Path.GetFileName(wheel) + "  " + scelta);
                if (scheda != null)
                    Scrivi("nvidia-smi: " + scheda.Nome + ", " + scheda.MemoriaMB + " MB, driver " + scheda.Driver +
                           ", capacità " + scheda.Capacita.ToString(CultureInfo.InvariantCulture));

                // Dopo lo scarico uv crea un collegamento (junction) «cpython-3.13-…» verso «cpython-3.13.N-…». Su alcuni
                // Windows non ci riesce: errore 448, «punto di montaggio non attendibile». Succede quando Calam parte da un
                // programma che attiva la protezione RedirectionGuard (per esempio l'installatore, che lancia Calam alla
                // fine) e la trasmette ai processi figli: con la protezione attiva quel collegamento non si può nemmeno
                // attraversare. Python però è già scaricato e completo. Allora il collegamento si toglie e Python si usa
                // per percorso: l'ambiente punta alla cartella vera e funziona comunque Calam venga avviato.
                int codicePython = Passo(Testi.T("Scarico Python 3.13", "Downloading Python 3.13"),
                                         "python install 3.13 --no-bin --no-registry",   // niente voci nel registro di Windows
                                         true);
                TogliCollegamentiPython();
                string pythonBase = PythonScaricato();
                if (codicePython != 0)
                {
                    if (pythonBase == null)
                        throw new InvalidOperationException(string.Format(Testi.T("«{0}» non è riuscito (codice {1}).",
                            "\"{0}\" failed (code {1})."), Testi.T("Scarico Python 3.13", "Downloading Python 3.13"), codicePython));
                    Scrivi(Testi.T("uv non ha creato il collegamento, ma Python è scaricato: uso ",
                                   "uv did not create the link, but Python is downloaded: using ") + pythonBase);
                }
                Passo(Testi.T("Creo l'ambiente di Calam", "Creating the Calam environment"),
                      "venv " + Q(c.Ambiente) + " --python " + (pythonBase != null ? Q(pythonBase) : "3.13") + " --allow-existing");
                string motore = scelta == Scelte.Scheda ? Testi.T("il motore per la scheda video", "the engine for the graphics card")
                                                        : Testi.T("il motore per il processore", "the engine for the processor");
                Passo(Testi.T("Scarico Calam e ", "Downloading Calam and ") + motore,
                      "pip install --python " + Q(c.PythonAmbiente) + " " + Q(wheel) +
                      " --torch-backend " + scelta + " --excludes " + Q(c.Escludi(scelta)) +
                      " --reinstall-package calam");
                Controlla();
                File.WriteAllText(c.FilePronto, "pacchetto=" + Pacchetto.Firma(wheel) + "\r\nscelta=" + scelta + "\r\n");
                // Finito: i file scaricati non servono più (2-3 GB con la scheda video)
                try { Esegui(c.Uv, "cache clean", true); } catch (Exception) { }
                Scrivi("== " + Testi.T("pronto", "ready") + " " + DateTime.Now.ToString("s"), false);   // per il rapporto di prova
                Scrivi("== " + Testi.T("pronto", "ready"));
            }
            catch (Exception e)
            {
                errore = e.Message;
                Scrivi("!! " + e.Message);
            }
            Ui(() => Finito(errore));
        }

        void Passo(string descrizione, string argomenti)
        {
            Passo(descrizione, argomenti, false);
        }

        // Con tollera = true un codice d'uscita diverso da zero non ferma la preparazione: lo restituisce.
        int Passo(string descrizione, string argomenti, bool tollera)
        {
            if (interrotta) throw new InvalidOperationException(Testi.T("Interrotta.", "Stopped."));
            Ui(Avanza);
            Scrivi("-- " + DateTime.Now.ToString("s"), false);   // quando parte ogni passo (rapporto di prova)
            Scrivi("> uv " + argomenti);
            int codice = Esegui(c.Uv, argomenti, false);
            if (interrotta) throw new InvalidOperationException(Testi.T("Interrotta.", "Stopped."));
            if (codice != 0 && !tollera)
                throw new InvalidOperationException(string.Format(Testi.T("«{0}» non è riuscito (codice {1}).",
                                                                          "\"{0}\" failed (code {1})."), descrizione, codice));
            return codice;
        }

        // Toglie i collegamenti (junction) che uv crea dentro la cartella di Python: toglie il collegamento, non
        // la cartella a cui punta.
        void TogliCollegamentiPython()
        {
            if (!Directory.Exists(c.Python)) return;
            foreach (string cartella in Directory.GetDirectories(c.Python, "cpython-*"))
            {
                try
                {
                    if ((File.GetAttributes(cartella) & FileAttributes.ReparsePoint) != 0)
                        Directory.Delete(cartella, false);
                }
                catch (Exception e) { Scrivi("(" + Path.GetFileName(cartella) + ": " + e.Message + ")", false); }
            }
        }

        // Il python.exe di Python 3.13 scaricato da uv, nella versione più recente; null se non c'è.
        // Salta i collegamenti (junction): potrebbero puntare a una cartella che non c'è più.
        string PythonScaricato()
        {
            if (!Directory.Exists(c.Python)) return null;
            string migliore = null;
            Version piuAlta = null;
            foreach (string cartella in Directory.GetDirectories(c.Python, "cpython-3.13.*-windows-*"))
            {
                try
                {
                    if ((File.GetAttributes(cartella) & FileAttributes.ReparsePoint) != 0) continue;
                    string exe = Path.Combine(cartella, "python.exe");
                    if (!File.Exists(exe)) continue;
                    string numero = Path.GetFileName(cartella).Split('-')[1];   // cpython-3.13.18-windows-… → 3.13.18
                    Version v;
                    if (!Version.TryParse(numero, out v)) continue;
                    if (piuAlta == null || v > piuAlta) { piuAlta = v; migliore = exe; }
                }
                catch (Exception) { }
            }
            return migliore;
        }

        // Prova che l'ambiente funzioni: Calam si importa e PyTorch vede (o no) la scheda video.
        void Controlla()
        {
            Ui(Avanza);
            int codice = Esegui(c.PythonAmbiente,
                "-c \"import calam, calam.interfaccia, torch, webview; print('torch', torch.__version__, 'cuda', torch.cuda.is_available())\"",
                false);
            if (codice != 0)
                throw new InvalidOperationException(Testi.T("L'ambiente è installato ma Calam non parte.",
                                                            "The environment is installed but Calam does not start."));
        }

        int Esegui(string programma, string argomenti, bool silenzioso)
        {
            var info = new ProcessStartInfo(programma, argomenti)
            {
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
                WorkingDirectory = c.Programma,
            };
            var amb = info.EnvironmentVariables;
            amb["UV_PYTHON_INSTALL_DIR"] = c.Python;        // Python dentro la cartella del programma: si disinstalla con lui
            amb["UV_CACHE_DIR"] = c.Scaricati;
            amb["UV_NO_CONFIG"] = "1";                      // niente uv.toml dell'utente
            amb["UV_PYTHON_PREFERENCE"] = "only-managed";
            amb["UV_HTTP_TIMEOUT"] = "300";                 // connessioni lente
            amb["UV_NO_PROGRESS"] = "1";
            amb["NO_COLOR"] = "1";
            amb["PYTHONUTF8"] = "1";
            amb.Remove("VIRTUAL_ENV");
            amb.Remove("UV_INDEX_URL");
            amb.Remove("UV_EXTRA_INDEX_URL");
            amb.Remove("PIP_INDEX_URL");

            using (var p = new Process { StartInfo = info })
            {
                DataReceivedEventHandler riga = (o, e) => { if (e.Data != null) Scrivi(e.Data, !silenzioso); };
                p.OutputDataReceived += riga;
                p.ErrorDataReceived += riga;
                try { p.Start(); }
                catch (System.ComponentModel.Win32Exception e)
                {
                    throw new InvalidOperationException(string.Format(Testi.T(
                        "Non riesco ad avviare {0} ({1}): prova a reinstallare Calam",
                        "Cannot start {0} ({1}): try reinstalling Calam"), Path.GetFileName(programma), e.Message));
                }
                inCorso = p;
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                p.WaitForExit();
                inCorso = null;
                return p.ExitCode;
            }
        }

        readonly object chiave = new object();

        void Scrivi(string riga, bool mostra = true)
        {
            lock (chiave)
            {
                try { File.AppendAllText(c.Registro, riga + "\r\n", Encoding.UTF8); } catch (Exception) { }
            }
            if (!mostra) return;
            Ui(() =>
            {
                if (!riga.StartsWith(">") && !riga.StartsWith("==")) ultimaRiga = riga.Trim();
                if (dettagli.TextLength > 20000) dettagli.Text = dettagli.Text.Substring(10000);
                dettagli.AppendText(riga + "\r\n");
                AggiornaStato();
            });
        }

        // Fa eseguire un pezzo di codice alla finestra, dal thread che lavora; se la finestra è già chiusa non fa niente.
        void Ui(Action azione)
        {
            try
            {
                if (IsHandleCreated && !IsDisposed) BeginInvoke(azione);
            }
            catch (InvalidOperationException) { }   // anche ObjectDisposedException
        }

        void AggiornaStato()
        {
            if (!lavorando) return;
            TimeSpan tempo = DateTime.Now - inizioPasso;
            passi.Tempo = tempo.TotalHours >= 1 ? tempo.ToString(@"h\:mm\:ss") : tempo.ToString(@"m\:ss");
            ultima.Text = ultimaRiga;
        }

        void Finito(string errore)
        {
            lavorando = false;
            orologio.Stop();
            barra.Attiva = false;
            if (errore == null)
            {
                Riuscita = true;
                Close();
                return;
            }
            if (interrotta)
            {
                Close();
                return;
            }
            // resta la lista dei passi, con quello che non è riuscito segnato
            titolo.Text = Testi.T("La preparazione non è finita", "The setup did not finish");
            testo.Text = errore.TrimEnd('.', ' ') + ". " + Testi.T(
                "Controlla la connessione a internet e lo spazio sul disco, poi premi Riprova: riparte da dove è arrivata.",
                "Check the internet connection and the free disk space, then press Retry: it resumes where it stopped.");
            if (passi.Corrente < 0) passi.Corrente = 0;
            passi.Fermo = true;
            barra.Visible = ultima.Visible = false;
            principale.Visible = true;
            principale.Text = Testi.T("Riprova", "Retry");
            secondario.Text = Testi.T("Chiudi", "Close");
            // il registro ha tutto quello che c'è nei dettagli, e si può allegare a una segnalazione
            vediDettagli.Visible = false;
            registro.Visible = true;
            Impagina();
        }

        void Chiusura(object o, FormClosingEventArgs e)
        {
            if (!lavorando) return;
            var risposta = MessageBox.Show(this,
                Testi.T("Interrompere la preparazione? Alla prossima apertura di Calam riparte da dove è arrivata.",
                        "Stop the setup? It will resume where it stopped the next time you open Calam."),
                "Calam", MessageBoxButtons.YesNo, MessageBoxIcon.Question);
            if (risposta != DialogResult.Yes)
            {
                e.Cancel = true;
                return;
            }
            interrotta = true;
            FermaTutto();
        }

        // Ferma uv e i suoi processi figli
        void FermaTutto()
        {
            var p = inCorso;
            if (p == null) return;
            try
            {
                var info = new ProcessStartInfo("taskkill", "/T /F /PID " + p.Id) { UseShellExecute = false, CreateNoWindow = true };
                using (var k = Process.Start(info)) k.WaitForExit(10000);
            }
            catch (Exception) { }
        }

        void ApriRegistro()
        {
            try { Process.Start("notepad.exe", Q(c.Registro)); } catch (Exception) { }
        }

        static string Q(string percorso)
        {
            return "\"" + percorso + "\"";
        }
    }
}
