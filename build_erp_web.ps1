$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$configPath = Join-Path $PSScriptRoot 'dist\ESTADIA-ERP-WEB\.env'
$savedConfig = if (Test-Path -LiteralPath $configPath) { [System.IO.File]::ReadAllBytes($configPath) } else { $null }
try {
    & .\.venv-build\Scripts\python.exe -m PyInstaller --noconfirm estadia-erp-web.spec
    if ($LASTEXITCODE -ne 0) { throw 'Falha na compilação.' }
} finally {
    if ($null -ne $savedConfig) {
        [System.IO.Directory]::CreateDirectory((Split-Path $configPath)) | Out-Null
        [System.IO.File]::WriteAllBytes($configPath, $savedConfig)
    }
}
Copy-Item .env.example dist\ESTADIA-ERP-WEB\.env.example
Copy-Item README.md dist\ESTADIA-ERP-WEB\LEIA-ME.md
& .\.venv-build\Scripts\python.exe package_erp_web.py
if ($LASTEXITCODE -ne 0) { throw 'Falha no empacotamento.' }
