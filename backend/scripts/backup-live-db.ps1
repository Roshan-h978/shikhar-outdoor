<#
  Back up the live shop database (Neon) into your own PostgreSQL.
  (A daily encrypted backup also runs on GitHub: .github/workflows/backup.yml.)

  First time only (asks for your PostgreSQL 'postgres' password):
        powershell -ExecutionPolicy Bypass -File scripts\backup-live-db.ps1 -Setup

  Each backup:
  1. On console.neon.tech open project "shikhar", click Connect, turn OFF "Connection pooling",
     and copy the connection string.
  2. Run, from the backend folder:
        powershell -ExecutionPolicy Bypass -File scripts\backup-live-db.ps1

  What it does:
    - Saves a full copy to backend\backups\live-<date>.dump (products, orders, accounts,
      photos, audit log). The 10 newest copies are kept. The folder is never committed.
    - Restores that copy into the local database "shikhar_live_backup", next to your
      development database, which it never touches.
  The database address is read from the clipboard, never printed, and the clipboard is
  cleared afterwards.

  Restore a copy into a database later:
    pg_restore --clean --if-exists --no-owner --no-privileges --dbname=<url> backups\live-<date>.dump
#>
param(
  [switch]$Setup,                       # one time: create the backup database (asks for the postgres password)
  [string]$SourceEnvVar = "",           # testing only: read the source address from this environment variable
  [string]$BackupDbName = "shikhar_live_backup"
)
$ErrorActionPreference = "Stop"
$backend = Split-Path -Parent $PSScriptRoot

# ---- PostgreSQL tools (the newest version installed) ----
$bin = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\pg_dump.exe" -ErrorAction SilentlyContinue |
  Sort-Object { [int]$_.Directory.Parent.Name } -Descending | Select-Object -First 1
if (-not $bin) { throw "PostgreSQL tools not found. Install PostgreSQL 18 from postgresql.org." }
$pgDump = $bin.FullName
$pgRestore = Join-Path $bin.DirectoryName "pg_restore.exe"
$psql = Join-Path $bin.DirectoryName "psql.exe"

# ---- one-time setup: the backup database, owned by the shop's local database user ----
if ($Setup) {
  $envLine = Get-Content (Join-Path $backend ".env") | Where-Object { $_ -match '^\s*DATABASE_URL\s*=' } | Select-Object -First 1
  $owner = if ($envLine -match '://([^:@/]+)') { $Matches[1] } else { throw "backend\.env has no DATABASE_URL." }
  Write-Host "Creating the local database '$BackupDbName' for user '$owner'." -ForegroundColor Cyan
  Write-Host "Type the password of your PostgreSQL 'postgres' user when asked (it's the one you chose when installing PostgreSQL)."
  & $psql -U postgres -h 127.0.0.1 -d postgres -c "CREATE DATABASE $BackupDbName OWNER $owner"
  if ($LASTEXITCODE -ne 0) { throw "Couldn't create it. If it already exists, you're done." }
  Write-Host "Done. Now copy the Neon connection string (pooling off) and run this script without -Setup." -ForegroundColor Green
  return
}

# ---- live database address ----
if ($SourceEnvVar) { $live = [Environment]::GetEnvironmentVariable($SourceEnvVar) }
else { $live = "$(Get-Clipboard -Raw)".Trim() }
if ($live -notmatch '^postgres(ql)?://') {
  throw "Copy the Neon connection string (console.neon.tech > shikhar > Connect, pooling off) first, then run this again."
}
if (-not $SourceEnvVar) { Set-Clipboard -Value " " }  # don't leave the address on the clipboard
# Render's internal address only works inside Render; add the public domain.
$live = [regex]::Replace($live, '@(dpg-[a-z0-9]+-a)(?=[:/])', '@$1.oregon-postgres.render.com')
if ($live -match 'render\.com' -and $live -notmatch 'sslmode=') { $live += $(if ($live.Contains('?')) { '&' } else { '?' }) + 'sslmode=require' }

# ---- local PostgreSQL (from backend\.env) ----
$envLine = Get-Content (Join-Path $backend ".env") | Where-Object { $_ -match '^\s*DATABASE_URL\s*=' } | Select-Object -First 1
$local = ($envLine -replace '^\s*DATABASE_URL\s*=\s*', '').Trim()
if ($local -notmatch '^postgres(ql)?://[^/]+/') { throw "backend\.env has no local PostgreSQL DATABASE_URL." }
if ($local -match 'render\.com|neon\.tech') { throw "backend\.env points at the live database, not your own PostgreSQL. Refusing to overwrite it." }
$server = $local -replace '/[^/?]+(\?.*)?$', ''
$backupUrl = "$server/$BackupDbName"
$adminUrl = "$server/postgres"

# ---- 1. full copy of the live database ----
$dir = Join-Path $backend "backups"
New-Item -ItemType Directory -Force $dir | Out-Null
$file = Join-Path $dir ("live-{0}.dump" -f (Get-Date -Format "yyyyMMdd-HHmm"))
Write-Host "Copying the live database..." -ForegroundColor Cyan
& $pgDump --format=custom --no-owner --no-privileges --file=$file --dbname=$live
if ($LASTEXITCODE -ne 0) { Remove-Item $file -ErrorAction SilentlyContinue; throw "pg_dump failed. Check the address you copied and your internet connection." }
"{0:N1} MB saved to {1}" -f ((Get-Item $file).Length / 1MB), $file | Write-Host

# ---- 2. restore it into its own local database ----
$exists = & $psql --dbname=$adminUrl -tAc "SELECT 1 FROM pg_database WHERE datname = '$BackupDbName'"
if ("$exists".Trim() -ne "1") {
  & $psql --dbname=$adminUrl -q -c "CREATE DATABASE $BackupDbName" 2>$null | Out-Null
  if ($LASTEXITCODE -ne 0) {
    Write-Host "The copy is saved in $file." -ForegroundColor Yellow
    throw "Your local database user can't create '$BackupDbName'. Run this once, then run the backup again:`n  powershell -ExecutionPolicy Bypass -File scripts\backup-live-db.ps1 -Setup"
  }
}
Write-Host "Restoring into the local database '$BackupDbName'..." -ForegroundColor Cyan
& $pgRestore --clean --if-exists --no-owner --no-privileges --dbname=$backupUrl $file 2>$null
# pg_restore warns about things that didn't exist yet on a first run; check the result instead.
$counts = & $psql --dbname=$backupUrl -tAF " " -c @"
SELECT 'accounts', count(*) FROM shop_customuser
UNION ALL SELECT 'products', count(*) FROM shop_product
UNION ALL SELECT 'photos', count(*) FROM shop_storedfile
UNION ALL SELECT 'orders', count(*) FROM shop_order
UNION ALL SELECT 'audit entries', count(*) FROM shop_auditlog
"@
if ($LASTEXITCODE -ne 0) { throw "The restore didn't finish. The copy is still saved in $file." }
Write-Host "Backup complete:" -ForegroundColor Green
$counts | Where-Object { $_ } | ForEach-Object { "  {0}" -f $_ } | Write-Host

# ---- keep the 10 newest copies ----
Get-ChildItem $dir -Filter "live-*.dump" | Sort-Object LastWriteTime -Descending | Select-Object -Skip 10 | Remove-Item
