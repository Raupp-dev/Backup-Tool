from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from config_manager import load_config, CONFIG_PATH, ENV_PATH
from backup_runner import run_job_async

scheduler = BackgroundScheduler(timezone="America/Sao_Paulo")

def reload_jobs():
    """Remove todos os jobs e recarrega do config.yaml"""
    scheduler.remove_all_jobs()
    config = load_config()
    for job in config.get("jobs", []):
        name     = job.get("name")
        schedule = job.get("schedule")  # cron string: "0 2 * * *"
        if not schedule or not name:
            continue
        scheduler.add_job(
            func=run_job_async,
            trigger=CronTrigger.from_crontab(schedule, timezone="America/Sao_Paulo"),
            args=[name, CONFIG_PATH, ENV_PATH],
            id=f"job_{name}",
            name=name,
            replace_existing=True
        )

def start():
    reload_jobs()
    scheduler.start()

def get_next_runs() -> list:
    return [
        {
            "id":   job.id,
            "name": job.name,
            "next": job.next_run_time.strftime("%Y-%m-%d %H:%M") if job.next_run_time else "—",
            "cron": str(job.trigger)
        }
        for job in scheduler.get_jobs()
    ]
