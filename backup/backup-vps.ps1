#Requires -Version 5.1
<#
.SYNOPSIS
    Backup script for Windows — equivalente ao backup-vps.sh
.DESCRIPTION
    Usa rclone para sincronizar para destinos remotos (S3, SFTP, SMB etc.)
    Mutex via arquivo .lock  →  equivalente ao flock
    Task Scheduler           →  equivalente ao cron
    Logging nativo PS        →  equivalente ao tee + date
#>

# ──────────────────────────────────────────────
# CONFIGURAÇÃO — edite esta seção
# ──────────────────────────────────────────────
$RCLONE_EXE    = "rclone"                          # ou caminho completo: "C:\rclone\rclone.exe"
$RCLONE_CONFIG = "$PSScriptRoot\config\rclone.conf"

$SOURCE        = "C:\dados\vps"                    # pasta local de origem
$DEST          = "meu-remote:backup/vps"           # destino rclone (remoto configurado no .conf)

$LOG_DIR       = "$PSScriptRoot\logs"
$LOG_FILE      = "$LOG_DIR\backup_$(Get-Date -Format 'yyyy-MM-dd').log"
$LOCK_FILE     = "$env:TEMP\backup-vps.lock"

# Flags extras do rclone (mesmas que você usaria no .sh)
$RCLONE_FLAGS  = @(
    "--config",        $RCLONE_CONFIG,
    "--log-file",      $LOG_FILE,
    "--log-level",     "INFO",
    "--transfers",     "4",
    "--retries",       "3",
    "--retries-sleep", "10s",
    "--contimeout",    "60s",
    "--timeout",       "300s"
    # "--dry-run"      # descomente para testar sem transferir
)

# ──────────────────────────────────────────────
# FUNÇÕES AUXILIARES
# ──────────────────────────────────────────────

function Write-Log {
    param([string]$Message, [string]$Level = "INFO")
    $timestamp = Get-Date -Format "yyyy/MM/dd HH:mm:ss"
    $line = "$timestamp $Level : $Message"
    Write-Host $line
    Add-Content -Path $LOG_FILE -Value $line
}

# Equivalente ao flock -n do bash
function Invoke-Lock {
    if (Test-Path $LOCK_FILE) {
        $existingPid = Get-Content $LOCK_FILE -ErrorAction SilentlyContinue
        $runningProcess = Get-Process -Id $existingPid -ErrorAction SilentlyContinue
        if ($runningProcess) {
            Write-Log "Backup já em execução (PID $existingPid). Abortando." "WARN"
            exit 1
        }
        Write-Log "Lock órfão encontrado (PID $existingPid não existe). Removendo." "WARN"
        Remove-Item $LOCK_FILE -Force
    }
    $PID | Set-Content $LOCK_FILE
    Write-Log "Lock adquirido (PID $PID)"
}

function Remove-Lock {
    if (Test-Path $LOCK_FILE) {
        Remove-Item $LOCK_FILE -Force
        Write-Log "Lock liberado"
    }
}

# ──────────────────────────────────────────────
# MAIN
# ──────────────────────────────────────────────

# Garante que o diretório de logs existe
if (-not (Test-Path $LOG_DIR)) { New-Item -ItemType Directory -Path $LOG_DIR | Out-Null }

# Limpa logs com mais de 30 dias
Get-ChildItem "$LOG_DIR\backup_*.log" |
    Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-30) } |
    Remove-Item -Force

Invoke-Lock

# Garante liberação do lock mesmo em caso de erro
try {
    Write-Log "=========================================="
    Write-Log "Início do backup"
    Write-Log "Origem  : $SOURCE"
    Write-Log "Destino : $DEST"

    # ── Executa o rclone ──────────────────────
    & $RCLONE_EXE sync $SOURCE $DEST @RCLONE_FLAGS
    $exitCode = $LASTEXITCODE

    if ($exitCode -eq 0) {
        Write-Log "Backup concluído com sucesso (exit 0)"
    }
    elseif ($exitCode -eq 9) {
        # exit 9 = nenhuma transferência necessária (tudo já sincronizado)
        Write-Log "Nada a transferir — destino já está atualizado" "INFO"
    }
    else {
        Write-Log "Backup finalizado com erros (exit $exitCode)" "ERROR"
        exit $exitCode
    }

}
catch {
    Write-Log "Exceção não tratada: $_" "ERROR"
    exit 1
}
finally {
    Write-Log "Fim do backup"
    Write-Log "=========================================="
    Remove-Lock
}
