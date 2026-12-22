$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms

$SourceRoot = 'C:\Users\Nagaraju Gamidi\OneDrive\Desktop\Monthly_Audit'
$ArchiveRoot = 'D:\Personal_Softwares\finance-tracker\historic_data'
$PreviewOnly = $false

function Show-Notice {
    param([string]$Message)

    [void][System.Windows.Forms.MessageBox]::Show(
        $Message,
        'Previous-year archive',
        [System.Windows.Forms.MessageBoxButtons]::OK,
        [System.Windows.Forms.MessageBoxIcon]::Information
    )
}

try {
    if (-not (Test-Path -LiteralPath $SourceRoot -PathType Container)) {
        throw "Source folder not found: $SourceRoot"
    }

    $CurrentYear = (Get-Date).Year
    $YearFolders = @(
        Get-ChildItem -LiteralPath $SourceRoot -Directory -Force |
            Where-Object { $_.Name -match '^\d{4}$' -and [int]$_.Name -lt $CurrentYear }
    )

    $Report = @(
        foreach ($Folder in $YearFolders) {
            $Files = @(Get-ChildItem -LiteralPath $Folder.FullName -File -Recurse -Force)
            $Bytes = ($Files | Measure-Object -Property Length -Sum).Sum
            if ($null -eq $Bytes) { $Bytes = 0 }

            [pscustomobject]@{
                Year      = $Folder.Name
                FileCount = $Files.Count
                GiB       = [math]::Round($Bytes / 1GB, 3)
                Folder    = $Folder
                Bytes     = [long]$Bytes
            }
        }
    )

    Write-Host "Current year: $CurrentYear"
    Write-Host "Source: $SourceRoot"
    Write-Host "Archive destination: $ArchiveRoot"
    $Report | Select-Object Year, FileCount, GiB | Format-Table -AutoSize

    $TotalBytes = [long](($Report | Measure-Object -Property Bytes -Sum).Sum)
    Write-Host "Combined previous-year size: $([math]::Round($TotalBytes / 1GB, 3)) GiB"

    $FoldersToArchive = @($Report | Where-Object { $_.FileCount -gt 0 })
    if ($FoldersToArchive.Count -eq 0) {
        Show-Notice 'No files were found in previous-year folders. Nothing was changed.'
        return
    }

    if ($PreviewOnly) {
        Show-Notice 'Preview complete. No archives were created and nothing was deleted. Set $PreviewOnly = $false to enable archiving.'
        return
    }

    $SourceFull = [IO.Path]::GetFullPath($SourceRoot).TrimEnd([char]'\')
    $DestinationFull = [IO.Path]::GetFullPath($ArchiveRoot).TrimEnd([char]'\')

    if ($DestinationFull -eq $SourceFull -or
        $DestinationFull.StartsWith($SourceFull + '\', [StringComparison]::OrdinalIgnoreCase) -or
        $SourceFull.StartsWith($DestinationFull + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Archive destination must be separate from the source folder.'
    }

    foreach ($OneDriveRoot in @($env:OneDrive, $env:OneDriveCommercial, $env:OneDriveConsumer)) {
        if ($OneDriveRoot) {
            $OneDriveFull = [IO.Path]::GetFullPath($OneDriveRoot).TrimEnd([char]'\')
            if ($DestinationFull -eq $OneDriveFull -or
                $DestinationFull.StartsWith($OneDriveFull + '\', [StringComparison]::OrdinalIgnoreCase)) {
                throw 'Archive destination is inside OneDrive. Choose a destination outside OneDrive.'
            }
        }
    }

    $Proceed = Read-Host 'Type ARCHIVE to create and verify one ZIP containing all previous-year folders (any letter case)'
    if ($Proceed -ine 'ARCHIVE') {
        Show-Notice 'Cancelled. No archives were created and the originals were kept.'
        return
    }

    if (-not (Test-Path -LiteralPath $ArchiveRoot -PathType Container)) {
        $null = New-Item -ItemType Directory -Path $ArchiveRoot -Force
    }

    $Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $ZipPath = Join-Path $ArchiveRoot "PreviousYears_$Stamp.zip"
    $VerifyFolder = Join-Path $env:TEMP "VerifyPreviousYears_$Stamp"
    $Manifest = @{}
    $ArchivePaths = @($FoldersToArchive | ForEach-Object { $_.Folder.FullName })

    foreach ($Entry in $FoldersToArchive) {
        $SourceFiles = @(Get-ChildItem -LiteralPath $Entry.Folder.FullName -File -Recurse -Force)
        foreach ($File in $SourceFiles) {
            $RelativePath = $File.FullName.Substring($Entry.Folder.FullName.Length).TrimStart([char]'\')
            $ArchiveEntryPath = Join-Path $Entry.Folder.Name $RelativePath
            $Manifest[$ArchiveEntryPath] = (Get-FileHash -LiteralPath $File.FullName -Algorithm SHA256).Hash
        }
    }

    try {
        Compress-Archive -Path $ArchivePaths -DestinationPath $ZipPath -CompressionLevel Optimal
        Expand-Archive -LiteralPath $ZipPath -DestinationPath $VerifyFolder

        $VerifyRoot = (Get-Item -LiteralPath $VerifyFolder).FullName.TrimEnd([char]'\') + '\'
        $RestoredFiles = @(Get-ChildItem -LiteralPath $VerifyFolder -File -Recurse -Force)
        if ($RestoredFiles.Count -ne $Manifest.Count) {
            throw 'File-count verification failed for the combined archive.'
        }

        foreach ($File in $RestoredFiles) {
            $RestoredPath = (Get-Item -LiteralPath $File.FullName).FullName
            $RelativePath = $RestoredPath.Substring($VerifyRoot.Length)
            if (-not $Manifest.ContainsKey($RelativePath)) {
                throw "Unexpected file in archive: $RelativePath"
            }

            $RestoredHash = (Get-FileHash -LiteralPath $File.FullName -Algorithm SHA256).Hash
            if ($RestoredHash -ne $Manifest[$RelativePath]) {
                throw "File verification failed: $RelativePath"
            }
        }

        foreach ($Entry in $FoldersToArchive) {
            $CurrentSourceFiles = @(Get-ChildItem -LiteralPath $Entry.Folder.FullName -File -Recurse -Force)
            foreach ($File in $CurrentSourceFiles) {
                $RelativePath = $File.FullName.Substring($Entry.Folder.FullName.Length).TrimStart([char]'\')
                $ArchiveEntryPath = Join-Path $Entry.Folder.Name $RelativePath
                if (-not $Manifest.ContainsKey($ArchiveEntryPath) -or
                    (Get-FileHash -LiteralPath $File.FullName -Algorithm SHA256).Hash -ne $Manifest[$ArchiveEntryPath]) {
                    throw "Source changed while archiving: $($File.FullName)"
                }
            }
        }

        Write-Host "Verified archive: $ZipPath" -ForegroundColor Green
    }
    finally {
        if (Test-Path -LiteralPath $VerifyFolder) {
            Remove-Item -LiteralPath $VerifyFolder -Recurse -Force
        }
    }

    $Delete = Read-Host 'Archive verified. Type DELETE to remove the original year folders (any letter case)'
    if ($Delete -ine 'DELETE') {
        Show-Notice 'Archives were kept, and the original folders were not deleted.'
        return
    }

    foreach ($Entry in $FoldersToArchive) {
        Remove-Item -LiteralPath $Entry.Folder.FullName -Recurse -Force
    }

    Show-Notice "Archiving is complete. One ZIP was saved to $ZipPath. Check OneDrive Recycle Bin if you need the quota released sooner."
}
catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    [void][System.Windows.Forms.MessageBox]::Show(
        $_.Exception.Message,
        'Archive error',
        [System.Windows.Forms.MessageBoxButtons]::OK,
        [System.Windows.Forms.MessageBoxIcon]::Error
    )
}
finally {
    Read-Host 'Press Enter to close this window'
}
