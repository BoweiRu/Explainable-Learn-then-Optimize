param(
    [ValidateSet('both','screening','xlo','preflight')][string]$Case = 'both',
    [ValidateRange(60,3600)][int]$EndTime = 180
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$image = 'benchmark:complete'
$expected = 'linux/amd64 sha256:f90e3a774014bcb49e6ae49b1edc46d1b7bffcaadfc9240117c833588aa3b8d4'
$imageInfo = docker image inspect --format '{{.Os}}/{{.Architecture}} {{.Id}}' $image
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect benchmark:complete in this Docker context.' }
if ($imageInfo -ne $expected) { throw "Image differs from the previous run: $imageInfo" }

$tag = Get-Date -Format 'yyyyMMdd-HHmmss'
New-Item -ItemType Directory -Path 'results' -Force | Out-Null
$root = (New-Item -ItemType Directory -Path "results\extended-$tag").FullName
$imageInfo | Out-File -Encoding ascii (Join-Path $root 'image.txt')
$cases = if ($Case -eq 'both') { @('screening','xlo') } else { @($Case) }
$incomplete = @()
$failures = @()

foreach ($design in $cases) {
    $container = "xlo-ed3-rtd-mass-$tag-$design"
    $codeDir = $PSScriptRoot
    $log = Join-Path $root "$design.log"
    Write-Host "Starting $container"
    Write-Host "Follow from another PowerShell: docker logs --tail 25 -f $container"
    docker run -d --name $container `
        --mount "type=bind,source=$codeDir,target=/rtd-code,readonly" `
        --mount "type=bind,source=$root,target=/rtd-results" `
        -e MPLBACKEND=Agg $image bash /rtd-code/run_container.sh $design $EndTime
    if ($LASTEXITCODE -ne 0) { throw "Unable to start $container. Output: $root" }

    $exitCode = docker wait $container
    if ($LASTEXITCODE -ne 0) { throw "Unable to read exit code from $container." }
    $exitCode | Out-File -Encoding ascii (Join-Path $root "$design.exit.txt")
    docker inspect --format '{{json .State}}' $container |
        Out-File -Encoding ascii (Join-Path $root "$design.state.json")
    cmd.exe /d /c "docker logs $container > results\extended-$tag\$design.log 2>&1"
    if ($LASTEXITCODE -ne 0) { throw "Unable to export $container logs." }
    if ([string]$exitCode -ne '0') {
        $failures += $design
        Write-Warning "$design failed (exit $exitCode). See $log"
        Get-Content -LiteralPath $log -Tail 35
        continue
    }

    if ($design -eq 'preflight') {
        Get-Content -LiteralPath $log -Tail 20
        continue
    }
    $summary = Join-Path $root "$design\tail_summary.json"
    $summaryText = Get-Content -Raw -LiteralPath $summary
    Write-Host $summaryText
    $balance = Get-Content -Raw -LiteralPath (Join-Path $root "$design\tracer_mass_balance.json")
    ($balance | ConvertFrom-Json).right_endpoint_kg | Format-List
    if (($summaryText | ConvertFrom-Json).status -ne 'tail_resolved') {
        $incomplete += $design
    }
}

Write-Host "Results: $root"
if ($failures.Count -gt 0) { throw ('Failed designs: ' + ($failures -join ', ')) }
if ($incomplete.Count -gt 0) {
    Write-Warning ('Tail criterion unresolved at the simulation limit: ' + ($incomplete -join ', '))
}
