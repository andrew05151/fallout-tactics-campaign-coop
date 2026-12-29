# Compile the Setup and Launcher programs with the C# compiler that is part of Windows (.NET Framework 4).  Nothing is installed.
# usage: powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1 [-Output FOLDER]
# Writes both programs and build.json, which names the sources they were built from.  The compiler stamps every build, so your programs
# work the same as the released ones but are never identical to them byte for byte.
param([string]$Output = (Join-Path $PSScriptRoot 'own-build'))
$ErrorActionPreference = 'Stop'
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$src = Join-Path $PSScriptRoot 'src'
$art = Join-Path $PSScriptRoot 'art'
New-Item -ItemType Directory -Force -Path $Output | Out-Null
$Output = (Resolve-Path $Output).ProviderPath
$programs = [ordered]@{ 'Fallout Co-op Launcher.exe' = @('Launcher.cs', 'launcher.ico'); 'Fallout Tactics Co-op Setup.exe' = @('Setup.cs', 'setup.ico') }

function Sha([string]$path) { (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLowerInvariant() }

$built = [ordered]@{}
foreach ($name in $programs.Keys) {
    $source, $icon = $programs[$name]
    $exe = Join-Path $Output $name
    & $csc /nologo /target:winexe /optimize+ /platform:anycpu /warn:4 /warnaserror+ /utf8output `
        "/win32manifest:$(Join-Path $src 'app.manifest')" "/win32icon:$(Join-Path $art $icon)" `
        /r:System.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:System.IO.Compression.dll /r:System.Management.dll `
        "/out:$exe" (Join-Path $src 'Common.cs') (Join-Path $src $source)
    if ($LASTEXITCODE -ne 0) { throw "Compilation failed: $name" }
    $built[$name] = [ordered]@{ bytes = (Get-Item -LiteralPath $exe).Length; sha256 = (Sha $exe) }
}
$sources = [ordered]@{}
foreach ($name in 'Common.cs', 'Launcher.cs', 'Setup.cs', 'app.manifest') { $sources[$name] = Sha (Join-Path $src $name) }
$record = [ordered]@{ compiler = $csc; programs = $built; sources = $sources }
[IO.File]::WriteAllText((Join-Path $Output 'build.json'), ($record | ConvertTo-Json -Depth 4) + "`n")
Write-Output "Built in $Output"
