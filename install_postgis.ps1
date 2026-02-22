$ErrorActionPreference = 'Continue'
$bundleDir = 'C:\Users\James\AppData\Local\Temp\postgis-bundle\postgis-bundle-pg17-3.6.1x64'
$pgDir = 'C:\Program Files\PostgreSQL\17'
$log = 'C:\Users\James\AppData\Local\Temp\postgis-install-log.txt'

"Starting install at $(Get-Date)" | Out-File $log

try {
    # Stop the service first so DLLs are not locked
    Stop-Service postgresql-x64-17 -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 3
    "Stopped PG service" | Out-File $log -Append

    # Copy all bundle subdirectories
    $dirs = @('bin','lib')
    foreach ($d in $dirs) {
        $src = "$bundleDir\$d"
        $dst = "$pgDir\$d"
        Get-ChildItem "$src\*" -File | ForEach-Object {
            Copy-Item $_.FullName $dst -Force
        }
        "Copied $d files" | Out-File $log -Append
    }

    # Share extension
    Get-ChildItem "$bundleDir\share\extension\*" -File | ForEach-Object {
        Copy-Item $_.FullName "$pgDir\share\extension" -Force
    }
    "Copied extension files" | Out-File $log -Append

    # Share contrib
    if (Test-Path "$bundleDir\share\contrib") {
        if (-not (Test-Path "$pgDir\share\contrib")) { New-Item -ItemType Directory "$pgDir\share\contrib" -Force | Out-Null }
        Copy-Item "$bundleDir\share\contrib\*" "$pgDir\share\contrib" -Force -Recurse
        "Copied contrib files" | Out-File $log -Append
    }

    # GDAL data
    if (-not (Test-Path "$pgDir\gdal-data")) { New-Item -ItemType Directory "$pgDir\gdal-data" -Force | Out-Null }
    Copy-Item "$bundleDir\gdal-data\*" "$pgDir\gdal-data" -Force -Recurse
    "Copied gdal-data" | Out-File $log -Append

    # Set env vars
    [System.Environment]::SetEnvironmentVariable("GDAL_DATA", "$pgDir\gdal-data", "Machine")
    [System.Environment]::SetEnvironmentVariable("PROJ_LIB", "$pgDir\share\contrib\postgis-3.6\proj", "Machine")
    "Set env vars" | Out-File $log -Append

    # Restart PG
    Start-Service postgresql-x64-17
    Start-Sleep -Seconds 3
    "Restarted PG service" | Out-File $log -Append

    "SUCCESS" | Out-File $log -Append
} catch {
    "ERROR: $_" | Out-File $log -Append
}
