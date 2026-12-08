# Optional Windows Prerequisite Installer for Local RTL-to-GDSII Execution
# Run in an elevated PowerShell prompt if you want to execute sweeps locally on Windows.

Write-Host "Installing Python 3, Git, and Docker Desktop via winget..." -ForegroundColor Cyan

winget install --id Python.Python.3.12 -e --source winget
winget install --id Git.Git -e --source winget
winget install --id Docker.DockerDesktop -e --source winget

Write-Host ""
Write-Host "Next steps:" -ForegroundColor Green
Write-Host "1. Restart your terminal (and enable WSL2 if prompted by Docker Desktop)."
Write-Host "2. Verify tools: python --version; git --version; docker --version"
Write-Host "3. Run unit tests: python -m unittest discover -s tests -v"
Write-Host "4. Run PPA sweep:  python scripts/run_sweep.py"
Write-Host "5. Build report:   python scripts/generate_report.py"
