# 🗄️ Backup VPS

> Solução de backup incremental, diferencial e full para servidores Linux e Windows — com interface web, suporte a 40+ provedores de nuvem e rede local, notificações Telegram/Discord e restore visual.

![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.0-000000?logo=flask&logoColor=white)
![rclone](https://img.shields.io/badge/rclone-v1.73-3F79AD)
![Bash](https://img.shields.io/badge/Bash-5.2-4EAA25?logo=gnubash&logoColor=white)
![PowerShell](https://img.shields.io/badge/PowerShell-7+-5391FE?logo=powershell&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

---

## ✨ Funcionalidades

- **3 estratégias de backup:** Full, Incremental e Diferencial via `rclone`
- **Linux e Windows:** script Bash (`.sh`) para Linux/macOS e PowerShell (`.ps1`) para Windows Server
- **Múltiplos jobs e destinos:** cada job pode ter fonte, remote e estratégia independentes
- **40+ provedores suportados:** AWS S3, Cloudflare R2, Backblaze B2, Wasabi, GCS, DigitalOcean Spaces, MinIO, SFTP, SMB/CIFS, FTP e muito mais
- **Rede local (LAN):** SFTP/SSH, SMB (Samba, NAS, Windows), FTP — ideal para fileservers e NAS corporativos
- **Retenção configurável por tipo:** dias separados para full, incremental e diferencial
- **Scheduler visual:** agenda cron/Task Scheduler por job, direto na interface
- **Notificações:** Telegram e Discord com status de sucesso/erro
- **GUI web completa:** criar, editar, testar e rodar jobs pelo browser
- **Restore visual:** navegue nos arquivos do remote e baixe qualquer versão
- **Logs em tempo real:** coloridos por nível, com download
- **Import/Export:** `config.yaml` e `.env` para backup ou migração da configuração
- **Lock de execução:** evita jobs paralelos que corrompem dados
- **Debug/Dry-run:** teste qualquer job sem mover dados reais

---

## 🚀 Início Rápido

### Pré-requisitos

- [Docker](https://docs.docker.com/get-docker/) **ou** [Podman](https://podman.io/getting-started/installation) + [podman-compose](https://github.com/containers/podman-compose)
- Git

### Instalação (GUI via Docker)

```bash
git clone https://github.com/seu-usuario/backup-vps.git
cd backup-vps
docker compose up --build
```

Acesse **http://localhost:3000** e siga o guia de 3 passos na home.

### Uso direto — Linux/macOS

```bash
# Instalar dependências
apt install rclone jq  # ou brew install rclone jq

# Rodar um backup
CONFIG_FILE=config/config.yaml bash scripts/backup-vps.sh

# Modo debug (dry-run, sem mover dados)
DEBUG=true CONFIG_FILE=config/config.yaml bash scripts/backup-vps.sh
```

### Uso direto — Windows (PowerShell)

```powershell
# Instalar rclone (via winget ou manual)
winget install Rclone.Rclone

# Rodar um backup
$env:CONFIG_FILE = "config\config.yaml"
.\scripts\backup-vps.ps1

# Modo debug
$env:DEBUG = "true"
.\scripts\backup-vps.ps1
```

---

## 🗂️ Estrutura do Projeto

```
backup-vps/
├── docker-compose.yml
├── nginx/
│   └── default.conf               # Proxy reverso para a GUI
├── app/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app.py                     # Flask — rotas e lógica principal
│   ├── templates/                 # HTML (Jinja2 + Bootstrap 5)
│   └── static/
│       └── style.css
├── scripts/
│   ├── backup-vps.sh              # Bash — Linux/macOS/VPS
│   └── backup-vps.ps1             # PowerShell — Windows Server
├── config/                        # Volume persistente (gerado automaticamente)
│   ├── config.yaml                # Jobs configurados (compartilhado)
│   ├── rclone.conf                # Remotes rclone (compartilhado)
│   └── .env                       # Credenciais de notificação
└── logs/                          # Volume persistente
    └── backup-vps.log
```

> O `config/rclone.conf` é **compartilhado** entre `.sh` e `.ps1` — configure os remotes uma vez, use em qualquer plataforma.

---

## 🖥️ Interface Web

| Tela | Descrição |
|---|---|
| **Dashboard** | Visão geral, stats, guia de setup, teste de conexões sob demanda |
| **Remotes** | Configurar/editar/testar destinos de backup (cloud ou LAN) |
| **Jobs** | Criar/editar jobs com estratégia, schedule, retenção e exclusões |
| **Restore** | Browser visual de arquivos no remote para recuperar versões antigas |
| **Notificações** | Configurar Telegram Bot e/ou Discord Webhook |
| **Logs** | Log em tempo real com syntax highlighting + download |
| **Config** | Import/export de `config.yaml` e `.env` |

---

## ☁️ Provedores Suportados

### S3-Compatible
| Provider | Observação |
|---|---|
| **Amazon S3** | Todas as regiões, incluindo `sa-east-1` 🇧🇷 |
| **Cloudflare R2** | Zero egress fees |
| **Wasabi** | Custo fixo sem taxas de saída |
| **DigitalOcean Spaces** | Multi-região |
| **MinIO** | Self-hosted, ideal para on-premise |

### Object Storage
| Provider | Observação |
|---|---|
| **Backblaze B2** | Muito barato para arquivamento |
| **Google Cloud Storage** | Via Service Account JSON |

### Rede Local / LAN
| Protocolo | Casos de uso |
|---|---|
| **SFTP / SSH** | Qualquer Linux, NAS, VPS |
| **SMB / CIFS** | Windows Share, Samba, Synology, QNAP |
| **FTP** | Servidores legados |

> O rclone suporta mais de 40 provedores. Qualquer remote configurado manualmente via `rclone config` funciona nos jobs.

---

## 📋 Estratégias de Backup

```
remote:bucket/
├── full/
│   └── 2026-03-01/     ← cópia completa de tudo
├── incremental/
│   └── 2026-03-02/     ← só o que mudou desde o último inc (ou full)
└── diferencial/
    └── 2026-03-03/     ← só o que mudou desde o último full
```

| Tipo | Velocidade | Espaço | Restore |
|---|---|---|---|
| **Full** | Lento | Maior | Simples (1 passo) |
| **Diferencial** | Médio | Médio | Full + 1 diff |
| **Incremental** | Rápido | Menor | Full + todos os inc |

---

## 🐧 Linux vs 🪟 Windows — Comparativo dos Scripts

| Recurso | `backup-vps.sh` (Bash) | `backup-vps.ps1` (PowerShell) |
|---|---|---|
| Plataforma | Linux / macOS / WSL | Windows Server / Desktop |
| Config | `config.yaml` via `jq` | `config.yaml` via `ConvertFrom-Yaml` (módulo) |
| rclone.conf | Compartilhado | Compartilhado |
| Lock file | `/tmp/backup-vps.lock` | `$env:TEMP\backup-vps.lock` |
| Notificações | `curl` (Telegram/Discord) | `Invoke-RestMethod` (Telegram/Discord) |
| Logs | `/var/log/backup-vps.log` | `C:\Logs\backup-vps.log` ou `.env` custom |
| Agendamento | `cron` | **Task Scheduler** (schtasks) |
| Instalação rclone | `curl rclone.org/install.sh` | `winget install Rclone.Rclone` |

---

## 🔔 Notificações

**Telegram**
1. Crie um bot com o [@BotFather](https://t.me/BotFather) e copie o token
2. Descubra seu Chat ID com o [@userinfobot](https://t.me/userinfobot)
3. Cole em **Notificações** na interface (ou no `.env`)

**Discord**
1. Canal → Configurações → Integrações → Webhooks → Criar Webhook
2. Copie a URL e cole em **Notificações** (ou no `.env`)

---

## ⚙️ Configuração Manual

`config/config.yaml`:

```yaml
jobs:
  - name: Banco de dados
    source: /var/lib/mysql          # Linux
    remote: s3:meu-bucket/mysql
    mode: incremental               # full | incremental | diferencial
    schedule: "0 2 * * *"          # cron — todo dia às 02:00
    retention:
      full_days: 30
      incremental_days: 7
      diferencial_days: 14

  - name: Arquivos Web
    source: /var/www
    remote: sftp-nas:/backups/www
    mode: diferencial
    schedule: "0 3 * * *"
    retention:
      full_days: 60
      diferencial_days: 30

  - name: Documentos Windows
    source: C:\Users\Shared\Docs    # Windows
    remote: smb-nas:backup/docs
    mode: incremental
    schedule: "0 1 * * *"
    retention:
      full_days: 30
      incremental_days: 7
      diferencial_days: 14
```

`config/.env`:

```env
TELEGRAM_TOKEN="123456:ABC..."
TELEGRAM_CHAT="-100123456789"
DISCORD_WEBHOOK="https://discord.com/api/webhooks/..."
```

---

## 🪟 Agendamento no Windows (Task Scheduler)

```powershell
# Criar tarefa agendada para rodar todo dia às 02:00
$action  = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NonInteractive -File C:\backup-vps\scripts\backup-vps.ps1"
$trigger = New-ScheduledTaskTrigger -Daily -At "02:00"
Register-ScheduledTask `
    -TaskName "BackupVPS" `
    -Action $action `
    -Trigger $trigger `
    -RunLevel Highest `
    -Force
```

---

## 🐳 Podman (Fedora / RHEL)

O projeto é totalmente compatível com Podman. O SELinux requer o sufixo `:z` nos volumes, já configurado no `docker-compose.yml`:

```bash
sudo touch /etc/containers/nodocker  # silencia aviso do Podman
docker compose up --build
```

---

## 🔧 Variáveis de Ambiente

| Variável | Padrão (Linux) | Padrão (Windows) | Descrição |
|---|---|---|---|
| `CONFIG_FILE` | `/config/config.yaml` | `config\config.yaml` | Caminho do arquivo de jobs |
| `ENV_PATH` | `/config/.env` | `config\.env` | Credenciais de notificação |
| `LOG_FILE` | `/var/log/backup-vps.log` | `C:\Logs\backup-vps.log` | Arquivo de log |
| `RCLONE_CONFIG` | `/config/rclone.conf` | `config\rclone.conf` | Config do rclone |
| `DEBUG` | `false` | `false` | `true` = dry-run sem mover dados |

---

## 📦 Roadmap

- [x] Script Bash (Linux) — full, incremental e diferencial
- [x] Script PowerShell (Windows) — mesmos recursos
- [x] Lock de execução paralela
- [x] Notificações Telegram e Discord
- [x] GUI Web com Flask
- [x] Docker Compose (compatível com Podman/SELinux)
- [x] Suporte a 40+ provedores via rclone
- [x] Rede local (SFTP, SMB, FTP)
- [x] Scheduler visual por job
- [x] Import/Export de configuração
- [x] Restore visual (browser de arquivos)
- [x] Logs em tempo real coloridos
- [ ] Autenticação (login/senha) para a GUI
- [ ] Criptografia dos backups (`rclone crypt`)
- [ ] Notificação por e-mail
- [ ] Webhook genérico (n8n, Zapier, etc.)
- [ ] Histórico de execuções persistente em banco

---

## 🤝 Contribuindo

Pull requests são bem-vindos!

```bash
git checkout -b feat/minha-feature
git commit -m "feat: adiciona suporte a X"
git push origin feat/minha-feature
```

---

## 📄 Licença

MIT © 2026 — feito com ☕ e `rclone sync`
