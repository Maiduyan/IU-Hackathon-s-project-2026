# Chay toan bo test cua ml_pipeline.
#
#   powershell -ExecutionPolicy Bypass -File tests\run_tests.ps1
#
# Buoc nao thieu artefact (vi du chua train thi chua co neural_weights.hpp)
# se duoc bo qua, khong lam fail toan bo.

$ErrorActionPreference = "Continue"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
$gxx = (Get-Command g++.exe -ErrorAction SilentlyContinue).Source
if (-not $gxx) { $gxx = (Get-Command g++).Source }
if (-not $gxx) { Write-Error "Khong tim thay g++. Cai MinGW (Strawberry Perl) roi thu lai."; exit 1 }

$script:failed = 0
$script:skipped = 0

function Invoke-Step {
    param([string]$Name, [scriptblock]$Body)
    Write-Host ""
    Write-Host ("=== " + $Name + " ===") -ForegroundColor Cyan
    & $Body
    if ($LASTEXITCODE -ne 0) {
        Write-Host ("--- " + $Name + ": FAIL ---") -ForegroundColor Red
        $script:failed++
    } else {
        Write-Host ("--- " + $Name + ": OK ---") -ForegroundColor Green
    }
}

function Invoke-Skip {
    param([string]$Name, [string]$Reason)
    Write-Host ""
    Write-Host ("=== " + $Name + ": SKIP (" + $Reason + ") ===") -ForegroundColor Yellow
    $script:skipped++
}

# 1. Parity dac trung Python <-> C++.
Invoke-Step "Feature parity (Python <-> C++)" {
    Push-Location $root
    python "$here\test_features_parity.py"
    $code = $LASTEXITCODE
    Pop-Location
    return $code
}

# 2. Unit test Discounted UCB1.
Invoke-Step "RL selector unit test" {
    & $gxx -std=c++17 -O2 -Wall -Wextra -o "$here\test_rl_selector.exe" "$here\test_rl_selector.cpp"
    if ($LASTEXITCODE -ne 0) { return $LASTEXITCODE }
    & "$here\test_rl_selector.exe"
}

# 3. Parity neural (can neural_weights.hpp + fixture).
if ((Test-Path "$root\neural_weights.hpp") -and (Test-Path "$here\neural_fixture.hpp")) {
    Invoke-Step "Neural parity (C++ vs numpy)" {
        & $gxx -std=c++17 -O2 -Wall -Wextra -I"$root" -o "$here\test_neural_parity.exe" "$here\test_neural_parity.cpp"
        if ($LASTEXITCODE -ne 0) { return $LASTEXITCODE }
        & "$here\test_neural_parity.exe"
    }

    Invoke-Step "Pipeline smoke (3 header)" {
        & $gxx -std=c++17 -O2 -Wall -Wextra -I"$root" -o "$here\test_pipeline_smoke.exe" "$here\test_pipeline_smoke.cpp"
        if ($LASTEXITCODE -ne 0) { return $LASTEXITCODE }
        & "$here\test_pipeline_smoke.exe"
    }
} else {
    Invoke-Skip "Neural parity (C++ vs numpy)" "chua co neural_weights.hpp/neural_fixture.hpp - chay train_and_export.py truoc"
    Invoke-Skip "Pipeline smoke (3 header)" "chua co neural_weights.hpp/neural_fixture.hpp - chay train_and_export.py truoc"
}

# 4. Teacher build + smoke test tren set_000000.json (neu co du lieu).
$trainDir = "D:\Train Model\ITHackathon\train"
$sample = Join-Path $trainDir "set_000000.json"
if (Test-Path $sample) {
    Invoke-Step "Teacher build" {
        cmake -S "$root\teacher" -B "$root\teacher\build" -DCMAKE_BUILD_TYPE=Release | Out-Null
        if ($LASTEXITCODE -ne 0) { return $LASTEXITCODE }
        cmake --build "$root\teacher\build" --config Release --parallel 8 | Out-Null
        return $LASTEXITCODE
    }
    Invoke-Step "Teacher smoke test (set_000000.json)" {
        $tmp = Join-Path $env:TEMP "teacher_smoke.json"
        & "$root\teacher\build\teacher.exe" --input $sample --output $tmp --time-limit 2 --quiet
        if ($LASTEXITCODE -ne 0) { return $LASTEXITCODE }
        $doc = Get-Content $tmp -Raw | ConvertFrom-Json
        Write-Host ("placements=" + $doc.placements.Count + " valid=" + $doc.meta.valid)
        if ($doc.placements.Count -le 0) { return 1 }
        if (-not $doc.meta.valid) { return 1 }
        return 0
    }
} else {
    Invoke-Skip "Teacher smoke test" "khong thay " + $sample
}

Write-Host ""
if ($script:failed -eq 0) {
    Write-Host ("TAT CA TEST PASS (bo qua " + $script:skipped + " buoc).") -ForegroundColor Green
    exit 0
}
Write-Host ($script:failed + " buoc FAIL (bo qua " + $script:skipped + ").") -ForegroundColor Red
exit 1
