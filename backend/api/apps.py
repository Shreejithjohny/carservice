from django.apps import AppConfig


class ApiConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "api"

    def ready(self):
        from django.conf import settings
        from django.db.backends.signals import connection_created

        from . import public_cache

        public_cache.connect()
        if settings.DB_QUERY_TIMEOUT_MS:
            connection_created.connect(limit_query_time)


def limit_query_time(connection, **kwargs):
    from django.conf import settings

    command = {"postgresql": "SET statement_timeout = %s", "mysql": "SET SESSION max_execution_time = %s"}.get(connection.vendor)
    if command:
        with connection.cursor() as cursor:
            cursor.execute(command, [settings.DB_QUERY_TIMEOUT_MS])
