param(
    [switch]$Build,
    [ValidatePattern('^\d+\.\d+\.\d+$')][string]$InstallerVersion,
    [string]$InnoCompiler = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Run([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program exited with code $LASTEXITCODE" }
}
$bridge = Join-Path $PSScriptRoot 'bridge.py'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$pythonw = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
$win = Join-Path $PSScriptRoot 'build\WinOrbit\WinOrbit.exe'
$smooth = Join-Path $PSScriptRoot 'smooth\target\release\smooth.exe'
if ($InstallerVersion -and !(Get-Command $InnoCompiler -ErrorAction SilentlyContinue)) {
    throw "Install Inno Setup 6 or pass its ISCC.exe path with -InnoCompiler."
}
if ($Build -or $InstallerVersion -or !(Test-Path -LiteralPath $pythonw) -or !(Test-Path -LiteralPath $win) -or !(Test-Path -LiteralPath $smooth)) {
    if (!(Test-Path -LiteralPath $python)) { Run python @('-m', 'venv', '.venv') }
    Run $python @('-m','pip','install','-r','smoothorbit/requirements.txt')
    Run $python @('scripts/prepare.py')
    $localRust = Join-Path $PSScriptRoot '.rustup\toolchains\stable-x86_64-pc-windows-msvc\bin'
    if (Test-Path -LiteralPath "$localRust\cargo.exe") {
        $env:Path = "$localRust;$env:Path"
        $env:CARGO_HOME = Join-Path $PSScriptRoot '.cargo'
    }
    $project = 'WinOrbit/src/WinOrbit/WinOrbit.csproj'
    $cargoBuild = @('build','--manifest-path','smooth/Cargo.toml','--release','--locked','-p','smooth-shell')
    if ($InstallerVersion) {
        if ((& $python -c 'import sysconfig; print(sysconfig.get_platform())') -ne 'win-amd64') {
            throw 'The installer requires 64-bit x86 Python.'
        }
        $stage = Join-Path $PSScriptRoot ('build\installer-' + [guid]::NewGuid().ToString('N'))
        $payload = Join-Path $stage 'SmoothOrbit'
        Run $python @('-m','pip','install','pyinstaller==6.22.3')
        Run $python @('-m','PyInstaller','--onedir','--windowed','--name','SmoothOrbit',
            '--distpath',$stage,'--workpath',"$stage\work",'--specpath',$stage,
            '--hidden-import','pystray._win32','--collect-data','googleapiclient','bridge.py')
        Run dotnet @('publish',$project,'-c','Release','-r','win-x64','--self-contained','true','-o',"$payload\clients\WinOrbit")
        Run cargo ($cargoBuild + @('--config','smooth/.cargo/config.toml',
            '--target','x86_64-pc-windows-msvc','--target-dir',"$stage\rust"))
        Copy-Item -LiteralPath "$stage\rust\x86_64-pc-windows-msvc\release\smooth.exe" -Destination "$payload\clients\smooth.exe"
        Copy-Item -LiteralPath 'smooth/LICENSE' -Destination "$payload\Smooth-LICENSE.txt"
        Copy-Item -LiteralPath 'WinOrbit/LICENSE' -Destination "$payload\WinOrbit-LICENSE.txt"
        Run $InnoCompiler @("/DAppVersion=$InstallerVersion","/DPayload=$payload","/O$PSScriptRoot\build",'installer/SmoothOrbit.iss')
        return
    }
    Run dotnet @('publish',$project,'-c','Release','-o','build/WinOrbit')
    Run cargo $cargoBuild
}
Run $python @($bridge, '--prepare-data')
Start-Process -FilePath $pythonw -ArgumentList ('"' + $bridge + '"') -WindowStyle Hidden
foreach ($target in @($win,$smooth)) {
    $name = [IO.Path]::GetFileNameWithoutExtension($target)
    $filter = "Name='$name.exe'"
    $live = @(Get-CimInstance Win32_Process -Filter $filter)
    if ($live | Where-Object { $_.ExecutablePath -ne $target }) {
        throw "Exit the other running copy of $name before starting the custom build."
    }
    if (!$live) {
        if ($name -eq 'WinOrbit') { Start-Process -FilePath $target -ArgumentList '--startup' }
        else { Start-Process -FilePath $target }
    }
}
