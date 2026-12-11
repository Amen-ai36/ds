# PowerShell 7 on Windows, STA. Capture log replay panels off-screen.
param(
    [string] $Results = (Join-Path $PSScriptRoot '../results'),
    [string] $Output = (Join-Path $PSScriptRoot '../screenshots')
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName WindowsBase, PresentationCore, PresentationFramework
[void] [IO.Directory]::CreateDirectory($Output)

function New-TextBlock {
    param([string] $Value, [double] $Size, [string] $Color, [string] $Font = 'Microsoft YaHei UI')
    $block = [Windows.Controls.TextBlock]::new()
    $block.Text = $Value
    $block.FontFamily = [Windows.Media.FontFamily]::new($Font)
    $block.FontSize = $Size
    $block.Foreground = [Windows.Media.BrushConverter]::new().ConvertFromString($Color)
    $block.TextWrapping = [Windows.TextWrapping]::Wrap
    $block
}

function Add-Text {
    param($Parent, [string] $Value, [double] $Size, [string] $Color, [int] $Space,
        [switch] $Bold, [string] $Font = 'Microsoft YaHei UI')
    $block = New-TextBlock $Value $Size $Color $Font
    $block.Margin = [Windows.Thickness]::new(0,0,0,$Space)
    if ($Bold) { $block.FontWeight = [Windows.FontWeights]::SemiBold }
    [void] $Parent.Children.Add($block)
}

function New-Card {
    param([string] $Title, [string] $Source, [string] $Body)
    $panel = [Windows.Controls.StackPanel]::new()
    Add-Text $panel $Title 18 '#101C35' 5 -Bold
    Add-Text $panel $Source 13 '#4C5C70' 10
    Add-Text $panel $Body 13 '#14253C' 0 -Font 'Consolas'
    $card = [Windows.Controls.Border]::new()
    $card.Background = [Windows.Media.Brushes]::White
    $card.BorderBrush = [Windows.Media.BrushConverter]::new().ConvertFromString('#D1DBE8')
    $card.BorderThickness = [Windows.Thickness]::new(1)
    $card.Padding = [Windows.Thickness]::new(18,14,18,16)
    $card.Child = $panel
    $card
}

function Get-EvidenceLines {
    param([string] $File, [string] $Pattern, [int] $EndLine = [int]::MaxValue)
    $rows = @(Select-String -LiteralPath (Join-Path $Results $File) -Pattern $Pattern |
        Where-Object { $_.LineNumber -le $EndLine })
    if ($rows.Count -eq 0) { throw "No matching output in $File" }
    ($rows | ForEach-Object { '{0,3}  {1}' -f $_.LineNumber, $_.Line }) -join [Environment]::NewLine
}

function Save-Panel {
    param([string] $File, [string] $Title, [string] $Context, [string] $Finding,
        $Before, $After, [switch] $Stacked)
    $page = [Windows.Controls.StackPanel]::new()
    Add-Text $page '实验三 OpenChord   运行日志回放' 14 '#345C85' 8 -Bold
    Add-Text $page $Title 31 '#101C35' 8 -Bold
    Add-Text $page $Context 16 '#4C5C70' 15
    if ($Stacked) {
        $Before.Margin = [Windows.Thickness]::new(0,0,0,12)
        [void] $page.Children.Add($Before)
        [void] $page.Children.Add($After)
    } else {
        $columns = [Windows.Controls.Grid]::new()
        foreach ($ratio in @(0.43,0.57)) {
            $definition = [Windows.Controls.ColumnDefinition]::new()
            $definition.Width = [Windows.GridLength]::new($ratio,[Windows.GridUnitType]::Star)
            [void] $columns.ColumnDefinitions.Add($definition)
        }
        $Before.Margin = [Windows.Thickness]::new(0,0,12,0)
        [Windows.Controls.Grid]::SetColumn($After,1)
        [void] $columns.Children.Add($Before)
        [void] $columns.Children.Add($After)
        [void] $page.Children.Add($columns)
    }
    Add-Text $page ([Environment]::NewLine + $Finding) 16 '#214869' 0

    $window = [Windows.Controls.Border]::new()
    $window.Background = [Windows.Media.BrushConverter]::new().ConvertFromString('#EEF3F9')
    $window.Padding = [Windows.Thickness]::new(32,24,32,24)
    $window.Child = $page
    $width = 1600
    $window.Measure([Windows.Size]::new($width,[double]::PositiveInfinity))
    $height = [Math]::Ceiling($window.DesiredSize.Height)
    $window.Arrange([Windows.Rect]::new(0,0,$width,$height))
    $window.UpdateLayout()
    $screen = [Windows.Media.Imaging.RenderTargetBitmap]::new(
        $width,$height,96,96,[Windows.Media.PixelFormats]::Pbgra32)
    $screen.Render($window)
    $encoder = [Windows.Media.Imaging.PngBitmapEncoder]::new()
    $encoder.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($screen))
    $stream = [IO.File]::Create((Join-Path $Output $File))
    try { $encoder.Save($stream) } finally { $stream.Dispose() }
}

$original = 'original-route-oclocal-1.log'
$changed = 'c-route-oclocal-1.log'
$begin = Select-String -LiteralPath (Join-Path $Results $changed) -Pattern 'event=begin key="\[Key: book:7\]"' |
    Select-Object -First 1
$query = [regex]::Match($begin.Line,'query=([^ ]+)').Groups[1].Value
$before = New-Card '原版查询' $original (Get-EvidenceLines $original 'INPUT retrieve key=book:7|PASS cross-node lookup')
$after = New-Card 'C 版逐跳查询' $changed (Get-EvidenceLines $changed "query=$query |PASS cross-node lookup")
$scenario = 'oclocal 四节点   ID 首字节 20、60、A0、E0   后继列表容量 2'
$finding = 'A 转发给 C，C 依据 (A0…, E0…] 定位到 D，入口从 D 读取 distributed。左侧数字为原始日志行号。'
Save-Panel 'lookup.png' '从节点 A 查询 book:7' $scenario $finding $before $after -Stacked

$original = 'original-transient-1.log'
$changed = 'c-transient-1.log'
$before = New-Card '原版 单次失败触发移除' $original (Get-EvidenceLines $original 'PROBE transient|EVENT reattach|RESULT case=transient')
$endLine = (Select-String -LiteralPath (Join-Path $Results $changed) -SimpleMatch 'RESULT case=transient').LineNumber
$rows = Get-EvidenceLines $changed 'action=(keep streak=[12]|reset streak=2) threshold=3|RESULT case=transient' $endLine
$after = New-Card 'C 版 连续失败三次触发移除' $changed $rows
$scenario = 'oclocal   目标端点在线   人工驱动六轮   注入序列 FAIL、FAIL、OK、FAIL、FAIL、OK'
$finding = '原版在每组第一次失败时清除引用。C 版两次将连续失败数从 2 清零，六轮均保留前驱。'
Save-Panel 'transient.png' '前驱短暂失联与恢复' $scenario $finding $before $after

$original = 'original-crash-1.log'
$changed = 'c-crash-1.log'
$rows = Get-EvidenceLines $original 'EVENT crash|scheduled detector removed|RESULT case=crash|returned \[after-rejoin\]|RESULT case=rejoin'
$before = New-Card '原版 单次失败触发移除' $original $rows
$rows = Get-EvidenceLines $changed 'EVENT crash|ping=failed action=|RESULT case=crash|returned \[after-rejoin\]|RESULT case=rejoin'
$after = New-Card 'C 版 连续失败三次触发移除' $changed $rows
$scenario = 'oclocal 双节点   调度检查间隔 1 秒   判定结果取自第一轮   目标端点实际执行 crash()'
$finding = '两版都清除崩溃前驱。重新加入后，两版都查到新写入的 after-rejoin。'
Save-Panel 'crash-rejoin.png' '节点崩溃检测与重新加入' $scenario $finding $before $after
