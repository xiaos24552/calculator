# PowerShell 打包入口：实际构建逻辑在 build.py
# 若执行策略禁止运行脚本，可直接执行：python build.py
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

python build.py
if ($LASTEXITCODE -ne 0) { throw "打包失败，退出码 $LASTEXITCODE" }
