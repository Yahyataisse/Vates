$ErrorActionPreference = "Stop"
Write-Host "Installing Vates (Vox Localis, Ratio Libera)..." -ForegroundColor Yellow

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python 3.10+ is required. Install it from https://python.org"
    exit 1
}

if (Get-Command pipx -ErrorAction SilentlyContinue) {
    pipx install "git+https://github.com/yahyataisse/vates.git#egg=vates[llamacpp]"
} else {
    python -m pip install --user "git+https://github.com/yahyataisse/vates.git#egg=vates[llamacpp]"
}

Write-Host "Vates installed! Run 'vates doctor' or 'vates' to launch." -ForegroundColor Green
