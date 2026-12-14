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

            string wheel = c.Wheel();
            string pronto = Cartelle.Leggi(c.FilePronto);
            bool aggiornato = wheel != null && pronto != null && pronto.Contains("pacchetto=" + Pacchetto.Firma(wheel));
            if (!daCapo && aggiornato && File.Exists(c.FinestraCalam))
                return ApriCalam(c) ? 0 : 1;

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
            return ApriCalam(c) ? 0 : 1;
        }

        static void TryDelete(string file)
        {
            try { if (File.Exists(file)) File.Delete(file); } catch (Exception) { }
        }

        // Apre la finestra di Calam (lo script calam-finestra dell'ambiente, senza console) con ffmpeg nel PATH.
        // Non "pythonw -m calam": sotto pythonw sys.stdout è None e cli.main lo riconfigura.
        public static bool ApriCalam(Cartelle c)
        {
            try
            {
                var info = new ProcessStartInfo(c.FinestraCalam)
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

    // La finestra del primo avvio: prima la domanda (cosa scarica e quanto pesa), poi l'avanzamento.
    sealed class FinestraPreparazione : Form
    {
        static readonly Color Carta = ColorTranslator.FromHtml("#f5efe4");
        static readonly Color Inchiostro = ColorTranslator.FromHtml("#1d1612");
        static readonly Color Tenue = ColorTranslator.FromHtml("#6b5d50");

        readonly Cartelle c;
        readonly string wheel;
        readonly SchedaVideo scheda;
        string scelta;
        readonly bool soloAggiornamento;

        readonly Label titolo = new Label();
        readonly Label testo = new Label();
        readonly CheckBox soloProcessore = new CheckBox();
        readonly Label notaProcessore = new Label();
        readonly ProgressBar barra = new ProgressBar();
        readonly Label stato = new Label();
        readonly TextBox dettagli = new TextBox();
        readonly Button principale = new Button();
        readonly Button secondario = new Button();
        readonly Button registro = new Button();

        Thread lavoro;
        volatile Process inCorso;
        volatile bool interrotta;
        bool lavorando;
        readonly DateTime inizio0 = DateTime.Now;
        DateTime inizio;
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
            AutoScaleMode = AutoScaleMode.Dpi;
            AutoScaleDimensions = new SizeF(96f, 96f);
            BackColor = Carta;
            ForeColor = Inchiostro;
            Font = new Font("Segoe UI", 10f);
            ClientSize = new Size(560, 340);

            titolo.Font = new Font("Segoe UI Semibold", 15f);
            titolo.SetBounds(24, 20, 512, 34);
            testo.SetBounds(24, 62, 512, 150);
            // la casella non va a capo: la spiegazione sta in una riga sua, sotto
            soloProcessore.SetBounds(24, 214, 512, 26);
            soloProcessore.Text = Testi.T("Usa solo il processore", "Use the processor only");
            // misure prese dal carattere vero: a 125-150% le altezze fisse tagliano le lettere
            soloProcessore.AutoSize = true;
            notaProcessore.AutoSize = true;
            notaProcessore.Left = 44;
            Load += delegate { Impagina(); };
            notaProcessore.ForeColor = Tenue;
            notaProcessore.Text = Testi.T("Scaricamento più piccolo, trascrizioni più lente.",
                                          "Smaller download, slower transcriptions.");
            barra.SetBounds(24, 120, 512, 18);
            barra.Style = ProgressBarStyle.Marquee;
            barra.MarqueeAnimationSpeed = 30;
            stato.SetBounds(24, 146, 512, 24);
            stato.ForeColor = Tenue;
            stato.AutoSize = true;
            stato.MaximumSize = new Size(512, 0);
            dettagli.SetBounds(24, 176, 512, 96);
            dettagli.Multiline = true;
            dettagli.ReadOnly = true;
            dettagli.ScrollBars = ScrollBars.Vertical;
            dettagli.Font = new Font("Consolas", 8.5f);
            dettagli.BackColor = Carta;
            dettagli.BorderStyle = BorderStyle.FixedSingle;

            principale.SetBounds(416, 290, 120, 32);
            secondario.SetBounds(288, 290, 120, 32);
            registro.SetBounds(24, 290, 160, 32);
            registro.Text = Testi.T("Apri il registro", "Open the log");
            foreach (var b in new[] { principale, secondario, registro })
            {
                b.FlatStyle = FlatStyle.System;
                b.UseVisualStyleBackColor = true;
            }

            Controls.AddRange(new Control[] { titolo, testo, soloProcessore, notaProcessore, barra, stato, dettagli, principale, secondario, registro });
            principale.Click += delegate { Principale(); };
            secondario.Click += delegate { Close(); };
            registro.Click += delegate { ApriRegistro(); };
            orologio.Tick += delegate { AggiornaStato(); };
            FormClosing += Chiusura;
            AcceptButton = principale;

            if (soloAggiornamento) Shown += delegate { Comincia(); };
            else MostraDomanda();
        }

        // La domanda ha un testo di lunghezza variabile: le misure si prendono dal carattere vero (dopo la scala
        // dello schermo) e la finestra si allunga quanto serve, con i pulsanti sempre in fondo.
        void Impagina()
        {
            if (!testo.Visible || barra.Visible) return;
            var misura = TextRenderer.MeasureText(testo.Text, testo.Font, new Size(testo.Width, 0),
                                                  TextFormatFlags.WordBreak | TextFormatFlags.TextBoxControl);
            int spazio = soloProcessore.Height / 2;
            testo.Height = misura.Height + 4;
            int fondo = testo.Bottom;
            if (soloProcessore.Visible)
            {
                soloProcessore.Top = fondo + spazio;
                notaProcessore.Top = soloProcessore.Bottom;
                fondo = notaProcessore.Bottom;
            }
            int sotto = fondo + spazio * 2;
            principale.Top = secondario.Top = registro.Top = sotto;
            ClientSize = new Size(ClientSize.Width, sotto + principale.Height + spazio * 2);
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
            t.Append(Testi.T("Poi scegli Veloce, Equilibrato o Preciso, con i tempi per questo PC, e Calam scarica il modello " +
                             "di trascrizione. Dopo, internet non serve più.",
                             "Then you choose Fast, Balanced or Accurate, with the times for this PC, and Calam downloads the " +
                             "transcription model. After that no internet is needed."));
            if (ripresa)
                t.Append(Testi.T(" La preparazione si era interrotta: riparte da dove era arrivata.",
                                 " The setup was interrupted: it will resume where it stopped."));
            testo.Text = t.ToString();

            testo.Visible = true;
            barra.Visible = stato.Visible = dettagli.Visible = registro.Visible = false;
            principale.Text = Testi.T("Scarica", "Download");
            secondario.Text = Testi.T("Annulla", "Cancel");
            principale.Enabled = secondario.Enabled = true;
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
            lavorando = true;
            interrotta = false;
            inizio = DateTime.Now;
            titolo.Text = soloAggiornamento ? Testi.T("Aggiorno Calam", "Updating Calam")
                                            : Testi.T("Preparo Calam", "Getting Calam ready");
            testo.Text = Testi.T("Puoi continuare a usare il PC. Se chiudi questa finestra, alla prossima apertura di Calam " +
                                 "la preparazione riparte da dove è arrivata.",
                                 "You can keep using your PC. If you close this window, the setup resumes where it stopped " +
                                 "the next time you open Calam.");
            testo.Height = 50;
            soloProcessore.Visible = notaProcessore.Visible = false;
            barra.Visible = stato.Visible = dettagli.Visible = true;
            barra.Style = ProgressBarStyle.Marquee;
            registro.Visible = false;
            principale.Visible = false;
            secondario.Left = principale.Left;
            secondario.Text = Testi.T("Interrompi", "Stop");
            secondario.Enabled = true;
            dettagli.Clear();
            orologio.Start();
            lavoro = new Thread(Prepara) { IsBackground = true };
            lavoro.Start();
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
            Ui(() => { stato.Tag = descrizione; ultimaRiga = ""; AggiornaStato(); });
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
            Ui(() => { stato.Tag = Testi.T("Controllo l'installazione", "Checking the installation"); ultimaRiga = ""; AggiornaStato(); });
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
            TimeSpan t = DateTime.Now - inizio;
            string tempo = t.TotalHours >= 1 ? t.ToString(@"h\:mm\:ss") : t.ToString(@"m\:ss");
            stato.Text = (stato.Tag as string ?? "") + "…  " + tempo;
        }

        void Finito(string errore)
        {
            lavorando = false;
            orologio.Stop();
            if (errore == null)
            {
                Riuscita = true;
                Close();
                return;
            }
            barra.Style = ProgressBarStyle.Continuous;
            barra.Value = 0;
            if (interrotta)
            {
                Close();
                return;
            }
            titolo.Text = Testi.T("La preparazione non è finita", "The setup did not finish");
            barra.Visible = stato.Visible = false;
            testo.Height = 100;
            testo.Text = errore.TrimEnd('.', ' ') + ". " + Testi.T(
                "Controlla la connessione a internet e lo spazio sul disco, poi premi Riprova: riparte da dove è arrivata.",
                "Check the internet connection and the free disk space, then press Retry: it resumes where it stopped.");
            stato.Text = "";
            principale.Visible = true;
            secondario.Left = principale.Left - secondario.Width - 8;
            principale.Text = Testi.T("Riprova", "Retry");
            secondario.Text = Testi.T("Chiudi", "Close");
            registro.Visible = true;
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
