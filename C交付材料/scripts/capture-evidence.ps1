# PowerShell 7 on Windows, STA. Render excerpts from the OpenChord logs.
param(
    [string] $Results = (Join-Path $PSScriptRoot '../results'),
    [string] $Output = (Join-Path $PSScriptRoot '../screenshots'),
    [switch] $LiveConsole
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName WindowsBase, PresentationCore, PresentationFramework
[void] [IO.Directory]::CreateDirectory($Output)

function Get-LogExcerpt {
    param([string] $File, [string] $Pattern, [string] $Until)
    $lines = foreach ($line in Get-Content -LiteralPath (Join-Path $Results $File)) {
        if ($line -match $Pattern) { $line.TrimEnd() }
        if ($Until -and $line -match $Until) { break }
    }
    if (-not $lines) { throw "No matching output in $File" }
    $lines
}

function Format-LogExcerpt {
    param([string[]] $Lines)
    foreach ($line in $Lines) {
        # Keep a single query ID and key hash. Full node IDs remain in the logs.
        if ($line -match '^(.*\[C-LOOKUP\] query=\S+) attempt=\d+ (hop=.+)$') {
            $request = $Matches[1]
            $event = $Matches[2]
            if ($event -match 'event=begin ') {
                $request
                $event -replace ' origin=.*$', ''
                continue
            }
            $event = $event -replace '@[0-9A-F]{40}', '' -replace ' target=[0-9A-F]{40}', ''
            $event -replace ' (source|finger)=', ([Environment]::NewLine + '      $1=')
        } elseif ($line -match '^(\[C-PRED\]).* (ping=.+)$') {
            "$($Matches[1]) $($Matches[2])"
        } else {
            $line
        }
    }
}

function Save-LogImage {
    param([string] $File, [string[]] $Original, [string[]] $Changed)
    $page = [Windows.Controls.StackPanel]::new()
    $page.Background = [Windows.Media.Brushes]::White
    [Windows.Media.TextOptions]::SetTextRenderingMode($page, [Windows.Media.TextRenderingMode]::Grayscale)
    foreach ($label in @('原版', 'C 版')) {
        $heading = [Windows.Controls.TextBlock]::new()
        $heading.Text = $label
        $heading.FontFamily = [Windows.Media.FontFamily]::new('Microsoft YaHei UI')
        $heading.FontWeight = [Windows.FontWeights]::SemiBold
        $heading.FontSize = 18
        $heading.Foreground = [Windows.Media.Brushes]::Black
        $heading.Margin = [Windows.Thickness]::new(20,14,20,5)
        [void] $page.Children.Add($heading)

        $lines = if ($label -eq '原版') { $Original } else { $Changed }
        $text = [Windows.Controls.TextBlock]::new()
        $text.Text = (Format-LogExcerpt $lines) -join [Environment]::NewLine
        $text.FontFamily = [Windows.Media.FontFamily]::new('Consolas')
        $text.Foreground = [Windows.Media.Brushes]::Black
        $text.FontSize = 18
        $text.LineHeight = 24
        $text.Margin = [Windows.Thickness]::new(20,0,20,9)
        [void] $page.Children.Add($text)
    }

    # Size the white background to the text instead of wrapping IDs and hashes.
    $page.Measure([Windows.Size]::new([double]::PositiveInfinity, [double]::PositiveInfinity))
    $width = [Math]::Ceiling($page.DesiredSize.Width)
    $height = [Math]::Ceiling($page.DesiredSize.Height)
    $page.Arrange([Windows.Rect]::new(0,0,$width,$height))
    $page.UpdateLayout()
    $image = [Windows.Media.Imaging.RenderTargetBitmap]::new(
        2*$width,2*$height,192,192,[Windows.Media.PixelFormats]::Pbgra32)
    $image.Render($page)
    $encoder = [Windows.Media.Imaging.PngBitmapEncoder]::new()
    $encoder.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($image))
    $stream = [IO.File]::Create((Join-Path $Output $File))
    try { $encoder.Save($stream) } finally { $stream.Dispose() }
}

# Capture the first read during the interactive demo or from its saved logs.
if ($LiveConsole -or ((Test-Path -LiteralPath (Join-Path $Results 'original-console.log')) -and
                      (Test-Path -LiteralPath (Join-Path $Results 'c-console.log')))) {
    $end = "Values retrieved from node 'n1'"
    $pattern = "inserted successfully|Values associated|^distributed|$end|\[C-LOOKUP\]"
    $before = Get-LogExcerpt 'original-console.log' $pattern $end
    $after = Get-LogExcerpt 'c-console.log' "^Node n\d with id|$pattern" $end
    if ($before[-1] -notmatch $end -or $after[-1] -notmatch $end) {
        throw 'The first console read has not finished.'
    }
    Save-LogImage 'console.png' $before $after
}
if ($LiveConsole) { return }

$changed = 'c-route-oclocal-1.log'
$begin = Select-String -LiteralPath (Join-Path $Results $changed) -SimpleMatch 'event=begin key="[Key: book:7]"' |
    Select-Object -First 1
if ($begin.Line -notmatch 'query=(\S+)') { throw "Missing query ID in $changed" }
$query = $Matches[1]
$before = Get-LogExcerpt 'original-route-oclocal-1.log' 'INPUT retrieve key=book:7|PASS cross-node lookup'
$after = Get-LogExcerpt $changed "query=$query |PASS cross-node lookup"
Save-LogImage 'lookup.png' $before $after

$end = 'RESULT case=transient'
$before = Get-LogExcerpt 'original-transient-1.log' "PROBE transient|EVENT reattach|$end" $end
$after = Get-LogExcerpt 'c-transient-1.log' "action=(keep streak=[12]|reset streak=2) threshold=3|$end" $end
Save-LogImage 'transient.png' $before $after

$pattern = 'EVENT crash|ping=failed action=|RESULT case=crash|returned \[after-rejoin\]|RESULT case=rejoin'
$before = Get-LogExcerpt 'original-crash-1.log' $pattern
$after = Get-LogExcerpt 'c-crash-1.log' $pattern
Save-LogImage 'crash-rejoin.png' $before $after
