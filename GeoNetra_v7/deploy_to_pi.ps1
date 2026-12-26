<#
    Copy the ground station to the Raspberry Pi 4 and install it.
    Run this in PowerShell ON YOUR WINDOWS PC, from the geonetra_v7 folder.

        cd C:\Users\KIIT\Downloads\geonetra_v7
        .\deploy_to_pi.ps1 -PiHost 192.168.1.10

    If Windows blocks the script, allow it for this session only:
        Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

    Needs the OpenSSH client, which Windows 10/11 has by default. Check with
    "ssh -V". If it is missing:
        Settings > System > Optional features > Add > OpenSSH Client
#>

param(
    [string]$PiHost = "raspberrypi.local",
    [string]$PiUser = "pi"
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

if (-not (Test-Path "$here\groundstation\gs_server.py")) {
    Write-Error "Run this from inside the geonetra_v7 folder."
}

$target = "$PiUser@$PiHost"
Write-Host "==> $target" -ForegroundColor Cyan

Write-Host "==> checking the Pi answers"
ssh -o ConnectTimeout=10 $target "echo connected; uname -m"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Could not reach $target. Is SSH enabled on the Pi, and is that the right address?"
}

ssh $target "mkdir -p ~/geonetra"

Write-Host "==> copying files"
scp `
    "$here\groundstation\gs_server.py" `
    "$here\groundstation\dashboard.html" `
    "$here\groundstation\formation.py" `
    "$here\groundstation\recovery.py" `
    "$here\groundstation\quality.py" `
    "$here\install_on_pi.sh" `
    "${target}:~/geonetra/"
if ($LASTEXITCODE -ne 0) { Write-Error "scp failed." }

# Windows editors turn LF into CRLF, and bash refuses a script with CR at the
# end of its shebang ("bad interpreter: /usr/bin/env bash^M"). Strip them on
# the Pi so it does not matter what touched the file here.
Write-Host "==> installing (first run takes a minute)"
ssh $target "sed -i 's/\r$//' ~/geonetra/install_on_pi.sh && chmod +x ~/geonetra/install_on_pi.sh && ~/geonetra/install_on_pi.sh"
if ($LASTEXITCODE -ne 0) { Write-Error "Install failed on the Pi." }

Write-Host ""
Write-Host "Done." -ForegroundColor Green
Write-Host "  ssh $target"
Write-Host "  cd geonetra && ./run.sh"
Write-Host ""
Write-Host "Then open  http://${PiHost}:8000/"
