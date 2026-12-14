# Crea installer\calam.ico dai disegni in brand\, senza programmi da scaricare:
# Microsoft Edge (che Windows ha già) disegna gli SVG in PNG grandi, poi System.Drawing li rimpicciolisce.
# Le misure piccole (16-24 pixel) usano brand\calam-icona-16.svg, più semplice, su fondo carta.
#
# Uso:  powershell -ExecutionPolicy Bypass -File installer\crea-icona.ps1

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$radice = Split-Path -Parent $PSScriptRoot
$uscita = Join-Path $PSScriptRoot 'calam.ico'
$lavoro = Join-Path ([IO.Path]::GetTempPath()) ('calam-icona-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $lavoro | Out-Null

function Trova-Edge {
    foreach ($p in @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
                     "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe")) {
        if (Test-Path $p) { return $p }
    }
    throw 'Non trovo Microsoft Edge: serve per disegnare gli SVG.'
}

# Disegna un SVG in un PNG con fondo trasparente; il disegno occupa il quadrato in alto a sinistra di $lato pixel.
# La finestra è il doppio del disegno e la scala è fissata a 1: con una finestra stretta, o con lo schermo
# ingrandito al 125-150%, Edge restringeva il disegno e l'icona usciva tagliata a destra.
function Disegna-Svg([string]$svg, [string]$png, [int]$lato) {
    $html = Join-Path $lavoro ([IO.Path]::GetFileNameWithoutExtension($png) + '.html')
    $uri = ([Uri](Resolve-Path $svg).Path).AbsoluteUri
    Set-Content -Path $html -Encoding UTF8 -Value ("<!DOCTYPE html><html><body style=`"margin:0;background:transparent`">" +
        "<img src=`"$uri`" width=`"$lato`" height=`"$lato`" style=`"display:block`"></body></html>")
    $profilo = Join-Path $lavoro 'profilo-edge'
    $argomenti = @('--headless', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--allow-file-access-from-files',
                   "--user-data-dir=`"$profilo`"", '--default-background-color=00000000', '--force-device-scale-factor=1',
                   "--window-size=$(2 * $lato),$(2 * $lato)", "--screenshot=`"$png`"", ([Uri]$html).AbsoluteUri)
    $p = Start-Process -FilePath (Trova-Edge) -ArgumentList $argomenti -Wait -PassThru -WindowStyle Hidden
    if (-not (Test-Path $png)) { throw "Edge non ha creato $png (codice $($p.ExitCode))." }
    # il quadrato carta deve arrivare fino all'ultimo pixel a destra e in basso, altrimenti il disegno è deformato
    $b = New-Object System.Drawing.Bitmap $png
    $destra = $b.GetPixel($lato - 2, [int]($lato / 2)).A; $sotto = $b.GetPixel([int]($lato / 2), $lato - 2).A
    $fuori = $b.GetPixel($lato + 2, [int]($lato / 2)).A
    if ($destra -lt 200 -or $sotto -lt 200 -or $fuori -gt 0) { $b.Dispose(); throw "Edge ha disegnato $png deformato: l'icona verrebbe tagliata." }
    # si tiene solo il quadrato del disegno
    $quadrato = $b.Clone((New-Object System.Drawing.Rectangle 0, 0, $lato, $lato), $b.PixelFormat); $b.Dispose()
    $quadrato.Save($png, [System.Drawing.Imaging.ImageFormat]::Png); $quadrato.Dispose()
}

function Rimpicciolisci([System.Drawing.Bitmap]$origine, [int]$lato) {
    $b = New-Object System.Drawing.Bitmap $lato, $lato, ([System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($b)
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $g.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
    $g.Clear([System.Drawing.Color]::Transparent)
    $quadrato = [math]::Min($origine.Width, $origine.Height)
    $g.DrawImage($origine, (New-Object System.Drawing.Rectangle 0, 0, $lato, $lato),
                 (New-Object System.Drawing.Rectangle 0, 0, $quadrato, $quadrato), [System.Drawing.GraphicsUnit]::Pixel)
    $g.Dispose()
    return $b
}

# Un'immagine dell'icona come bitmap a 32 bit (BITMAPINFOHEADER + pixel dal basso + maschera AND)
function Bmp-Icona([System.Drawing.Bitmap]$b) {
    $lato = $b.Width
    $m = New-Object IO.MemoryStream
    $w = New-Object IO.BinaryWriter $m
    $w.Write([int]40); $w.Write([int]$lato); $w.Write([int]($lato * 2)); $w.Write([int16]1); $w.Write([int16]32)
    $w.Write([int]0); $w.Write([int]0); $w.Write([int]0); $w.Write([int]0); $w.Write([int]0); $w.Write([int]0)
    for ($y = $lato - 1; $y -ge 0; $y--) {
        for ($x = 0; $x -lt $lato; $x++) {
            $c = $b.GetPixel($x, $y)
            $w.Write([byte]$c.B); $w.Write([byte]$c.G); $w.Write([byte]$c.R); $w.Write([byte]$c.A)
        }
    }
    $rigaMaschera = [int]([math]::Ceiling($lato / 32.0) * 4)
    $w.Write((New-Object byte[] ($rigaMaschera * $lato)))
    $w.Flush()
    return , $m.ToArray()
}

function Png-Icona([System.Drawing.Bitmap]$b) {
    $m = New-Object IO.MemoryStream
    $b.Save($m, [System.Drawing.Imaging.ImageFormat]::Png)
    return , $m.ToArray()
}

try {
    # Il disegno piccolo non ha fondo: gli si mette lo stesso quadrato carta dell'icona grande
    $piccolo = Join-Path $lavoro 'piccola.svg'
    $testo = Get-Content -Raw -Encoding UTF8 (Join-Path $radice 'brand\calam-icona-16.svg')
    $testo = $testo -replace '(<svg[^>]*>)', '$1<rect width="200" height="200" rx="40" fill="#f3ead8"/>'
    Set-Content -Path $piccolo -Value $testo -Encoding UTF8

    $grande = Join-Path $lavoro 'grande.png'
    $piccola = Join-Path $lavoro 'piccola.png'
    Disegna-Svg (Join-Path $radice 'brand\calam-icona-app.svg') $grande 512
    Disegna-Svg $piccolo $piccola 512
    $bGrande = New-Object System.Drawing.Bitmap $grande
    $bPiccola = New-Object System.Drawing.Bitmap $piccola

    $immagini = @()
    foreach ($lato in 256, 64, 48, 40, 32, 24, 20, 16) {
        $origine = if ($lato -le 24) { $bPiccola } else { $bGrande }
        $b = Rimpicciolisci $origine $lato
        $dati = if ($lato -ge 256) { Png-Icona $b } else { Bmp-Icona $b }
        $immagini += , @($lato, $dati)
        $b.Dispose()
    }
    $bGrande.Dispose(); $bPiccola.Dispose()

    # Il file .ico: intestazione, un elenco con misura e posizione di ogni immagine, poi le immagini
    $m = New-Object IO.MemoryStream
    $w = New-Object IO.BinaryWriter $m
    $w.Write([int16]0); $w.Write([int16]1); $w.Write([int16]$immagini.Count)
    $posizione = 6 + 16 * $immagini.Count
    foreach ($i in $immagini) {
        $lato = $i[0]; $dati = $i[1]
        $l = if ($lato -ge 256) { 0 } else { $lato }
        $w.Write([byte]$l); $w.Write([byte]$l); $w.Write([byte]0); $w.Write([byte]0)
        $w.Write([int16]1); $w.Write([int16]32); $w.Write([int]$dati.Length); $w.Write([int]$posizione)
        $posizione += $dati.Length
    }
    foreach ($i in $immagini) { $w.Write([byte[]]$i[1]) }
    $w.Flush()
    [IO.File]::WriteAllBytes($uscita, $m.ToArray())
    # la stessa icona per la finestra di Calam (src/calam/interfaccia/calam.ico, va nel pacchetto)
    Copy-Item $uscita (Join-Path $radice 'src\calam\interfaccia\calam.ico') -Force
    Write-Host "Creata $uscita ($($immagini.Count) misure, da 16 a 256 pixel)."
}
finally {
    Remove-Item -Recurse -Force $lavoro -ErrorAction SilentlyContinue
}
