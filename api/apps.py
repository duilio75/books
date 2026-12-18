from django.apps import AppConfig


class ApiConfig(AppConfig):
    name = 'api'

    def ready(self):
        from common.admin import stay_on_change_page_after_save

        stay_on_change_page_after_save()
