# booking/models.py

from django.db import models
from django.utils import timezone


class User(models.Model):
    ROLE_CHOICES = [
        ('client', 'Клиент'),
        ('manager', 'Менеджер'),
    ]
    username = models.CharField(max_length=50, unique=True, verbose_name='Логин')
    password = models.CharField(max_length=255, verbose_name='Пароль')
    first_name = models.CharField(max_length=50, verbose_name='Имя')
    last_name = models.CharField(max_length=50, verbose_name='Фамилия')
    email = models.EmailField(unique=True, verbose_name='Email')
    phone = models.CharField(max_length=20, blank=True, verbose_name='Телефон')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='client', verbose_name='Роль')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'

    def __str__(self):
        return f'{self.username} ({self.role})'

    def is_manager(self):
        return self.role == 'manager'


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name='Категория')

    class Meta:
        verbose_name = 'Категория'
        verbose_name_plural = 'Категории'
        ordering = ['name']

    def __str__(self):
        return self.name


class Service(models.Model):
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, verbose_name='Категория')
    name = models.CharField(max_length=150, verbose_name='Название')
    description = models.TextField(blank=True, verbose_name='Описание')
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='Цена, руб.')
    duration_min = models.PositiveIntegerField(verbose_name='Длительность, мин.')
    is_active = models.BooleanField(default=True, verbose_name='Активна')

    class Meta:
        verbose_name = 'Услуга'
        verbose_name_plural = 'Услуги'
        ordering = ['category', 'name']

    def __str__(self):
        return f'{self.name} — {self.price} руб.'


class PromoCode(models.Model):
    code = models.CharField(max_length=50, unique=True, verbose_name='Код')
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, verbose_name='Скидка, %')
    valid_until = models.DateField(verbose_name='Действует до')
    max_uses = models.PositiveIntegerField(default=100, verbose_name='Макс. использований')
    used_count = models.PositiveIntegerField(default=0, verbose_name='Использовано')

    class Meta:
        verbose_name = 'Промокод'
        verbose_name_plural = 'Промокоды'

    @property
    def is_valid(self):
        return self.valid_until >= timezone.now().date() and self.used_count < self.max_uses

    def __str__(self):
        return f'{self.code} — {self.discount_percent}%'


class TimeSlot(models.Model):
    slot_date = models.DateField(verbose_name='Дата')
    slot_time = models.TimeField(verbose_name='Время')
    is_available = models.BooleanField(default=True, verbose_name='Свободен')

    class Meta:
        verbose_name = 'Временной слот'
        verbose_name_plural = 'Временные слоты'
        unique_together = ('slot_date', 'slot_time')
        ordering = ['slot_date', 'slot_time']

    def __str__(self):
        return f'{self.slot_date} {self.slot_time}'


class Appointment(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Ожидает'),
        ('confirmed', 'Подтверждена'),
        ('cancelled', 'Отменена'),
    ]
    client = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='Клиент')
    slot = models.OneToOneField(TimeSlot, on_delete=models.PROTECT, verbose_name='Слот')
    promo_code = models.ForeignKey(PromoCode, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='Промокод')
    total_price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='Итого, руб.')
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name='Скидка, руб.')
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='pending', verbose_name='Статус')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Запись'
        verbose_name_plural = 'Записи'
        ordering = ['-created_at']

    def __str__(self):
        return f'Запись #{self.id} — {self.client.username}'


class AppointmentService(models.Model):
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name='items')
    service = models.ForeignKey(Service, on_delete=models.PROTECT)
    price_at_booking = models.DecimalField(max_digits=10, decimal_places=2, verbose_name='Цена на момент записи')

    class Meta:
        unique_together = ('appointment', 'service')

    def __str__(self):
        return f'{self.service.name} — {self.price_at_booking} руб.'
