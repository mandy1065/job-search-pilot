# Job Search Pilot: one-time setup for Windows.
# Run from the job-search-pilot folder:  powershell -ExecutionPolicy Bypass -File setup.ps1

$ErrorActionPreference = "Stop"

function Step($text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan }
function Ok($text)   { Write-Host "    OK: $text" -ForegroundColor Green }
function Fail($text) { Write-Host "    STOP: $text" -ForegroundColor Red; exit 1 }

Step "Checking Python"
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { Fail "Python not found. Install Python 3.9+ from https://www.python.org/downloads/ (tick 'Add to PATH'), then run this again." }
Ok (python --version)

Step "Checking Node.js"
$npm = Get-Command npm -ErrorAction SilentlyContinue
if (-not $npm) { Fail "Node.js not found. Install the LTS version from https://nodejs.org, then run this again." }
Ok "npm $(npm --version)"

Step "Installing the Monid command-line tool"
npm install -g @monid-ai/cli@latest | Out-Null
$monid = Get-Command monid -ErrorAction SilentlyContinue
if (-not $monid) { Fail "Monid did not install. Close this window, open a new one, and run setup again." }
Ok "Monid installed"

Step "Connecting your Monid key"
$whoami = & monid whoami 2>&1
if ($LASTEXITCODE -eq 0) {
    Ok "Monid key already works"
} else {
    Write-Host "    Get a key at https://app.monid.ai/access/api-keys (sign up at https://monid.ai if needed)."
    $secure = Read-Host "    Paste your key (it will not show on screen)" -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    $key = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    if (-not $key) { Fail "No key entered." }
    & monid keys add -k $key -l main2 | Out-Null
    Remove-Variable key
    & monid keys activate -l main2 | Out-Null
    & monid whoami 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "The key was not accepted. Create a new key at https://app.monid.ai/access/api-keys and run setup again." }
    Ok "Monid key saved"
}

Step "Creating your settings folder"
$env:MONID_BIN = $monid.Source
python pilot.py init
$cfg = Join-Path $env:USERPROFILE "pilot-home\config.json"
Ok "Settings file: $cfg"

Step "Done"
Write-Host ""
Write-Host "Next, open the settings file, fill in your roles, places, skills and details under 'me', then run:" -ForegroundColor Yellow
Write-Host "    python pilot.py search" -ForegroundColor White
Write-Host "    python pilot.py board" -ForegroundColor White
Write-Host ""
Write-Host "Your key stays on this computer. Nothing is sent or submitted for you." -ForegroundColor Green
