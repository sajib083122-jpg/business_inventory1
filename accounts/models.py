from django.db import models  # type: ignore[reportMissingImports]
from django.contrib.auth.models import AbstractUser  # type: ignore[reportMissingImports]

# Create your models here.

class Company(models.Model):
    name = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class User(AbstractUser):
    ROLE_CHOICES = (
        ('admin', 'Admin'),
        ('manager', 'Manager'),
        ('staff', 'Staff'),
    )
    company = models.ForeignKey(Company, on_delete=models.CASCADE, null=True, related_name='users')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='staff')
    phone_number = models.CharField(max_length=15, blank=True)

    def __str__(self):
        return self.username