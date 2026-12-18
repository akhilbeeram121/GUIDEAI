from django.apps import AppConfig


class JobsConfig(AppConfig):
    name = "apps.jobs"
    label = "jobs"
    verbose_name = "Background jobs"

    def ready(self) -> None:
        # Register job handlers declared by other apps.
        from apps.jobs import registry

        registry.autodiscover()
