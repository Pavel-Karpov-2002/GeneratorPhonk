# Pin only the local rendering interpreter to the Windows high-performance GPU.
$ErrorActionPreference='Stop'
$source=uv python find --managed-python 3.12
if (!$source -or !(Test-Path -LiteralPath $source)){throw 'Install a managed CPython 3.12 with uv first.'}
$runtime=Join-Path $PSScriptRoot '.runtime'
New-Item -ItemType Directory -Force -Path $runtime|Out-Null
$exe=Join-Path $runtime 'SKIDVEIL-Render.exe'
Copy-Item -LiteralPath $source -Destination $exe -Force
Split-Path $source | Set-Content (Join-Path $runtime 'home.txt') -Encoding utf8
$key='HKCU:\Software\Microsoft\DirectX\UserGpuPreferences'
if(!(Test-Path $key)){New-Item $key -Force|Out-Null}
New-ItemProperty -Path $key -Name $exe -Value 'GpuPreference=2;' -PropertyType String -Force|Out-Null
