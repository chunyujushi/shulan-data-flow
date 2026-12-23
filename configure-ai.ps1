$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$Host.UI.RawUI.WindowTitle = 'DataFlow | 小澜 API 设置'
$Host.UI.RawUI.WindowTitle = 'DataFlow | DeepSeek API'
Write-Host "小澜  ·  DeepSeek Flash" -ForegroundColor Cyan
Write-Host "密钥仅保存在本项目 .env 中，请勿分享该文件。"
$base = 'https://api.deepseek.com'
$model = 'deepseek-flash'
Write-Host "请求将发往 $base/chat/completions，使用模型 $model。按 Ctrl+C 可取消。"
$secret = Read-Host 'API Key（输入隐藏，粘贴后按回车）' -AsSecureString
if (!$secret.Length) { throw '未填写密钥，原有配置保留。' }
$path = Join-Path $PSScriptRoot '.env'
$lines = @()
if (Test-Path -LiteralPath $path) {
    $lines = @([IO.File]::ReadAllLines($path) | Where-Object { $_ -notmatch '^\s*(export\s+)?AI_(BASE|MODEL|KEY)\s*=' })
}
try {
    $token = [Net.NetworkCredential]::new('', $secret).Password
    if ($token -match "[\s']") { throw "密钥包含空格或单引号，请重新输入。" }
    [IO.File]::WriteAllLines($path, [string[]]($lines + @("AI_BASE='$base'", "AI_MODEL='$model'", "AI_KEY='$token'")), [Text.UTF8Encoding]::new($false))
} finally { $secret.Dispose(); $token = $null }
foreach ($name in 'AI_KEY','AI_BASE','AI_MODEL') { [Environment]::SetEnvironmentVariable($name,$null,'Process') }
docker compose up -d --no-deps --no-build --wait api
if ($LASTEXITCODE) { throw '配置已保存，请启动 Docker 后运行 start.bat。' }
Write-Host '配置已加载。请刷新网页并向小澜提问，验证服务商连接。' -ForegroundColor Green
