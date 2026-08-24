from django.contrib import admin  # type: ignore

from accounts.models import Company, User

# Register your models here.
admin.site.register(Company)
admin.site.register(User)
