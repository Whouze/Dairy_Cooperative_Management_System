from config.settings import settings


class ConfigTime:
    SCHEDULER_API_ENABLED = True
    SCHEDULER_TIMEZONE = settings.SCHEDULER_TIMEZONE
    JOBS = [
        {
            'id': 'laporan_bulanan',
            'func': 'jobs.scheduler:Scheduler.create_laporan_bulanan',
            'trigger': 'cron',
            'day': settings.SCHEDULER_LAPORAN_DAY,
            'hour': settings.SCHEDULER_LAPORAN_HOUR,
            'minute': 0,
        },
        {
            'id': 'supabase_keepalive',
            'func': 'jobs.scheduler:Scheduler.keep_supabase_alive',
            'trigger': 'interval',
            'days': settings.SCHEDULER_KEEPALIVE_DAYS,
        },
    ]
