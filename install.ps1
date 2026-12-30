# Installs or updates LMD on Windows. Paste into PowerShell:
#   irm https://raw.githubusercontent.com/abhinavagarwal31/LMD/main/install.ps1 | iex
#
# Uses only basic cmdlets, because stricter Windows security settings block the rest.
# The test runs set LMD_BRANCH, LMD_YES (don't ask) and LMD_NO_START.
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'  # the progress bar makes downloads very slow
    $branch = if ($env:LMD_BRANCH) { $env:LMD_BRANCH } else { 'main' }
    $folder = "$env:LOCALAPPDATA\LMD"
    $zip = "$env:TEMP\lmd-install.zip"

    Write-Host 'Downloading LMD...'
    Invoke-WebRequest -UseBasicParsing "https://github.com/abhinavagarwal31/LMD/archive/refs/heads/$branch.zip" -OutFile $zip
    New-Item -ItemType Directory -Force $folder | Out-Null
    foreach ($old in "$folder\lmd", "$folder\assets") {  # an update may have dropped files
        if (Test-Path $old) { Remove-Item -Recurse -Force $old }
    }
    & "$env:SystemRoot\System32\tar.exe" -xf $zip -C $folder --strip-components 1
    if ($LASTEXITCODE -ne 0) { throw 'LMD could not be unpacked.' }
    Remove-Item $zip

    $options = @('--setup-only', '--shortcuts')
    if ($env:LMD_YES) { $options += '--yes' }
    # Called directly, its output could be piped through PowerShell, which would
    # hide progress bars and questions. This way it writes to the window itself.
    $setup = Start-Process "$folder\LMD.bat" -ArgumentList $options -NoNewWindow -Wait -PassThru
    if ($setup.ExitCode -ne 0) { throw 'LMD could not be set up. The reason is above.' }

    Write-Host ''
    Write-Host 'LMD is installed. Open it from the LMD icon on your desktop or in the Start menu.'
    if (-not $env:LMD_NO_START) {
        Start-Process "$folder\venv\Scripts\pythonw.exe" -ArgumentList 'launch.py', '--background' -WorkingDirectory $folder
    }
}
