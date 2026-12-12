# rd_backup.ps1 - copia completa do projeto RD para um disco externo (pendrive ou HD).
#
# Rode no PowerShell do WINDOWS (nao dentro do Ubuntu):
#   powershell -ExecutionPolicy Bypass -File rd_backup.ps1 -Destino E:\
# Opcoes:
#   -Simular                     so confere e mostra o plano, sem escrever nem fechar nada
#   -NomesExtras "nome1|nome2"   copia tambem, de Downloads e da Area de trabalho, os itens com esses nomes
#   -Extras "C:\pasta;C:\arq"    copia tambem estas pastas ou arquivos (separados por ;)
#   -Distro, -Projeto, -SemPerguntar
#
# Cria <Destino>\RD_backup\<data_hora>\ com o Linux inteiro (wsl --export), um pacote git do projeto, a
# lista de pacotes Python, os arquivos do MetaTrader, a tarefa do Windows, o guia e as somas SHA256.
# Nunca apaga nada e nunca sobrescreve uma copia anterior (so atualiza RD_backup\LEIA-ME.txt).
# O Ubuntu e fechado durante a exportacao, junto com tudo o que estiver aberto nele (inclusive o Claude Code).
param(
    [Parameter(Mandatory = $true)][string]$Destino,
    [string]$Distro = "Ubuntu-22.04",
    [string]$Projeto = "",
    [string]$NomesExtras = "",
    [string[]]$Extras = @(),
    [switch]$SemPerguntar,
    [switch]$Simular
)
Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"
$env:WSL_UTF8 = "1"
$NomeTarefa = "RD sinais"
$avisos = New-Object System.Collections.Generic.List[string]

function Passo([string]$texto) { Write-Host ""; Write-Host "== $texto" -ForegroundColor Cyan }
function Aviso([string]$texto) { $script:avisos.Add($texto); Write-Host "ATENCAO: $texto" -ForegroundColor Yellow }

function Linux([string[]]$comando) {
    $saida = & wsl.exe -d $Distro -e @comando
    if ($LASTEXITCODE -ne 0) { throw "um comando no Ubuntu falhou: $($comando -join ' ')" }
    return $saida
}

function LinuxOk([string[]]$comando) {
    & wsl.exe -d $Distro -e @comando | Out-Null
    return ($LASTEXITCODE -eq 0)
}

function Tamanho([string[]]$caminhos) {
    $soma = [int64]0
    foreach ($caminho in $caminhos) {
        if (-not (Test-Path -LiteralPath $caminho)) { continue }
        if (Test-Path -LiteralPath $caminho -PathType Container) {
            $itens = Get-ChildItem -LiteralPath $caminho -Recurse -Force -File -ErrorAction SilentlyContinue
        } else {
            $itens = Get-Item -LiteralPath $caminho -Force
        }
        foreach ($item in @($itens)) { if ($item) { $soma += $item.Length } }
    }
    return $soma
}

# Copia uma pasta ou arquivo para dentro de $pai; o que nao puder ser copiado vira aviso, sem interromper.
function Copiar([string]$origem, [string]$pai, [string]$registro) {
    if (-not (Test-Path -LiteralPath $origem)) { return }
    New-Item -ItemType Directory -Force -Path $pai | Out-Null
    if (Test-Path -LiteralPath $origem -PathType Container) {
        $alvo = Join-Path $pai (Split-Path $origem -Leaf)
        # rd_demo.lock fica travado pelo robo enquanto o MetaTrader esta aberto e nao guarda nada
        robocopy.exe $origem $alvo /E /R:1 /W:1 /XF rd_demo.lock /NFL /NDL /NP "/LOG+:$registro" | Out-Null
        if ($LASTEXITCODE -ge 8) { Aviso "alguns arquivos de $origem nao foram copiados (veja $registro)" }
    } else {
        try { Copy-Item -LiteralPath $origem -Destination $pai } catch { Aviso "nao copiei $origem" }
    }
}

try {
    Passo "Conferindo (nada e alterado nesta parte)"
    if (-not (Test-Path -LiteralPath $Destino)) { throw "destino $Destino nao encontrado; o pendrive esta conectado?" }
    $raiz = (Resolve-Path -LiteralPath $Destino).ProviderPath
    if ($raiz -match "\s" -or $raiz -notmatch "^[A-Za-z]:") { throw "use uma pasta sem espacos num disco com letra, por exemplo E:\" }
    $letra = $raiz.Substring(0, 1).ToUpper()
    if ($letra -eq $env:SystemDrive.Substring(0, 1).ToUpper()) { throw "o destino precisa ser outro disco, nao o do Windows" }
    $volume = Get-Volume -DriveLetter $letra
    if (@("NTFS", "exFAT") -notcontains $volume.FileSystem) {
        throw "o disco ${letra}: esta em $($volume.FileSystem); use exFAT ou NTFS (FAT32 nao aceita arquivos grandes)"
    }
    $distros = @(wsl.exe -l -q | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    if ($distros -notcontains $Distro) { throw "a distribuicao $Distro nao existe (veja: wsl -l -v)" }
    $usuario = ([string](Linux @("whoami"))).Trim()
    if (-not $Projeto) { $Projeto = "/home/$usuario/Projetos/RD-Agent-Q-Lab" }
    if (-not (LinuxOk @("test", "-d", "$Projeto/.git"))) { throw "projeto nao encontrado em $Projeto" }
    if (-not (LinuxOk @("grep", "-qx", "default=$usuario", "/etc/wsl.conf"))) {
        Aviso "/etc/wsl.conf nao fixa o usuario '$usuario'; ao restaurar use: wsl --manage <distro> --set-default-user $usuario"
    }
    $usado = [int64](([string](@(Linux @("df", "--output=used", "-B1", "/"))[-1])).Trim())
    $padrao = '[r]dagent\.app\.|[b]in/qrun|[a]uto_atualizar\.sh|[g]erar_sinais\.py|[r]dagent fin_'
    if (LinuxOk @("pgrep", "-f", $padrao)) { throw "ha pesquisa ou atualizacao rodando no Ubuntu; espere terminar e rode de novo" }
    # o que deve estar no arquivo exportado: so se existir agora
    $relativo = $Projeto.TrimStart("/")
    $obrigatorios = @("$relativo/.git/HEAD")
    $conferir = @("etc/wsl.conf", "home/$usuario/.qlib/qlib_data/us_data/calendars/day.txt",
        "home/$usuario/.qlib/qlib_data/us_data_2026/calendars/day.txt", "$relativo/.env", "home/$usuario/.rdagent",
        "usr/share/ollama/.ollama/models/manifests", "home/$usuario/rdagent-verificacao", "home/$usuario/.claude")
    foreach ($item in $conferir) {
        if (LinuxOk @("test", "-e", "/$item")) { $obrigatorios += $item } else { Aviso "nao existe neste computador: /$item" }
    }
    $tarefa = Get-ScheduledTask -TaskName $NomeTarefa -ErrorAction SilentlyContinue
    if ($tarefa) {
        if ($tarefa.State -eq "Running") { throw "a tarefa '$NomeTarefa' esta rodando; espere terminar" }
        $proxima = (Get-ScheduledTaskInfo -TaskName $NomeTarefa).NextRunTime
        if ($proxima -and ($proxima - (Get-Date)).TotalMinutes -lt 90) {
            Aviso "a tarefa '$NomeTarefa' roda as $($proxima.ToString('HH:mm')); se a copia ainda estiver exportando, aquela execucao falha"
        }
    }

    $mt5 = Join-Path $env:APPDATA "MetaQuotes\Terminal"
    $terminais = @()
    if (Test-Path -LiteralPath $mt5) {
        $terminais = @(Get-ChildItem -LiteralPath $mt5 -Directory | Where-Object { Test-Path (Join-Path $_.FullName "MQL5") })
    }
    $partes = @("MQL5\Experts", "MQL5\Include", "MQL5\Indicators", "MQL5\Libraries", "MQL5\Scripts", "MQL5\Services",
        "MQL5\Images", "MQL5\Presets", "MQL5\Profiles", "MQL5\Files")
    $outros = @()
    if ($NomesExtras) {
        foreach ($base in @((Join-Path $env:USERPROFILE "Downloads"), [Environment]::GetFolderPath("Desktop"))) {
            if ($base -and (Test-Path -LiteralPath $base)) {
                $outros += @(Get-ChildItem -LiteralPath $base -Force | Where-Object { $_.Name -match $NomesExtras } |
                        ForEach-Object { $_.FullName })
            }
        }
    }
    foreach ($extra in @($Extras | ForEach-Object { $_ -split ";" } | Where-Object { $_ })) {
        if (-not (Test-Path -LiteralPath $extra)) { throw "o item em -Extras nao existe: $extra" }
        $outros += (Resolve-Path -LiteralPath $extra).ProviderPath.TrimEnd("\")  # robocopy nao aceita a barra no fim
    }
    $doWindows = @($outros)
    foreach ($terminal in $terminais) { foreach ($parte in $partes) { $doWindows += Join-Path $terminal.FullName $parte } }
    $doWindows += Join-Path $mt5 "Common\Files"
    $bytesWindows = Tamanho $doWindows
    $preciso = $usado + $bytesWindows + 1GB
    $copias = Join-Path $raiz "RD_backup"
    $pasta = Join-Path $copias (Get-Date -Format "yyyy-MM-dd_HHmm")
    if (Test-Path -LiteralPath $pasta) { $pasta = Join-Path $copias (Get-Date -Format "yyyy-MM-dd_HHmmss") }

    Write-Host ("Destino: {0}  ({1:N1} GB livres em {2}:, preciso de ate {3:N1} GB)" -f $pasta, ($volume.SizeRemaining / 1GB), $letra, ($preciso / 1GB))
    Write-Host ("Ubuntu: {0}, usuario {1}, {2:N1} GB usados; projeto {3}" -f $Distro, $usuario, ($usado / 1GB), $Projeto)
    Write-Host ("Do Windows: {0:N0} MB ({1} pasta(s) do MetaTrader e {2} outros itens):" -f ($bytesWindows / 1MB), $terminais.Count, $outros.Count)
    foreach ($item in $outros) { Write-Host "  - $item" }
    if ($volume.SizeRemaining -lt $preciso) {
        throw "espaco insuficiente; apague voce mesmo uma copia antiga em $copias ou use outro disco"
    }
    if ($Simular) { Write-Host ""; Write-Host "SIMULACAO: nada foi escrito nem fechado." -ForegroundColor Green; return }
    if (-not $SemPerguntar) {
        Write-Host ""
        Write-Host "O Ubuntu sera fechado (Claude Code e tudo aberto nele). Reserve cerca de 1 hora." -ForegroundColor Yellow
        Write-Host "Deixe o computador na tomada, com a tampa aberta, e nao retire o pendrive." -ForegroundColor Yellow
        if ((Read-Host "Continuar? (S/N)") -notmatch "^[sS]") { Write-Host "Cancelado; nada foi copiado."; return }
    }

    New-Item -ItemType Directory -Force -Path "$pasta\linux", "$pasta\windows" | Out-Null
    $registro = "$pasta\windows\copia-windows.log"
    Add-Type -Name Energia -Namespace RDCopia -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
    try {
        # nao deixa o Windows suspender enquanto a copia roda
        [RDCopia.Energia]::SetThreadExecutionState([uint32]2147483649) | Out-Null

        Passo "Pacote git, lista de pacotes e modelo local"
        Linux @("git", "-C", $Projeto, "bundle", "create", "/tmp/rd-agent.bundle", "--all") | Out-Null
        Linux @("git", "-C", $Projeto, "bundle", "verify", "-q", "/tmp/rd-agent.bundle") | Out-Null
        Copy-Item -LiteralPath "\\wsl.localhost\$Distro\tmp\rd-agent.bundle" -Destination "$pasta\linux\rd-agent.bundle"
        $commit = [string](Linux @("git", "-C", $Projeto, "log", "-1", "--format=%h %s"))
        if (LinuxOk @("test", "-x", "$Projeto/.venv/bin/python")) {
            Linux @("$Projeto/.venv/bin/python", "-m", "pip", "freeze", "--exclude-editable") |
                Set-Content -Encoding ascii "$pasta\linux\requirements-deste-pc.txt"
        }
        if (LinuxOk @("which", "ollama")) {
            & wsl.exe -d $Distro -e ollama list | Set-Content -Encoding utf8 "$pasta\linux\ollama-modelos.txt"
            & wsl.exe -d $Distro -e ollama show --modelfile qwen2.5-coder:7b-8k |
                Set-Content -Encoding utf8 "$pasta\linux\Modelfile-coder7b8k.txt"
        }

        Passo "Arquivos do Windows"
        Copiar (Join-Path $env:USERPROFILE ".wslconfig") "$pasta\windows" $registro
        Copiar (Join-Path $env:LOCALAPPDATA "RD") "$pasta\windows\LocalAppData" $registro
        if ($tarefa) { Export-ScheduledTask -TaskName $NomeTarefa | Out-File -Encoding unicode "$pasta\windows\tarefa_RD_sinais.xml" }
        $origens = @()
        foreach ($terminal in $terminais) {
            $alvo = "$pasta\windows\mt5\$($terminal.Name)"
            foreach ($parte in $partes) { Copiar (Join-Path $terminal.FullName $parte) "$alvo\MQL5" $registro }
            $origem = Join-Path $terminal.FullName "origin.txt"
            if (Test-Path -LiteralPath $origem) {
                Copiar $origem $alvo $registro
                $origens += "  $($terminal.Name) = $((Get-Content -LiteralPath $origem) -join ' ')"
            }
        }
        Copiar (Join-Path $mt5 "Common\Files") "$pasta\windows\mt5\Common" $registro
        $n = 0
        foreach ($item in $outros) { $n++; Copiar $item "$pasta\windows\outros\$n" $registro }

        Passo "Guia e informacoes deste computador"
        $guia = "\\wsl.localhost\$Distro" + ($Projeto -replace "/", "\") + "\tools\backup\LEIA-ME.md"
        if (Test-Path -LiteralPath $guia) {
            Copy-Item -LiteralPath $guia -Destination "$pasta\LEIA-ME.txt"
            Copy-Item -LiteralPath $guia -Destination "$copias\LEIA-ME.txt" -Force
        } else { Aviso "guia nao encontrado em $guia" }
        if ($PSCommandPath) { Copy-Item -LiteralPath $PSCommandPath -Destination "$pasta\rd_backup.ps1" }
        $bloco = @'
New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\RD" | Out-Null
__ABRE__
# nao deixa o Windows suspender enquanto a atualizacao roda
Add-Type -Name Energia -Namespace RD -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
[RD.Energia]::SetThreadExecutionState([uint32]2147483649) | Out-Null
wsl.exe -d __DISTRO__ -u __USUARIO__ -e __PROJETO__/tools/rd_mt5/auto_atualizar.sh
exit $LASTEXITCODE
__FECHA__ | Set-Content -Encoding ASCII "$env:LOCALAPPDATA\RD\atualizar.ps1"
$a = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$env:LOCALAPPDATA\RD\atualizar.ps1`""
$t = New-ScheduledTaskTrigger -Daily -At 07:00
$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)
Register-ScheduledTask -TaskName "RD sinais" -Action $a -Trigger $t -Settings $s
'@
        $bloco = $bloco.Replace("__ABRE__", "@'").Replace("__FECHA__", "'@").Replace("__DISTRO__", $Distro)
        $bloco = $bloco.Replace("__USUARIO__", $usuario).Replace("__PROJETO__", $Projeto)
        $outraCopia = "powershell -ExecutionPolicy Bypass -File rd_backup.ps1 -Destino $raiz"
        if ($NomesExtras) { $outraCopia += " -NomesExtras `"$NomesExtras`"" }
        if ($Extras) { $outraCopia += " -Extras `"$($Extras -join ';')`"" }
        $info = @(
            "Copia feita em $(Get-Date -Format 'yyyy-MM-dd HH:mm') no computador $env:COMPUTERNAME, usuario do Windows $env:USERNAME.",
            "Linux: distribuicao $Distro, usuario $usuario, projeto $Projeto.",
            "Versao do codigo: $commit",
            "Para fazer outra copia (veja o LEIA-ME, secao 2): $outraCopia",
            "Terminais MetaTrader (pasta de dados = instalacao):"
        ) + $origens + @(
            "",
            "NAO ESTAO NA COPIA: senhas e a pasta config do MetaTrader (entre de novo na conta) e os dados de outros",
            "programas instalados (use -Extras para incluir).",
            "ATENCAO: outros robos copiados do MetaTrader podem vir em modo automatico e operar em conta real.",
            "Revise cada um antes de colocar em um grafico com o Algo Trading ligado.",
            "",
            "Tarefa de atualizacao diaria (cole no PowerShell como o usuario que usa o WSL):",
            "",
            $bloco
        )
        $info | Set-Content -Encoding utf8 "$pasta\INFORMACOES_DESTE_PC.txt"

        Passo "Fechando o Ubuntu e exportando (parte demorada)"
        wsl.exe --terminate $Distro | Out-Null
        $arquivo = "$pasta\linux\$Distro.tar.gz"
        $inicio = Get-Date
        wsl.exe --export $Distro $arquivo --format tar.gz
        if ($LASTEXITCODE -ne 0) { throw "a exportacao do Ubuntu falhou (codigo $LASTEXITCODE)" }
        Write-Host ("exportado: {0:N1} GB em {1:N0} min" -f ((Get-Item -LiteralPath $arquivo).Length / 1GB), ((Get-Date) - $inicio).TotalMinutes)

        Passo "Verificando o arquivo exportado (le tudo de volta do pendrive)"
        # o tar do Linux descompacta o arquivo inteiro e confere a soma do gzip; um arquivo estragado ou cortado falha
        $lista = "$pasta\linux\lista_de_arquivos.txt"
        cmd.exe /c "wsl.exe -d $Distro -e tar -tzf - < $arquivo > $lista"
        if ($LASTEXITCODE -ne 0) { throw "o arquivo exportado esta danificado ou incompleto" }
        foreach ($item in $obrigatorios) {
            if (-not (Select-String -LiteralPath $lista -SimpleMatch -Pattern $item -Quiet)) { throw "falta no arquivo exportado: $item" }
        }
        Write-Host "arquivo integro e com o que se esperava"

        Passo "Somas SHA256"
        foreach ($f in @($arquivo, "$pasta\linux\rd-agent.bundle")) {
            $h = Get-FileHash -LiteralPath $f -Algorithm SHA256
            "$($h.Hash)  $(Split-Path $f -Leaf)" | Add-Content -Encoding ascii "$pasta\SHA256.txt"
        }
        $resumo = @("Copia terminada em $(Get-Date -Format 'yyyy-MM-dd HH:mm'); o arquivo do Linux foi lido de volta e conferido.")
        if ($avisos.Count) { $resumo += "AVISOS desta copia:"; $resumo += @($avisos | ForEach-Object { "- $_" }) }
        $resumo | Set-Content -Encoding utf8 "$pasta\COMPLETO.txt"
        Write-Host ""
        if ($avisos.Count) {
            Write-Host "PRONTO, COM AVISOS (estao em $pasta\COMPLETO.txt):" -ForegroundColor Yellow
            foreach ($texto in $avisos) { Write-Host "- $texto" -ForegroundColor Yellow }
        } else {
            Write-Host "PRONTO: copia completa em $pasta" -ForegroundColor Green
        }
        Write-Host "Retire o pendrive somente pelo icone 'Remover hardware com seguranca'."
    } finally {
        [RDCopia.Energia]::SetThreadExecutionState([uint32]2147483648) | Out-Null
    }
} catch {
    Write-Host ""
    Write-Host "PARADO: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Uma pasta sem o arquivo COMPLETO.txt e uma copia incompleta."
    exit 1
}
