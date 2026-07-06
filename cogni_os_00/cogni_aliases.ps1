<#
PowerShell helper script with handy functions to work in the cogni_os_00 repo.

Save this file as cogni_aliases.ps1 in the repo root (C:\Users\david\Desktop\cogni_os_00).
Load into your current session with:
  . .\cogni_aliases.ps1

To load automatically at each PowerShell start, add this line to your profile (run once):
  Add-Content $PROFILE "`n. C:\Users\david\Desktop\cogni_os_00\cogni_aliases.ps1"

Usage examples:
  repo                 # cd to repo root
  gst                  # git status
  gpullmain            # update local main from origin
  gnew feature/name    # create+checkout new branch
  gpush                # git push current branch (sets upstream if missing)
  prCreate -Title "My PR" -BodyFile .\PR_BODY.md
#>

# --- Configuration ---
if (-not (Get-Variable -Name COGNI_REPO -Scope Global -ErrorAction SilentlyContinue)) {
  $global:COGNI_REPO = (Get-Location).Path
}

function Set-CogniRepo {
  param([Parameter(Mandatory=$true)] [string]$Path)
  if (-not (Test-Path $Path)) { Throw "Path not found: $Path" }
  $global:COGNI_REPO = (Resolve-Path $Path).Path
  Write-Host "COGNI_REPO set to $global:COGNI_REPO"
}

function repo { Set-Location $global:COGNI_REPO }

function gst {
  repo
  git status
}

function gbranch {
  repo
  # Try show-current; if unsupported fall back to rev-parse
  $out = & git branch --show-current 2>$null
  if ($LASTEXITCODE -ne 0 -or -not $out) {
    & git rev-parse --abbrev-ref HEAD
  } else {
    $out.Trim()
  }
}

function gba {
  repo
  git branch -a
}

function gfetch {
  repo
  git fetch origin
}

function gpullmain {
  repo
  git fetch origin
  if (& git rev-parse --verify origin/main 2>$null) {
    if (-not (& git rev-parse --verify main 2>$null)) {
      git checkout -b main origin/main
    } else {
      git checkout main
      git pull origin main
    }
  } else {
    Write-Host "origin/main not found. Did you fetch? (run gfetch)"
  }
}

function gco {
  param([string]$Branch)
  if (-not $Branch) { Write-Host "Usage: gco branch-name"; return }
  repo
  git checkout $Branch
}

function gnew {
  param([string]$Branch)
  if (-not $Branch) { Write-Host "Usage: gnew feature/name"; return }
  repo
  git checkout -b $Branch
}

function gpush {
  param([string]$Remote = "origin")
  repo
  $current = (& git rev-parse --abbrev-ref HEAD).Trim()
  if (-not $current) { Write-Host "No current branch found"; return }
  # Protect @{u} by passing it as a literal to git via &
  $upstream = & git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>$null
  if (-not $upstream) {
    Write-Host "No upstream; running: git push -u $Remote $current"
    git push -u $Remote $current
  } else {
    Write-Host "Upstream exists ($upstream); running: git push $Remote $current"
    git push $Remote $current
  }
}

function gaddcommit {
  param(
    [string]$Message = "update",
    [switch]$All
  )
  repo
  if ($All) { git add -A } else { git add . }
  git commit -m $Message
  gpush
}

function glog {
  param([int]$N = 20)
  repo
  # some git versions don't support --no-pager; call git normally
  & git log --oneline -n $N
}

function gdiff {
  param([string]$A = "origin/main", [string]$B = "")
  repo
  if ($B -ne "") { git diff --name-status $A..$B } else { git diff --name-status $A..HEAD }
}

function gmergeMain {
  repo
  $branch = (& git rev-parse --abbrev-ref HEAD).Trim()
  if ($branch -eq "main") { Write-Host "You are on main. Nothing to merge into." ; return }
  git fetch origin
  git merge origin/main --allow-unrelated-histories -m "Merge origin/main into $branch to establish common history"
  if ($LASTEXITCODE -ne 0) { Write-Host "Merge produced conflicts. Resolve, git add <files>, then git commit." }
}

function gstash {
  param([string]$Message = "wip")
  repo
  git stash push -m $Message
}

function gstashpop {
  repo
  git stash pop
}

function gcleanPreview {
  repo
  git clean -nfd
}

function gcleanDo {
  repo
  git clean -fd
}

function makevenv {
  param([string]$Name = ".venv")
  python -m venv $Name
  Write-Host "Created venv $Name. Activate with: .\$Name\Scripts\Activate.ps1"
}

function activatevenv {
  param([string]$Name = ".venv")
  $act = Join-Path $Name "Scripts\Activate.ps1"
  if (Test-Path $act) {
    . $act
  } else {
    Write-Host "Activate script not found at $act"
  }
}

function pytestRun {
  param([string]$Args = "-q")
  repo
  pytest $Args
}

function openCode {
  param([string]$Path = ".")
  repo
  if (Get-Command code -ErrorAction SilentlyContinue) {
    code $Path
  } else {
    Write-Host "VS Code 'code' not found in PATH. Open manually or install VS Code CLI."
  }
}

function prCreate {
  param(
    [Parameter(Mandatory=$true)][string]$Title,
    [Parameter(Mandatory=$true)][string]$BodyFile,
    [string]$Base = "main",
    [string]$Head    # optional: defaults to current branch
  )
  repo
  if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Write-Host "gh (GitHub CLI) not found. Install or use the web UI to create the PR."
    return
  }
  if (-not $Head) { $Head = (& git rev-parse --abbrev-ref HEAD).Trim() }
  if (-not (Test-Path $BodyFile)) { Write-Host "Body file not found: $BodyFile"; return }
  gh pr create --base $Base --head $Head --title $Title --body-file $BodyFile
}

function Show-CogniHelp {
  @"
Available functions (load with: . .\cogni_aliases.ps1 ; then Set-CogniRepo -Path <path>):

repo               : cd to repo root
Set-CogniRepo      : set repo root path
gst                : git status
gbranch            : show current branch
gba                : git branch -a
gfetch             : git fetch origin
gpullmain          : fetch + update local main
gco <branch>       : git checkout <branch>
gnew <branch>      : git checkout -b <branch>
gpush              : git push (sets upstream if missing)
gaddcommit -Message "msg" -All : add, commit, push
glog [-N]          : show recent commits
gdiff [A] [B]      : git diff name-status
gmergeMain         : merge origin/main into current branch
gstash [-Message]  : git stash push
gstashpop          : git stash pop
gcleanPreview      : git clean -nfd
gcleanDo           : git clean -fd
makevenv [name]    : create venv
activatevenv [name]: activate venv
pytestRun [args]   : run pytest
openCode [path]    : open in VS Code
prCreate -Title -BodyFile : create PR with gh
Show-CogniHelp      : show this help

To persist: add the dot-source line to your PowerShell profile:
  Add-Content $PROFILE "`n. C:\Users\david\Desktop\cogni_os_00\cogni_aliases.ps1"
"@ | Write-Host
}

# When the file is dot-sourced, show a short tip
Write-Host "cogni_aliases loaded. Repo root is: $global:COGNI_REPO"
Write-Host "Run Show-CogniHelp for available commands."
