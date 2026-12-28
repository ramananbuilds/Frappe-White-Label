$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $RepoRoot
try {
    Write-Host "=== 1. Validate JSON files ==="
    python -c "import json, os, sys; ok=True
for root, _, files in os.walk('white_label'):
    for f in files:
        if f.endswith('.json'):
            p = os.path.join(root, f)
            try: json.load(open(p, encoding='utf-8'))
            except Exception as e: print('FAIL', p, e); ok=False
print('JSON validation passed' if ok else 'JSON validation FAILED')
sys.exit(0 if ok else 1)"
    if ($LASTEXITCODE -ne 0) { throw "JSON validation failed" }

    Write-Host "=== 2. Python syntax & unit tests (isolated, reversed, discovery) ==="
    python -m unittest white_label.tests.test_white_label_unit -v
    if ($LASTEXITCODE -ne 0) { throw "test_white_label_unit failed" }
    python -m unittest white_label.tests.test_white_label_phase3 -v
    if ($LASTEXITCODE -ne 0) { throw "test_white_label_phase3 failed" }
    python -m unittest white_label.tests.test_white_label_phase3_1 -v
    if ($LASTEXITCODE -ne 0) { throw "test_white_label_phase3_1 failed" }
    python -m unittest white_label.tests.test_white_label_phase3_2 -v
    if ($LASTEXITCODE -ne 0) { throw "test_white_label_phase3_2 failed" }
    python -m unittest white_label.tests.test_white_label_phase3_2 white_label.tests.test_white_label_phase3_1 white_label.tests.test_white_label_phase3 white_label.tests.test_white_label_unit -v
    if ($LASTEXITCODE -ne 0) { throw "Reversed Python test order failed" }
    python -m unittest discover -s white_label/tests -p "test_white_label*.py" -v
    if ($LASTEXITCODE -ne 0) { throw "Automatic unittest discovery failed" }

    Write-Host "=== 3. JS syntax check (ES modules) ==="
    $jsFiles = @()
    $jsFiles += Get-ChildItem "white_label\public\js\*.bundle.js"
    $jsFiles += Get-ChildItem "white_label\public\js\modules\*.js"
    foreach ($f in $jsFiles) {
        Write-Host "checking $($f.Name)"
        Get-Content -Raw $f.FullName | node --input-type=module --check
        if ($LASTEXITCODE -ne 0) { throw "JS syntax error in $($f.FullName)" }
    }
    Get-Content -Raw "white_label\public\js\fix-spa-logos.js" | node --check
    if ($LASTEXITCODE -ne 0) { throw "JS syntax error in fix-spa-logos.js" }

    Write-Host "=== 4. Standalone JS override regression tests ==="
    $esbuild = Join-Path $RepoRoot "node_modules\.bin\esbuild.cmd"
    if (-not (Test-Path $esbuild)) {
        npx --yes esbuild white_label/tests/test_js_overrides.mjs --bundle --platform=node --format=esm --outfile="$env:TEMP\test_js_overrides.bundle.mjs"
    } else {
        & $esbuild white_label/tests/test_js_overrides.mjs --bundle --platform=node --format=esm --outfile="$env:TEMP\test_js_overrides.bundle.mjs"
    }
    if ($LASTEXITCODE -ne 0) { throw "esbuild bundle for test_js_overrides.mjs failed" }
    node "$env:TEMP\test_js_overrides.bundle.mjs"
    if ($LASTEXITCODE -ne 0) { throw "JS override tests failed" }
    Remove-Item "$env:TEMP\test_js_overrides.bundle.mjs" -ErrorAction SilentlyContinue

    Write-Host "=== 5. Playwright E2E regression suite ==="
    python white_label/tests/playwright_e2e.py
    if ($LASTEXITCODE -ne 0) { throw "Playwright E2E tests failed" }

    Write-Host "=== ALL CHECKS PASSED ==="
} finally {
    Pop-Location
}
