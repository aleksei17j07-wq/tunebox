# Ставит Tunebox для текущего пользователя и добавляет ярлыки.
$ErrorActionPreference = "Stop"
$dir = $PSScriptRoot

function Find-Python {
    foreach ($candidate in @("py", "python", "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe")) {
        if (Get-Command $candidate -ErrorAction SilentlyContinue) {
            # заглушка python из Microsoft Store проверку не пройдёт
            & $candidate -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>$null
            if ($LASTEXITCODE -eq 0) { return $candidate }
        }
    }
}

$python = Find-Python
if (-not $python) {
    Write-Host "Устанавливаю Python..."
    winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements
    $python = Find-Python
    if (-not $python) { throw "Поставьте Python 3.12 с python.org и запустите install.bat ещё раз" }
}

Write-Host "Устанавливаю Tunebox, это займёт пару минут..."
& $python -m venv "$dir\.venv"
& "$dir\.venv\Scripts\python.exe" -m pip install -q -e "$dir"
if ($LASTEXITCODE -ne 0) { throw "Не удалось установить зависимости" }

$shell = New-Object -ComObject WScript.Shell
foreach ($folder in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
    $link = $shell.CreateShortcut("$folder\Tunebox.lnk")
    $link.TargetPath = "$dir\.venv\Scripts\pythonw.exe"
    $link.Arguments = "-m tunebox.server --open"
    $link.WorkingDirectory = $dir
    $link.Save()
}
Write-Host "Готово. Ярлык Tunebox на рабочем столе."
