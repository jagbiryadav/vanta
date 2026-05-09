$ErrorActionPreference = "Stop"

$InstallRoot = if ($env:VANTA_INSTALL_ROOT) { $env:VANTA_INSTALL_ROOT } else { Join-Path $env:LOCALAPPDATA "Vanta" }
$BinRoot = Join-Path $InstallRoot "bin"

Write-Host "[vanta] uninstalling from $InstallRoot"

if ($env:VANTA_SKIP_PATH_UPDATE -ne "1") {
    $CurrentPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if ($CurrentPath) {
        $UpdatedPath = (($CurrentPath -split ";") | Where-Object { $_ -and ($_ -ne $BinRoot) }) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $UpdatedPath, "User")
    }
}

if (Test-Path $InstallRoot) {
    Remove-Item $InstallRoot -Recurse -Force
}

Write-Host "[vanta] uninstalled"
