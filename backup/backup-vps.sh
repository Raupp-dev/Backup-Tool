#!/bin/bash
# backup-vps.sh - Multi-job incremental VPS backup com rclone
set -euo pipefail

CONFIG_FILE="${CONFIG_FILE:-/config/config.json}"
LOG_FILE="${LOG_FILE:-/var/log/backup-vps.log}"
DEBUG="${DEBUG:-false}"
LOCK_DIR="/tmp/backup-vps-locks"
mkdir -p "$LOCK_DIR"

log() { echo "$(date '+%Y-%m-%d %H:%M:%S'): $*" | tee -a "$LOG_FILE"; }

notify() {
    local msg="$1"
    log "$msg"
    # curl Telegram / Discord ...
}

validate_job() {
    local name="$1" source="$2" remote="$3"
    if [[ ! -r "$source" ]]; then
        notify "ERRO [$name]: Source não existe: $source"; exit 1
    fi
    rclone lsf "${remote}/" --max-depth 1 >/dev/null 2>&1 || {
        notify "ERRO [$name]: Remote inválido: $remote"; exit 1
    }
}

backup_job() {
    local name="$1" source="$2" remote="$3"
    local retention_days="$4" exclude_file="$5"
    local date; date=$(date +%Y/%m/%d)
    local archive="${remote}/archive/${date}"

    # Fix 2.3: log temporário por job, depois append no principal
    local tmp_log; tmp_log=$(mktemp "/tmp/backup-${name}-XXXXXX.log")

    log "Backup [$name]: $source -> $remote"
    rclone sync "$source" "${remote}/current/" \
        --config /config/rclone.conf \
        --backup-dir "$archive" \
        --exclude-from "${exclude_file}" \
        --log-file "$tmp_log" --log-level INFO --progress --stats 60s

    rclone delete "${remote}/archive/" --min-age "${retention_days}d" --rmdirs

    # Append atômico ao log principal
    cat "$tmp_log" >> "$LOG_FILE"
    rm -f "$tmp_log"
}

main() {
    [[ ! -r "$CONFIG_FILE" ]] && { notify "ERRO: $CONFIG_FILE não encontrado"; exit 1; }
    [[ "$DEBUG" == "true" ]] && log "Debug mode ON"

    # Fix 2.2: leitura segura com jq campo a campo (sem source/eval)
    local num_jobs
    num_jobs=$(jq '.jobs | length' "$CONFIG_FILE")

    for (( i=0; i<num_jobs; i++ )); do
        local name source remote retention_days exclude_file
        name=$(jq -r ".jobs[$i].name"           "$CONFIG_FILE")
        source=$(jq -r ".jobs[$i].source"        "$CONFIG_FILE")
        remote=$(jq -r ".jobs[$i].remote"        "$CONFIG_FILE")
        retention_days=$(jq -r ".jobs[$i].retention.incremental_days // 7" "$CONFIG_FILE")
        exclude_file=$(jq -r ".jobs[$i].exclude_file // \"${CONFIG_FILE%.json}_excludes.txt\"" "$CONFIG_FILE")

        # Fix 2.1: lock por job com flock — impede execução simultânea
        local lock_file="${LOCK_DIR}/${name}.lock"
        (
            flock -n 9 || { log "AVISO [$name]: já em execução, pulando."; exit 0; }
            validate_job "$name" "$source" "$remote"
            if [[ "$DEBUG" == "true" ]]; then
                log "Dry-run [$name]..."
                rclone sync "$source" "${remote}/current/" \
                    --config /config/rclone.conf --dry-run \
                    --log-level DEBUG 2>&1 | tee -a "$LOG_FILE"
            fi
            backup_job "$name" "$source" "$remote" "$retention_days" "$exclude_file"
        ) 9>"$lock_file"
    done

    notify "Todos os jobs concluídos!"
}

main "$@"
