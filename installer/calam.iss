; Installer di Calam per Inno Setup 6.
;
; Non si compila a mano: lo fa installer\costruisci.ps1, che prepara la cartella costruzione\app (Calam.exe, uv,
; ffmpeg, il wheel di Calam) e passa la versione. Per compilarlo da solo:
;   ISCC.exe /DVersione=0.1.0 installer\calam.iss
;
; L'installer è piccolo: Python, PyTorch e gli altri componenti li scarica Calam.exe al primo avvio (vedi LEGGIMI.md).
; Si installa per l'utente, senza diritti di amministratore, in %LOCALAPPDATA%\Programs\Calam.

#ifndef Versione
  #define Versione "0.1.0"
#endif
#ifndef VersioneNumeri
  #define VersioneNumeri "0.1.0.0"
#endif
#ifndef Staging
  #define Staging "costruzione\app"
#endif

[Setup]
; Non cambiare AppId: è quello che riconosce gli aggiornamenti e la voce nelle App di Windows
AppId={{B197525B-A717-49CA-8910-1A6A232031FD}
AppName=Calam
AppVersion={#Versione}
AppVerName=Calam {#Versione}
AppPublisher=Calam
AppCopyright=GPL-3.0
; nome e versione del prodotto nelle proprietà dell'installer, gli stessi di Calam.exe: la firma digitale li controlla
VersionInfoProductName=Calam
VersionInfoVersion={#VersioneNumeri}
VersionInfoProductVersion={#VersioneNumeri}
VersionInfoDescription=Calam: trascrizione locale di audio e video
VersionInfoProductTextVersion={#Versione}
DefaultDirName={localappdata}\Programs\Calam
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=uscita
OutputBaseFilename=Calam-{#Versione}-installa
SetupIconFile=calam.ico
UninstallDisplayIcon={app}\Calam.exe
UninstallDisplayName=Calam
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=no
LanguageDetectionMethod=uilanguage
CloseApplications=yes
RestartApplications=no
; il comando "calam" cambia il PATH dell'utente: i programmi aperti dopo lo vedono subito
ChangesEnvironment=yes
; «Trascrivi con Calam» nel tasto destro di Esplora file
ChangesAssociations=yes

[Languages]
; La prima è quella usata quando la lingua di Windows non è tra queste
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[CustomMessages]
it.CommentoCollegamento=Trascrizione locale di audio e video
en.CommentoCollegamento=Local transcription of audio and video
it.CalamAperto=Calam è aperto. Chiudilo e premi Riprova.
en.CalamAperto=Calam is open. Close it and press Retry.
it.CancellaDati=Vuoi cancellare anche i modelli scaricati e le impostazioni di Calam?%n%n%1%n%nSe li tieni, reinstallando Calam li ritrovi senza scaricare di nuovo i modelli.
it.ComandoTerminale=Il comando «calam» nel terminale, anche per Claude Code, Codex e simili
en.ComandoTerminale=The «calam» command in the terminal, also for Claude Code, Codex and similar tools
it.GruppoTerminale=Per chi usa il terminale:
en.GruppoTerminale=For terminal users:
it.MenuEsplora=«Trascrivi con Calam» nel tasto destro, per audio, video e cartelle
it.GruppoMenu=In Esplora file:
en.MenuEsplora="Transcribe with Calam" in the right-click menu, for audio, video and folders
en.GruppoMenu=In File Explorer:
it.TrascriviConCalam=Trascrivi con Calam
en.TrascriviConCalam=Transcribe with Calam
en.CancellaDati=Do you also want to delete the downloaded models and the Calam settings?%n%n%1%n%nIf you keep them, reinstalling Calam finds them without downloading the models again.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "menu"; Description: "{cm:MenuEsplora}"; GroupDescription: "{cm:GruppoMenu}"
Name: "comando"; Description: "{cm:ComandoTerminale}"; GroupDescription: "{cm:GruppoTerminale}"

[InstallDelete]
; Un aggiornamento porta un wheel nuovo: quello vecchio va tolto (Calam.exe ne vuole uno solo)
Type: files; Name: "{app}\pacchetti\calam-*.whl"

[Files]
Source: "{#Staging}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Calam"; Filename: "{app}\Calam.exe"; WorkingDir: "{app}"; Comment: "{cm:CommentoCollegamento}"
Name: "{autodesktop}\Calam"; Filename: "{app}\Calam.exe"; WorkingDir: "{app}"; Comment: "{cm:CommentoCollegamento}"; Tasks: desktopicon

[Run]
; Calam parte tramite Esplora risorse, come dal menu Start. Lanciato direttamente dall'installer erediterebbe la sua
; protezione RedirectionGuard, che vieta i collegamenti (junction) creati da uv: errore 448 alla preparazione.
Filename: "{win}\explorer.exe"; Parameters: """{app}\Calam.exe"""; Description: "{cm:LaunchProgram,Calam}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Quello che Calam.exe scarica e crea al primo avvio: l'ambiente Python, Python, i file scaricati da uv
Type: filesandordirs; Name: "{app}\ambiente"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\scaricati"
Type: files; Name: "{app}\scelta.txt"
Type: files; Name: "{app}\preparazione.log"
Type: dirifempty; Name: "{app}"

[Code]
var
  CancellaDatiUtente: Boolean;

{ Il comando "calam" da terminale: la cartella comandi (calam.cmd) nel PATH dell'utente, tolta alla disinstallazione }
function CartellaComandi(): String;
begin
  Result := ExpandConstant('{app}\comandi');
end;

{ Percorso senza le voci uguali a Cartella (maiuscole e \ finale non contano); le altre restano come sono }
function TogliDalPercorso(Percorso, Cartella: String): String;
var
  Voce, Resto: String;
  P: Integer;
begin
  Result := '';
  Resto := Percorso;
  while Resto <> '' do
  begin
    P := Pos(';', Resto);
    if P = 0 then
    begin
      Voce := Resto;
      Resto := '';
    end
    else
    begin
      Voce := Copy(Resto, 1, P - 1);
      Resto := Copy(Resto, P + 1, Length(Resto));
    end;
    if CompareText(RemoveBackslashUnlessRoot(Trim(Voce)), RemoveBackslashUnlessRoot(Cartella)) <> 0 then
    begin
      if Result <> '' then
        Result := Result + ';';
      Result := Result + Voce;
    end;
  end;
end;

procedure SistemaPercorso(Aggiungi: Boolean);
var
  Percorso, Nuovo: String;
begin
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', Percorso) then
    Percorso := '';
  Nuovo := TogliDalPercorso(Percorso, CartellaComandi());
  if Aggiungi then
  begin
    if Nuovo <> '' then
      Nuovo := Nuovo + ';';
    Nuovo := Nuovo + CartellaComandi();
  end;
  if Nuovo <> Percorso then
    RegWriteExpandStringValue(HKCU, 'Environment', 'Path', Nuovo);
end;

{ «Trascrivi con Calam» nel tasto destro: per ogni estensione che Calam legge (come audio.ESTENSIONI) e per le cartelle.
  Su Windows 11 compare sotto «Mostra altre opzioni». Calam.exe riceve il file; se Calam è già aperto, il file va
  nella sua coda (interfaccia/unica.py). }
const
  EstensioniCalam = '.mp3 .m4a .wav .flac .ogg .opus .aac .wma .mp4 .mkv .mov .webm .avi .m4v';

procedure SistemaVoceMenu(Chiave: String; Aggiungi: Boolean);
begin
  if Aggiungi then
  begin
    RegWriteStringValue(HKCU, Chiave, 'MUIVerb', CustomMessage('TrascriviConCalam'));
    RegWriteStringValue(HKCU, Chiave, 'Icon', ExpandConstant('{app}\Calam.exe'));
    RegWriteStringValue(HKCU, Chiave, 'MultiSelectModel', 'Player');
    RegWriteStringValue(HKCU, Chiave + '\command', '', '"' + ExpandConstant('{app}\Calam.exe') + '" "%1"');
  end
  else
    RegDeleteKeyIncludingSubkeys(HKCU, Chiave);
end;

procedure SistemaMenu(Aggiungi: Boolean);
var
  Resto, Estensione: String;
  Spazio: Integer;
begin
  Resto := EstensioniCalam + ' ';
  while Resto <> '' do
  begin
    Spazio := Pos(' ', Resto);
    Estensione := Copy(Resto, 1, Spazio - 1);
    Resto := Copy(Resto, Spazio + 1, Length(Resto));
    if Estensione <> '' then
      SistemaVoceMenu('Software\Classes\SystemFileAssociations\' + Estensione + '\shell\Calam', Aggiungi);
  end;
  SistemaVoceMenu('Software\Classes\Directory\shell\Calam', Aggiungi);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  { Anche negli aggiornamenti: chi toglie la spunta toglie il comando o la voce del menu }
  if CurStep = ssPostInstall then
  begin
    SistemaPercorso(WizardIsTaskSelected('comando'));
    SistemaMenu(WizardIsTaskSelected('menu'));
  end;
end;

{ La cartella delle impostazioni e dei modelli: come impostazioni.cartella_utente() in Python }
function CartellaUtente(): String;
begin
  Result := GetEnv('CALAM_HOME');
  if Result = '' then
    Result := ExpandConstant('{%USERPROFILE}\.calam');
end;

// Vero se gira un programma dell'ambiente di Calam (la finestra è pythonw.exe dentro la cartella ambiente)
function CalamInEsecuzione(): Boolean;
var
  Wmi, Servizio, Processi, Processo: Variant;
  Cartella, Percorso: String;
  I: Integer;
begin
  Result := False;
  Cartella := Lowercase(AddBackslash(ExpandConstant('{app}')));
  try
    Wmi := CreateOleObject('WbemScripting.SWbemLocator');
    Servizio := Wmi.ConnectServer('.', 'root\CIMV2');
    Processi := Servizio.ExecQuery('SELECT ExecutablePath FROM Win32_Process WHERE Name = ''pythonw.exe'' OR ' +
      'Name = ''python.exe'' OR Name = ''calam-finestra.exe'' OR Name = ''calam.exe'' OR Name = ''uv.exe''');
    for I := 0 to Processi.Count - 1 do
    begin
      Processo := Processi.ItemIndex(I);
      if not VarIsNull(Processo.ExecutablePath) then
      begin
        Percorso := Processo.ExecutablePath;
        Percorso := Lowercase(Percorso);
        if Pos(Cartella, Percorso) = 1 then
        begin
          Result := True;
          Exit;
        end;
      end;
    end;
  except
    { Se WMI non risponde si prosegue: al massimo qualche file resta e lo si cancella a mano }
    Result := False;
  end;
end;

function AspettaChiusura(): Boolean;
begin
  Result := True;
  while CalamInEsecuzione() do
  begin
    if SuppressibleMsgBox(CustomMessage('CalamAperto'), mbError, MB_RETRYCANCEL, IDCANCEL) = IDCANCEL then
    begin
      Result := False;
      Exit;
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not AspettaChiusura() then
    Result := CustomMessage('CalamAperto');
end;

function InitializeUninstall(): Boolean;
begin
  Result := AspettaChiusura();
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    CancellaDatiUtente := False;
    if DirExists(CartellaUtente()) then
      { Senza risposta (disinstallazione silenziosa) si tengono: i modelli pesano diversi GB }
      CancellaDatiUtente := SuppressibleMsgBox(FmtMessage(CustomMessage('CancellaDati'), [CartellaUtente()]),
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
  end;
  if CurUninstallStep = usPostUninstall then
  begin
    SistemaPercorso(False);
    SistemaMenu(False);
  end;
  if (CurUninstallStep = usPostUninstall) and CancellaDatiUtente then
    DelTree(CartellaUtente(), True, True, True);
end;
