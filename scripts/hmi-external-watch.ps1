# Beží na Windows počítači mimo Pi. Overí HMI na adrese, ktorú otvára prehliadač,
# a keď stránka neodpovie, cez SSH reštartuje len iot-dashboard.
# Pi vlastnú Tailscale adresu vidí lokálne, preto tento výpadok sám nespozná.

$Url = if ($env:HMI_URL) { $env:HMI_URL } else { "http://100.126.38.37:8000/" }
$Api = if ($env:HMI_API) { $env:HMI_API } else { "http://100.126.38.37:8000/api/latest" }
$SshTarget = if ($env:HMI_SSH) { $env:HMI_SSH } else { "pi@100.126.38.37" }
$StateDir = if ($env:HMI_WATCH_STATE) { $env:HMI_WATCH_STATE } else { Join-Path $env:LOCALAPPDATA "hmi-external-watch" }
$FailsBefore = if ($env:HMI_FAILS_BEFORE) { [int]$env:HMI_FAILS_BEFORE } else { 3 }
$CooldownSec = if ($env:HMI_RESTART_COOLDOWN_SEC) { [int]$env:HMI_RESTART_COOLDOWN_SEC } else { 600 }

New-Item -ItemType Directory -Force -Path $StateDir | Out-Null
$FailsFile = Join-Path $StateDir "fails"
$RestartFile = Join-Path $StateDir "last_restart"

function Read-Int([string]$Path) {
  if (Test-Path $Path) {
    $raw = Get-Content -Path $Path -ErrorAction SilentlyContinue
    $n = 0
    [void][int]::TryParse("$raw", [ref]$n)
    return $n
  }
  return 0
}

function Page-Ok {
  foreach ($item in @($Url, $Api)) {
    try {
      $response = Invoke-WebRequest -Uri $item -TimeoutSec 5 -UseBasicParsing
      if ($response.StatusCode -ne 200) { return $false }
    } catch {
      return $false
    }
  }
  return $true
}

function Write-Log([string]$Message) {
  Write-Output ("{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message)
}

$fails = Read-Int $FailsFile
$last = Read-Int $RestartFile
$now = [int][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()

if (Page-Ok) {
  if ($fails -gt 0) { Write-Log "stranka odpoveda, pocitadlo zlyhani vynulovane" }
  Set-Content -Path $FailsFile -Value "0"
  exit 0
}

$fails += 1
Set-Content -Path $FailsFile -Value "$fails"
Write-Log "stranka nedostupna ($fails/${FailsBefore}): $Url"

if ($fails -lt $FailsBefore) { exit 0 }
if ($last -gt 0 -and ($now - $last) -lt $CooldownSec) {
  Write-Log "restart dashboardu odlozeny, posledny bol pred $($now - $last) s"
  exit 0
}

Write-Log "restart iot-dashboard cez $SshTarget"
& ssh -o BatchMode=yes -o ConnectTimeout=8 $SshTarget "sudo systemctl restart iot-dashboard"
if ($LASTEXITCODE -eq 0) {
  Set-Content -Path $RestartFile -Value "$now"
  Set-Content -Path $FailsFile -Value "0"
  Write-Log "iot-dashboard restartovany"
  exit 0
}

Write-Log "restart iot-dashboard zlyhal"
exit 1
