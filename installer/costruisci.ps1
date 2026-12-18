# Costruisce l'installer di Calam: installer\uscita\Calam-<versione>-installa.exe
#
# 1. costruisce il wheel di Calam (uv build --wheel)
# 2. scarica uv.exe e ffmpeg (solo la prima volta: restano in installer\scaricati) e ne controlla l'impronta SHA-256
# 3. compila il programma di avvio Calam.exe con il compilatore C# che Windows ha già (.NET Framework 4.8)
# 4. prepara la cartella installer\costruzione\app con tutto quello che va nell'installer
# 5. compila installer\calam.iss con Inno Setup 6 (ISCC.exe)
#
# Uso, dalla cartella del repository:
#   powershell -ExecutionPolicy Bypass -File installer\costruisci.ps1
#   powershell -ExecutionPolicy Bypass -File installer\costruisci.ps1 -SoloCartella   # senza Inno Setup: si ferma al punto 4

[CmdletBinding()]
param(
    # La versione di uv da mettere nell'installer: deve conoscere "uv pip install --torch-backend" e "--excludes"
    [string]$UvVersione = '0.13.10',
    # Le build di ffmpeg di BtbN (GitHub): la versione stabile più recente "lgpl-shared" per Windows a 64 bit.
    # Con -FfmpegRamo n8.0 si sceglie un ramo preciso.
    [string]$FfmpegRamo = '',
    # Prepara solo installer\costruzione\app, senza compilare l'installer
    [switch]$SoloCartella
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'     # Invoke-WebRequest è molto più veloce senza la barra
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$installer = $PSScriptRoot
$radice = Split-Path -Parent $installer
$scaricati = Join-Path $installer 'scaricati'
$costruzione = Join-Path $installer 'costruzione'
$app = Join-Path $costruzione 'app'
$uscita = Join-Path $installer 'uscita'

function Passo([string]$testo) { Write-Host ''; Write-Host "== $testo" -ForegroundColor Cyan }

function Ferma([string]$testo) {
    Write-Host ''
    Write-Host $testo -ForegroundColor Red
    exit 1
}

function Trova-Iscc {
    $candidati = @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )
    foreach ($c in $candidati) { if ($c -and (Test-Path $c)) { return $c } }
    $nelPath = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($nelPath) { return $nelPath.Source }
    return $null
}

function Scarica([string]$indirizzo, [string]$file) {
    Write-Host "   scarico $indirizzo"
    $parziale = "$file.parziale"
    Invoke-WebRequest -Uri $indirizzo -OutFile $parziale -UseBasicParsing -Headers @{ 'User-Agent' = 'calam-costruisci' }
    Move-Item -Force $parziale $file
}

function Controlla-Impronta([string]$file, [string]$attesa) {
    $vera = (Get-FileHash -Algorithm SHA256 $file).Hash
    if ($vera -ne $attesa.Trim().ToUpper()) {
        Remove-Item -Force $file
        Ferma "L'impronta SHA-256 di $(Split-Path -Leaf $file) non è quella pubblicata: file cancellato, riprova."
    }
    Write-Host "   impronta SHA-256 controllata: $(Split-Path -Leaf $file)"
}

# --- 0. Inno Setup c'è? Meglio saperlo prima di scaricare -------------------------------------------------------------
$iscc = $null
if (-not $SoloCartella) {
    $iscc = Trova-Iscc
    if (-not $iscc) {
        Ferma (@(
            'Inno Setup 6 non è installato: serve per compilare l''installer.',
            '',
            'Installalo in uno di questi modi, poi rilancia questo script:',
            '  winget install --id JRSoftware.InnoSetup -e',
            '  oppure scaricalo da https://jrsoftware.org/isdl.php (Inno Setup 6, versione stabile)',
            '',
            'Per preparare solo la cartella dell''installer senza compilarlo:',
            '  powershell -ExecutionPolicy Bypass -File installer\costruisci.ps1 -SoloCartella'
        ) -join [Environment]::NewLine)
    }
}
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) { Ferma "Non trovo il compilatore C# di Windows ($csc): serve .NET Framework 4.8." }
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { Ferma 'Non trovo uv nel PATH: serve per costruire il wheel (https://docs.astral.sh/uv/).' }

$versione = (Select-String -Path (Join-Path $radice 'pyproject.toml') -Pattern '^version\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value
Write-Host "Calam $versione"

if (Test-Path $costruzione) { Remove-Item -Recurse -Force $costruzione }
New-Item -ItemType Directory -Force -Path $app, $scaricati, "$app\pacchetti", "$app\uv", "$app\ffmpeg" | Out-Null

# --- 1. Il wheel di Calam ---------------------------------------------------------------------------------------------
Passo 'Costruisco il wheel di Calam'
Push-Location $radice
try {
    & uv build --wheel --out-dir "$app\pacchetti"
    if ($LASTEXITCODE -ne 0) { Ferma 'uv build non è riuscito.' }
}
finally { Pop-Location }
Remove-Item -Force "$app\pacchetti\.gitignore" -ErrorAction SilentlyContinue    # lo crea uv build
$wheel = Get-ChildItem "$app\pacchetti\calam-*.whl" | Select-Object -First 1
if (-not $wheel) { Ferma 'uv build non ha creato il wheel.' }
# Le pagine della finestra devono esserci, o Calam si apre vuoto
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [IO.Compression.ZipFile]::OpenRead($wheel.FullName)
try {
    $nomi = $zip.Entries | ForEach-Object { $_.FullName }
    foreach ($serve in 'calam/interfaccia/index.html', 'calam/interfaccia/stile.css', 'calam/interfaccia/app.js') {
        if ($nomi -notcontains $serve) { Ferma "Il wheel non contiene $serve." }
    }
}
finally { $zip.Dispose() }
Write-Host "   $($wheel.Name)"

# --- 2a. uv -----------------------------------------------------------------------------------------------------------
Passo "uv $UvVersione"
$uvZip = Join-Path $scaricati "uv-$UvVersione-x86_64-pc-windows-msvc.zip"
if (-not (Test-Path $uvZip)) {
    $base = "https://github.com/astral-sh/uv/releases/download/$UvVersione/uv-x86_64-pc-windows-msvc.zip"
    Scarica $base $uvZip
    Scarica "$base.sha256" "$uvZip.sha256"
}
Controlla-Impronta $uvZip ((Get-Content "$uvZip.sha256" -Raw).Split(' ')[0])
$temp = Join-Path $costruzione 'uv-zip'
Expand-Archive -Force $uvZip $temp
Copy-Item (Get-ChildItem $temp -Recurse -Filter uv.exe | Select-Object -First 1).FullName "$app\uv\uv.exe"
$uvDentro = (& "$app\uv\uv.exe" --version)
Write-Host "   $uvDentro"

# --- 2b. ffmpeg (build LGPL di BtbN, con le librerie a parte: più piccola e compatibile con la GPL-3.0) -----------------
Passo 'ffmpeg'
$ffZip = Get-ChildItem $scaricati -Filter 'ffmpeg-n*-win64-lgpl-shared-*.zip' -ErrorAction SilentlyContinue |
    Where-Object { -not $FfmpegRamo -or $_.Name -like "ffmpeg-$FfmpegRamo*" } | Sort-Object Name | Select-Object -Last 1
if (-not $ffZip) {
    $rilascio = Invoke-RestMethod -UseBasicParsing -Headers @{ 'User-Agent' = 'calam-costruisci' } `
        -Uri 'https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/tags/latest'
    $candidati = $rilascio.assets | Where-Object { $_.name -match '^ffmpeg-n(\d+)\.(\d+)-latest-win64-lgpl-shared-\d+\.\d+\.zip$' }
    if ($FfmpegRamo) { $candidati = $candidati | Where-Object { $_.name -like "ffmpeg-$FfmpegRamo-*" } }
    $scelto = $candidati | Sort-Object { [int]($_.name -replace '^ffmpeg-n(\d+)\.(\d+).*', '$1') },
                                       { [int]($_.name -replace '^ffmpeg-n(\d+)\.(\d+).*', '$2') } | Select-Object -Last 1
    if (-not $scelto) { Ferma 'Non trovo una build "win64-lgpl-shared" di ffmpeg tra i rilasci di BtbN/FFmpeg-Builds.' }
    $impronte = $rilascio.assets | Where-Object { $_.name -eq 'checksums.sha256' } | Select-Object -First 1
    # Le build "latest" cambiano ogni giorno: nel nome del file si mette la data, per sapere quale è finita nell'installer
    $data = ([datetime]$scelto.updated_at).ToString('yyyy-MM-dd')
    $file = Join-Path $scaricati ($scelto.name -replace '\.zip$', "-$data.zip")
    Scarica $scelto.browser_download_url $file
    if ($impronte) {
        Scarica $impronte.browser_download_url "$file.sha256"
        $riga = Get-Content "$file.sha256" | Where-Object { $_ -match [regex]::Escape($scelto.name) } | Select-Object -First 1
        if (-not $riga) { Ferma "checksums.sha256 non contiene $($scelto.name)." }
        Set-Content -Path "$file.sha256" -Value $riga -Encoding ASCII
    }
    $ffZip = Get-Item $file
}
if (Test-Path "$($ffZip.FullName).sha256") {
    Controlla-Impronta $ffZip.FullName ((Get-Content "$($ffZip.FullName).sha256" -Raw).Trim().Split(' ')[0])
} else {
    Write-Host '   attenzione: impronta SHA-256 di ffmpeg non disponibile' -ForegroundColor Yellow
}
$temp = Join-Path $costruzione 'ffmpeg-zip'
Expand-Archive -Force $ffZip.FullName $temp
$bin = Get-ChildItem $temp -Recurse -Directory -Filter bin | Select-Object -First 1
# ffmpeg.exe, ffprobe.exe e le loro librerie; ffplay non serve
Get-ChildItem $bin.FullName -File | Where-Object { $_.Name -ne 'ffplay.exe' } | Copy-Item -Destination "$app\ffmpeg"
$licenza = Get-ChildItem $temp -Recurse -File -Filter 'LICENSE*' | Select-Object -First 1
if ($licenza) { Copy-Item $licenza.FullName "$app\ffmpeg\LICENSE-ffmpeg.txt" }
$ffInfo = @(& "$app\ffmpeg\ffmpeg.exe" -hide_banner -version)
if ($LASTEXITCODE -ne 0) { Ferma 'ffmpeg non funziona.' }
& "$app\ffmpeg\ffprobe.exe" -hide_banner -version | Out-Null
if ($LASTEXITCODE -ne 0) { Ferma 'ffprobe non funziona.' }
$ffVersione = $ffInfo[0]
if ($ffInfo -match '--enable-gpl') { Ferma 'Questa build di ffmpeg è GPL, non LGPL: controlla il file scelto.' }
Set-Content -Path "$app\ffmpeg\LEGGIMI-ffmpeg.txt" -Encoding UTF8 -Value @(
    'FFmpeg (https://ffmpeg.org) è distribuito con licenza LGPL 2.1 o successiva: vedi LICENSE-ffmpeg.txt.',
    'Questa è una build di https://github.com/BtbN/FFmpeg-Builds, senza modifiche.',
    "File: $($ffZip.Name)",
    "Versione: $ffVersione",
    'Il codice sorgente di questa versione: https://github.com/FFmpeg/FFmpeg (il codice dopo la "g" nella versione è il commit);',
    'gli script usati per la build: https://github.com/BtbN/FFmpeg-Builds.'
)
Write-Host "   $ffVersione"

# --- 3. Il programma di avvio -----------------------------------------------------------------------------------------
Passo 'Compilo Calam.exe'
# I caratteri di Calam vanno dentro Calam.exe: la finestra di preparazione li usa prima che l'ambiente esista
$caratteri = Join-Path $radice 'src\calam\interfaccia\caratteri'
$risorse = 'IMFellEnglish-Regular.ttf', 'AtkinsonHyperlegibleNext.ttf' | ForEach-Object { "-resource:$caratteri\$_,$_" }
# La versione dentro Calam.exe (Proprietà > Dettagli), uguale a quella del pacchetto: la firma digitale la controlla
$numeri = (($versione -split '[^0-9.]')[0].Split('.') + @('0', '0', '0', '0'))[0..3] -join '.'
$versioneCs = Join-Path $costruzione 'versione.cs'
[IO.File]::WriteAllText($versioneCs, @(
    'using System.Reflection;',
    "[assembly: AssemblyVersion(""$numeri"")]",
    "[assembly: AssemblyFileVersion(""$numeri"")]",
    "[assembly: AssemblyInformationalVersion(""$versione"")]"
) -join [Environment]::NewLine)
& $csc -nologo -target:winexe -optimize+ -codepage:65001 "-win32icon:$installer\calam.ico" "-out:$app\Calam.exe" `
    -r:System.Windows.Forms.dll -r:System.Drawing.dll @risorse "$installer\avvio\Calam.cs" $versioneCs
if ($LASTEXITCODE -ne 0) { Ferma 'La compilazione di Calam.exe non è riuscita.' }

# --- 4. Il resto della cartella ---------------------------------------------------------------------------------------
Passo 'Preparo la cartella dell''installer'
Copy-Item "$installer\escludi-scheda.txt", "$installer\escludi-processore.txt", "$installer\crediti.txt" $app
Copy-Item "$radice\LICENSE" "$app\LICENSE.txt"
# il comando "calam" da terminale: l'installer mette la cartella comandi nel PATH dell'utente
Copy-Item -Recurse "$installer\comandi" $app
# le licenze dei caratteri che Calam.exe contiene
Copy-Item "$caratteri\OFL-*.txt" $app
Remove-Item -Recurse -Force (Join-Path $costruzione 'uv-zip'), (Join-Path $costruzione 'ffmpeg-zip'), $versioneCs
$peso = (Get-ChildItem $app -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("   {0}  ({1:N0} MB prima della compressione)" -f $app, $peso)

if ($SoloCartella) {
    Write-Host ''
    Write-Host 'Cartella pronta. Per provarla senza installer: avvia costruzione\app\Calam.exe.' -ForegroundColor Green
    exit 0
}

# --- 5. L'installer ---------------------------------------------------------------------------------------------------
Passo 'Compilo l''installer con Inno Setup'
& $iscc /Q "/DVersione=$versione" "/DVersioneNumeri=$numeri" "/DStaging=$app" "/O$uscita" "$installer\calam.iss"
if ($LASTEXITCODE -ne 0) { Ferma 'Inno Setup non è riuscito a compilare l''installer.' }
$setup = Join-Path $uscita "Calam-$versione-installa.exe"
Write-Host ''
Write-Host ("Pronto: {0}  ({1:N1} MB)" -f $setup, ((Get-Item $setup).Length / 1MB)) -ForegroundColor Green
