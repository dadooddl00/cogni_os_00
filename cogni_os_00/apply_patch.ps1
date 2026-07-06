<#
Apply patch files to the actual imported cogni_os_00 package directory,
backup existing files, then run security tests.

Usage:
  1) Save this file as apply_patch.ps1 at the root of your repo clone.
  2) Open PowerShell in that directory.
  3) Run:
     powershell -ExecutionPolicy Bypass -File .\apply_patch.ps1

The script will ask for confirmation before copying.
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Write-Header($msg) {
    Write-Host "=== $msg ===" -ForegroundColor Cyan
}

try {
    Write-Header "Detecting Python package path for 'cogni_os_00'"

    $pyCmd = 'import cogni_os_00, os; print(os.path.dirname(cogni_os_00.__file__))'
    $destRaw = & python -c $pyCmd 2>&1
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($destRaw)) {
        Write-Host "Failed to detect cogni_os_00 package path. Python output:" -ForegroundColor Red
        Write-Host $destRaw
        throw "Cannot continue without the package path. Ensure python is in PATH and 'import cogni_os_00' works."
    }
    $DEST = $destRaw.Trim()
    Write-Host "Detected package directory:" -ForegroundColor Green
    Write-Host $DEST

    # Find source files created earlier (search in current repo tree)
    Write-Header "Searching for source files to copy (pdf_worker.py, ingest.py, store.py)"
    $cwd = (Get-Location).Path
    $found = @{}

    $filesToFind = @{
        "pdf_worker.py" = $null
        "ingest.py" = $null
        "store.py" = $null
        "tests/test_ingest_security.py" = $null
        ".github/workflows/ci.yml" = $null
    }

    foreach ($name in $filesToFind.Keys) {
        if ($name -like "tests/*") {
            $filter = ($name -split '/')[1]
        } elseif ($name -like ".github/*") {
            $filter = ($name -split '/')[2]
        } else {
            $filter = $name
        }
        $match = Get-ChildItem -Path $cwd -Recurse -File -Filter $filter -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($match) {
            $filesToFind[$name] = $match.FullName
            Write-Host ("Found {0} -> {1}" -f $name, $match.FullName) -ForegroundColor Yellow
        } else {
            Write-Host ("Not found: {0}" -f $name) -ForegroundColor DarkYellow
        }
    }

    # Ensure mandatory files exist
    foreach ($mandatory in @("pdf_worker.py","ingest.py","store.py")) {
        if (-not $filesToFind[$mandatory]) {
            throw "Required source file '$mandatory' not found in repo tree. Ensure you've created it before running this script."
        }
    }

    Write-Host ""
    Write-Host "Destination package directory: $DEST"
    Write-Host ""
    $confirm = Read-Host "Proceed to copy files into $DEST ? (Y/N)"
    if ($confirm.ToUpper() -ne 'Y') {
        Write-Host "Aborting." -ForegroundColor Yellow
        exit 1
    }

    # Backup existing files and copy
    $timestamp = (Get-Date).ToString("yyyyMMdd-HHmmss")
    $toCopy = @(
        @{ src = $filesToFind["pdf_worker.py"]; dest = Join-Path $DEST "pdf_worker.py" },
        @{ src = $filesToFind["ingest.py"]; dest = Join-Path $DEST "ingest.py" },
        @{ src = $filesToFind["store.py"]; dest = Join-Path $DEST "store.py" }
    )

    foreach ($entry in $toCopy) {
        $src = $entry.src
        $dest = $entry.dest
        if (Test-Path $dest) {
            $bak = "$dest.bak_$timestamp"
            Write-Host "Backing up existing $dest -> $bak" -ForegroundColor Cyan
            Copy-Item -Path $dest -Destination $bak -Force
        }
        Write-Host "Copying $src -> $dest" -ForegroundColor Green
        Copy-Item -Path $src -Destination $dest -Force
    }

    # Optional: copy test and workflow if found
    if ($filesToFind["tests/test_ingest_security.py"]) {
        $testsDest = Join-Path $cwd "tests\test_ingest_security.py"
        Write-Host "Copying test -> $testsDest" -ForegroundColor Green
        Copy-Item -Path $filesToFind["tests/test_ingest_security.py"] -Destination $testsDest -Force
    }
    if ($filesToFind[".github/workflows/ci.yml"]) {
        $workflowsDir = Join-Path $cwd ".github\workflows"
        if (-not (Test-Path $workflowsDir)) { New-Item -ItemType Directory -Path $workflowsDir -Force | Out-Null }
        $ciDest = Join-Path $workflowsDir "ci.yml"
        Write-Host "Copying workflow -> $ciDest" -ForegroundColor Green
        Copy-Item -Path $filesToFind[".github/workflows/ci.yml"] -Destination $ciDest -Force
    }

    Write-Header "Files copied. Listing destination files"
    Get-ChildItem -Path $DEST | Where-Object Name -Match 'pdf_worker|ingest|store' | Select-Object FullName, LastWriteTime

    # Run the targeted tests
    Write-Header "Running security tests: tests/test_ingest_security.py"
    # use python -m pytest for best portability
    $pytestCmd = "python -m pytest tests/test_ingest_security.py -q"
    Write-Host "Executing: $pytestCmd" -ForegroundColor Cyan
    & python -m pytest tests/test_ingest_security.py -q
    $rc = $LASTEXITCODE

    if ($rc -eq 0) {
        Write-Host "Security tests passed." -ForegroundColor Green
    } else {
        Write-Host "Some tests failed (exit code $rc). See output above." -ForegroundColor Red
    }

    exit $rc

} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    if ($_.Exception.InnerException) {
        Write-Host "INNER: $($_.Exception.InnerException.Message)" -ForegroundColor Red
    }
    exit 2
}