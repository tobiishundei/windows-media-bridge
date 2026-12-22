# SPDX-License-Identifier: MIT
# Read only; called by the WSL helper using Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$managerType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]
$mediaType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType=WindowsRuntime]
[Windows.Media.Control.GlobalSystemMediaTransportControlsSession, Windows.Media.Control, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionPlaybackInfo, Windows.Media.Control, ContentType=WindowsRuntime] | Out-Null

$asTaskMethod = [System.WindowsRuntimeSystemExtensions].GetMethods() |
    Where-Object {
        $_.Name -eq 'AsTask' -and
        $_.IsGenericMethod -and
        $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    } | Select-Object -First 1

function Wait-WinRTResult($Operation, [Type]$ResultType) {
    $m = $asTaskMethod.MakeGenericMethod($ResultType)
    $t = $m.Invoke($null, @($Operation))
    if (-not $t.Wait(5000)) { throw 'WinRT operation timed out.' }
    return $t.Result
}

function Get-Artwork($Reference) {
    $stream = $null
    $managed = $null
    $memory = $null

    try {
        $streamType = [Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType=WindowsRuntime]
        $stream = Wait-WinRTResult ($Reference.OpenReadAsync()) $streamType
        if ($null -eq $stream) {
            throw 'Artwork stream is null.'
        }

        # PowerShell 5.1 cannot reliably bind the projected WinRT interface.
        $asStream = [System.IO.WindowsRuntimeStreamExtensions].GetMethods() |
            Where-Object {
                $_.Name -eq 'AsStream' -and
                $_.GetParameters().Count -eq 1
            } |
            Select-Object -First 1
        if ($null -eq $asStream) {
            throw 'AsStream method not found.'
        }
        $managed = $asStream.Invoke($null, [object[]]@($stream))

        $memory = New-Object System.IO.MemoryStream
        $buffer = New-Object byte[] 65536
        while (($count = $managed.Read($buffer, 0, $buffer.Length)) -gt 0) {
            if (($memory.Length + $count) -gt 4194304) {
                throw 'Artwork exceeds 4 MiB.'
            }
            $memory.Write($buffer, 0, $count)
        }
        if ($memory.Length -eq 0) {
            throw 'Artwork stream is empty.'
        }
        return [Convert]::ToBase64String($memory.ToArray())
    }
    finally {
        if ($null -ne $memory) { try { $memory.Dispose() } catch {} }
        if ($null -ne $managed) { try { $managed.Dispose() } catch {} }
        if ($null -ne $stream) { try { $stream.Dispose() } catch {} }
    }
}

$manager = Wait-WinRTResult ($managerType::RequestAsync()) $managerType
$lastKey = ''
$artSent = $false
$nextArtAttempt = [datetime]::MinValue

while ($true) {
    $record = [ordered]@{ app=''; status='Stopped'; title=''; artist=''; album='' }
    try {
        $session = $manager.GetCurrentSession()
        if ($null -ne $session) {
            $record.app = [string]$session.SourceAppUserModelId
            $record.status = [string]$session.GetPlaybackInfo().PlaybackStatus
            $media = Wait-WinRTResult ($session.TryGetMediaPropertiesAsync()) $mediaType
            $record.title = [string]$media.Title
            $record.artist = [string]$media.Artist
            $record.album = [string]$media.AlbumTitle
            $key = ConvertTo-Json -Compress -InputObject @($record.app, $record.title, $record.artist, $record.album)
            if ($key -ne $lastKey) {
                $lastKey = $key
                $artSent = $false
                $nextArtAttempt = [datetime]::MinValue
            }
            if ((-not $artSent) -and ($null -ne $media.Thumbnail) -and ([datetime]::UtcNow -ge $nextArtAttempt)) {
                $nextArtAttempt = [datetime]::UtcNow.AddSeconds(5)
                try {
                    $art = Get-Artwork $media.Thumbnail
                    if ($art) {
                        $record['artwork'] = $art
                        $artSent = $true
                    }
                }
                catch {
                    $record['art_error'] = $_.Exception.GetBaseException().Message
                }
            }
        }
        else {
            $lastKey = ''
            $artSent = $false
        }
    }
    catch {
        $record.status = 'Stopped'
        $record.title = ''
        $record.artist = ''
        $record.album = ''
        $record['error'] = $_.Exception.GetBaseException().Message
        $lastKey = ''
        $artSent = $false
    }
    try {
        [Console]::WriteLine((ConvertTo-Json -Compress -InputObject $record))
        [Console]::Out.Flush()
    }
    catch { break }
    Start-Sleep -Milliseconds 750
}
