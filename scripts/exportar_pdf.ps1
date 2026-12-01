<#
.SYNOPSIS
    Actualiza el indice de un .docx de Assertiva y lo exporta a PDF con Microsoft Word.

.DESCRIPTION
    Abre el documento en Word por automatizacion, incrusta las fuentes TrueType (Noto Sans) para que el documento
    se vea igual en otro equipo, actualiza el indice y los demas campos (dos pasadas, porque el indice cambia la
    paginacion), guarda el .docx y lo exporta a PDF con marcadores desde los titulos. El PDF queda junto al .docx.

    Codigos de salida: 0 = PDF generado; 1 = no existe el .docx; 2 = Word no esta instalado;
    3 = Word abrio el archivo en vista protegida (moverlo a una carpeta propia, no %TEMP% ni Descargas, y repetir).

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\exportar_pdf.ps1 -Docx "C:\Trabajo\Minuta v1.1.docx"
#>
[CmdletBinding(PositionalBinding = $false)]
param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [string]$Pdf,
    [switch]$SinIncrustarFuentes
)

$ErrorActionPreference = "Stop"
$wdExportFormatPDF = 17
$wdDoNotSaveChanges = 0

$source = (Resolve-Path -LiteralPath $Docx -ErrorAction SilentlyContinue)
if (-not $source -or [IO.Path]::GetExtension($source.Path) -ne ".docx") {
    Write-Host "No existe el documento .docx indicado: $Docx"
    exit 1
}
$source = $source.Path
if (-not $Pdf) { $Pdf = [IO.Path]::ChangeExtension($source, ".pdf") }

try {
    $word = New-Object -ComObject Word.Application
} catch {
    Write-Host "Microsoft Word no esta disponible en este equipo. El entregable es el .docx: al abrirlo, actualizar el indice con F9."
    exit 2
}

$document = $null
try {
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($source, $false, $false, $false)
    if (-not $document) {
        Write-Host "Word no abrio el documento (vista protegida). Moverlo a una carpeta de trabajo propia y repetir."
        exit 3
    }
    if (-not $SinIncrustarFuentes) { $document.EmbedTrueTypeFonts = $true }
    foreach ($toc in $document.TablesOfContents) { $toc.Update() }
    [void]$document.Fields.Update()
    foreach ($toc in $document.TablesOfContents) { $toc.UpdatePageNumbers() }
    $document.Save()
    $document.ExportAsFixedFormat($Pdf, $wdExportFormatPDF, $false, 0, 0, 1, 1, 0, $true, $true, 1)
    Write-Host "PDF generado: $Pdf"
} finally {
    if ($document) { $document.Close($wdDoNotSaveChanges) }
    $word.Quit()
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word)
}
$global:LASTEXITCODE = 0
