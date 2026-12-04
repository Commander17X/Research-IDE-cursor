# HalfCost production gate — exit 1 unless all bars clear.
# Writes bench/production_gate.json with measured metrics.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if (-not (Test-Path (Join-Path $Root "src\halfcost"))) {
    $Root = (Get-Location).Path
}
Set-Location $Root
$env:PYTHONPATH = Join-Path $Root "src"
$BenchDir = Join-Path $Root "bench"
New-Item -ItemType Directory -Force -Path $BenchDir | Out-Null
$GatePath = Join-Path $BenchDir "production_gate.json"

$failures = New-Object System.Collections.Generic.List[string]
$gate = [ordered]@{
    ts                      = [DateTimeOffset]::UtcNow.ToString("o")
    ok                      = $false
    unittest_ok             = $false
    bench_token_reduction   = $null
    bench_ok                = $false
    shock_token_reduction   = $null
    shock_ok                = $false
    shock_naive_tokens      = $null
    shock_tokens            = $null
    runtime_token_reduction = $null
    runtime_ok              = $false
    monitor_ok              = $false
    monitor_skipped         = $false
    monitor_reason          = ""
    metrics_prom_ok         = $false
    metrics_prom_path       = ""
    failures                = @()
}

function Write-Gate {
    $gate.failures = @($failures)
    $abOk = $true
    if ($null -ne $gate.ab_ok) { $abOk = [bool]$gate.ab_ok }
    $gate.ok = ($failures.Count -eq 0) -and $gate.unittest_ok -and $gate.bench_ok -and $gate.shock_ok -and $gate.monitor_ok -and $gate.metrics_prom_ok -and $abOk
    # runtime is bonus if present; do not hard-require if demo missing, but we run it
    ($gate | ConvertTo-Json -Depth 6) | Set-Content -Path $GatePath -Encoding UTF8
    Write-Host "Wrote $GatePath"
}

Write-Host "=== HalfCost production gate ===" -ForegroundColor Cyan
Write-Host "root=$Root"

# --- 1) unittest ---
Write-Host "`n[1/5] unit tests"
python -m halfcost test
if ($LASTEXITCODE -ne 0) {
    $failures.Add("unittest exit=$LASTEXITCODE")
    Write-Host "FAIL: unit tests" -ForegroundColor Red
} else {
    $gate.unittest_ok = $true
    Write-Host "PASS: unit tests" -ForegroundColor Green
}

# --- 2) bench 40 ≥50% ---
Write-Host "`n[2/5] halfcost bench 40 (>=50%)"
python -m halfcost bench 40
$benchRc = $LASTEXITCODE
$benchJson = Join-Path $BenchDir "last_result.json"
if (Test-Path $benchJson) {
    $bench = Get-Content $benchJson -Raw | ConvertFrom-Json
    $gate.bench_token_reduction = [double]$bench.token_reduction
    if ($benchRc -eq 0 -and $bench.token_reduction -ge 0.50) {
        $gate.bench_ok = $true
        Write-Host ("PASS: bench cut {0:P1}" -f $bench.token_reduction) -ForegroundColor Green
    } else {
        $failures.Add(("bench reduction={0} rc={1}" -f $bench.token_reduction, $benchRc))
        Write-Host ("FAIL: bench cut {0}" -f $bench.token_reduction) -ForegroundColor Red
    }
} else {
    $failures.Add("bench missing last_result.json")
    Write-Host "FAIL: bench missing last_result.json" -ForegroundColor Red
}

# --- 3) shock ≥90% ---
Write-Host "`n[3/5] halfcost shock (>=90%)"
python -m halfcost shock --heartbeats 48 --work 40
$shockRc = $LASTEXITCODE
$shockJson = Join-Path $BenchDir "shock_result.json"
if (Test-Path $shockJson) {
    $shock = Get-Content $shockJson -Raw | ConvertFrom-Json
    $gate.shock_token_reduction = [double]$shock.token_reduction
    $gate.shock_naive_tokens = [int64]$shock.naive_tokens
    $gate.shock_tokens = [int64]$shock.shock_tokens
    if ($shockRc -eq 0 -and $shock.token_reduction -ge 0.90) {
        $gate.shock_ok = $true
        Write-Host ("PASS: shock cut {0:P1}" -f $shock.token_reduction) -ForegroundColor Green
    } else {
        $failures.Add(("shock reduction={0} rc={1}" -f $shock.token_reduction, $shockRc))
        Write-Host ("FAIL: shock cut {0}" -f $shock.token_reduction) -ForegroundColor Red
    }
} else {
    $failures.Add("shock missing shock_result.json")
    Write-Host "FAIL: shock missing shock_result.json" -ForegroundColor Red
}

# runtime-demo (ProductionRuntime) — measured, required for full stack
Write-Host "`n[3b] halfcost runtime-demo 20"
python -m halfcost runtime-demo 20
$rtRc = $LASTEXITCODE
$rtJson = Join-Path $BenchDir "runtime_demo_result.json"
if (-not (Test-Path $rtJson)) { $rtJson = Join-Path $BenchDir "runtime_demo.json" }
if (Test-Path $rtJson) {
    $rt = Get-Content $rtJson -Raw | ConvertFrom-Json
    $gate.runtime_token_reduction = [double]$rt.token_reduction
    if ($rtRc -eq 0 -and $rt.token_reduction -ge 0.90) {
        $gate.runtime_ok = $true
        Write-Host ("PASS: runtime cut {0:P1}" -f $rt.token_reduction) -ForegroundColor Green
    } else {
        $failures.Add(("runtime reduction={0} rc={1}" -f $rt.token_reduction, $rtRc))
        Write-Host ("FAIL: runtime cut {0}" -f $rt.token_reduction) -ForegroundColor Red
    }
} else {
    $failures.Add("runtime-demo missing runtime_demo_result.json")
    Write-Host "FAIL: runtime-demo missing output" -ForegroundColor Red
}

# --- 4) live monitor OR skip cleanly ---
Write-Host "`n[4/5] halfcost monitor"
$monErr = Join-Path $env:TEMP "halfcost_mon_err.txt"
$monOut = & python -m halfcost monitor 2>$monErr
$monRc = $LASTEXITCODE
$errText = ""
if (Test-Path $monErr) { $errText = Get-Content $monErr -Raw }
$combined = "$monOut`n$errText"
if ($monRc -eq 0) {
    $gate.monitor_ok = $true
    $gate.monitor_skipped = $false
    $gate.monitor_reason = "loaded session"
    Write-Host "PASS: live monitor" -ForegroundColor Green
} elseif ($combined -match "No Grok session" -or $combined -match "usage\.json") {
    $gate.monitor_ok = $true
    $gate.monitor_skipped = $true
    $gate.monitor_reason = "no live Grok session with usage.json under ~/.grok/sessions"
    Write-Host "SKIP: live monitor ($($gate.monitor_reason))" -ForegroundColor Yellow
} else {
    $failures.Add("monitor unexpected rc=$monRc")
    Write-Host "FAIL: monitor rc=$monRc" -ForegroundColor Red
}

# --- 4b) A/B test ---
Write-Host "`n[4b] halfcost ab (10 replicas)"
python -m halfcost ab --replicas 10 --turns 40 --variant all
$abRc = $LASTEXITCODE
$abJson = Join-Path $BenchDir "ab_report.json"
if (Test-Path $abJson) {
    $ab = Get-Content $abJson -Raw | ConvertFrom-Json
    $gate | Add-Member -NotePropertyName ab_ok -NotePropertyValue ([bool]$ab.ok) -Force
    $gate | Add-Member -NotePropertyName ab_summary -NotePropertyValue $ab.summary -Force
    if ($abRc -eq 0 -and $ab.ok) {
        Write-Host "PASS: A/B" -ForegroundColor Green
    } else {
        $failures.Add("ab ok=$($ab.ok) rc=$abRc")
        Write-Host "FAIL: A/B" -ForegroundColor Red
    }
} else {
    $failures.Add("ab_report.json missing")
    Write-Host "FAIL: ab_report.json missing" -ForegroundColor Red
}

# --- 5) metrics.prom ---
Write-Host "`n[5/5] metrics.prom"
$prom = Join-Path $Root "logs\metrics.prom"
# Prefer harness logs; fall back to runtime-demo metrics
if (-not (Test-Path $prom)) {
    $alt = Join-Path $Root "box_state\runtime-demo\logs\metrics.prom"
    if (Test-Path $alt) { $prom = $alt }
}
if (Test-Path $prom) {
    $promText = Get-Content $prom -Raw
    $needed = @(
        "halfcost_reread_share",
        "halfcost_wake_kill_total",
        "halfcost_handoff_total",
        "halfcost_tool_cache_hit_rate",
        "halfcost_tokens_per_useful_wake"
    )
    $missing = @($needed | Where-Object { $promText -notmatch [regex]::Escape($_) })
    if ($missing.Count -eq 0) {
        $gate.metrics_prom_ok = $true
        $gate.metrics_prom_path = $prom
        Write-Host "PASS: metrics.prom" -ForegroundColor Green
    } else {
        $failures.Add(("metrics.prom missing: {0}" -f ($missing -join ",")))
        Write-Host "FAIL: metrics.prom missing series" -ForegroundColor Red
    }
} else {
    $failures.Add("metrics.prom missing")
    Write-Host "FAIL: metrics.prom missing" -ForegroundColor Red
}

Write-Gate

Write-Host "============================================================"
if ($gate.ok) {
    Write-Host "=== PRODUCTION GATE PASS ===" -ForegroundColor Green
    exit 0
} else {
    Write-Host "=== PRODUCTION GATE FAIL ===" -ForegroundColor Red
    foreach ($f in $failures) { Write-Host "  - $f" }
    exit 1
}
