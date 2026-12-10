<#
  Re-encodes the /story photos from the handoff originals for the web (D-026).
    scripts\optimize-images.ps1              1400 px wide, JPEG quality 78 (4.0 MB -> 1.8 MB for the set)
  Originals stay untouched in handoff\surely-story\images\surely (gitignored); the served copies in
  web\public\images\surely keep their names, so no markup changes. On screen the photos are at most about
  700 CSS px wide, so 1400 px still covers a 2x display. Uses .NET System.Drawing only (no installs).
#>
param([int]$MaxWidth = 1400, [int]$Quality = 78)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$src = Join-Path $root 'handoff\surely-story\images\surely'
$dst = Join-Path $root 'web\public\images\surely'
if (-not (Test-Path $src)) { throw "Originals not found at $src (the handoff folder is gitignored; restore it first)." }

Add-Type -AssemblyName System.Drawing
$codec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
$params = New-Object System.Drawing.Imaging.EncoderParameters 1
$params.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality), ([long]$Quality)

foreach ($file in Get-ChildItem $src -Filter *.jpg) {
    $img = [System.Drawing.Image]::FromFile($file.FullName)
    try {
        $w = [Math]::Min($MaxWidth, $img.Width)
        $h = [int][Math]::Round($img.Height * $w / $img.Width)
        $bmp = New-Object System.Drawing.Bitmap $w, $h
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        try {
            $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
            $g.DrawImage($img, 0, 0, $w, $h)
        } finally { $g.Dispose() }
        $out = Join-Path $dst $file.Name
        $bmp.Save($out, $codec, $params)
        $bmp.Dispose()
        '{0,-18} {1}x{2} -> {3}x{4}  {5,4} KB -> {6,4} KB' -f $file.Name, $img.Width, $img.Height, $w, $h,
            [int]($file.Length / 1KB), [int]((Get-Item $out).Length / 1KB)
    } finally { $img.Dispose() }
}
