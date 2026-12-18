$ErrorActionPreference = "Continue"
$cmd = 'python generate_dataset.py --train-dir D:/it-hackathon-2026/tests/btc --limit 1000 --workers 8 --time-limit 30 --labeler-cmd "D:/it-hackathon-2026/build_m0/solver.exe --input {input} --output {output} --time-budget {tl}" --output .cache/ei_full.npz --cache-dir .cache/ei_full_cache --reports-dir .cache/ei_full_reports --seed 0'
& cmd /c $cmd
Write-Output "EI_FULL_DONE"
