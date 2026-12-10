param([string]$Toolchain = 'C:\msys64\ucrt64\bin')

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$build = Join-Path $root '.build-win'
$revision = '5b97f8c4fb567c4e71716f5e11ba0e2a172b1981'
$core = Join-Path $build "ygopro-core-$revision"
$lua = Join-Path $build 'lua-5.4.8/src'
$compiler = Join-Path $Toolchain 'g++.exe'
New-Item -ItemType Directory -Force $build | Out-Null

function Invoke-Native {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe failed with exit code $LASTEXITCODE" }
}

$coreArchive = Join-Path $build 'core.tar.gz'
$luaArchive = Join-Path $build 'lua.tar.gz'
if (!(Test-Path -LiteralPath $coreArchive)) {
    Invoke-Native curl.exe @('-fL', "https://codeload.github.com/Fluorohydride/ygopro-core/tar.gz/$revision", '-o', $coreArchive)
}
if (!(Test-Path -LiteralPath $luaArchive)) {
    Invoke-Native curl.exe @('-fL', 'https://www.lua.org/ftp/lua-5.4.8.tar.gz', '-o', $luaArchive)
}
if ((Get-FileHash -LiteralPath $luaArchive).Hash -ne '4f18ddae154e793e46eeab727c59ef1c0c0c2b744e7b94219710d76f530629ae') {
    throw 'Lua SHA-256 mismatch'
}
Invoke-Native tar.exe @('-xf', $coreArchive, '-C', $build)
Invoke-Native tar.exe @('-xf', $luaArchive, '-C', $build)
Push-Location -LiteralPath $core
try {
    Invoke-Native git.exe @('apply', (Join-Path $PSScriptRoot 'core.patch'))
} finally {
    Pop-Location
}

$apiPath = Join-Path $core 'ocgapi.cpp'
$api = [IO.File]::ReadAllText($apiPath)
$api = $api.Replace('extern "C" __attribute__((visibility("default")))', 'extern "C" OCGCORE_API')
[IO.File]::WriteAllText($apiPath, $api)

$output = Join-Path $build 'ocgcore.dll'
Push-Location -LiteralPath $build
try {
    $sources = @(Get-ChildItem -LiteralPath $core -Filter '*.cpp' -File |
        ForEach-Object { "ygopro-core-$revision/$($_.Name)" })
    $sources += @(Get-ChildItem -LiteralPath $lua -Filter '*.c' -File |
        Where-Object Name -NotIn @('lua.c', 'luac.c') |
        ForEach-Object { "lua-5.4.8/src/$($_.Name)" })
    Invoke-Native $compiler (@('-std=c++14', '-O2', '-shared', '-static',
        '-Wl,--no-undefined', '-Ilua-5.4.8/src') + $sources + @('-o', 'ocgcore.dll'))
} finally {
    Pop-Location
}

$target = Join-Path $root 'ocgcore.dll'
$backup = Join-Path $build 'ocgcore-original.dll'
if ((Test-Path -LiteralPath $target) -and !(Test-Path -LiteralPath $backup)) {
    Copy-Item -LiteralPath $target -Destination $backup
}
Copy-Item -LiteralPath $output -Destination $target -Force
Get-FileHash -LiteralPath $target
