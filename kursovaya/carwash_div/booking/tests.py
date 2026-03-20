from django.test import TestCase, Client
from django.utils import timezone
from datetime import date, timedelta
from .models import User, Category, Service, TimeSlot, PromoCode, Appointment


class MainTests(TestCase):

    def test_tk01_register_new_user(self):
        """ТК-01: Регистрация нового пользователя"""
        # Шаг 1: Открыть /register/
        # Шаг 2: Ввести имя, email, пароль, телефон
        response = self.client.post("/register/", {
            "username": "newuser",
            "email": "new@test.com",
            "password": "pass123",
            "first_name": "Иван",
            "last_name": "Петров",
            "phone": "+79991234567",
        })

        # Шаг 3: Нажать «Зарегистрироваться»
        # Ожидаемый результат: редирект на /services/
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, "/services/")

        # Проверка: пользователь создан в БД
        user = User.objects.filter(username="newuser").first()
        self.assertIsNotNone(user)
        self.assertEqual(user.email, "new@test.com")
        self.assertEqual(user.first_name, "Иван")
        self.assertEqual(user.last_name, "Петров")
        self.assertEqual(user.phone, "+79991234567")
        self.assertEqual(user.role, "client")

        # Проверка: выполнен вход
        self.assertIsNotNone(self.client.session.get('user_id'))
        self.assertEqual(self.client.session['user_id'], user.id)

    def test_tk02_register_duplicate_email(self):
        """ТК-02: Регистрация с уже существующим email"""
        # Предусловия: пользователь с данным email уже зарегистрирован
        User.objects.create(
            username="existinguser",
            password="pass123",
            email="dup@test.com",
            first_name="Существующий",
            last_name="Пользователь",
            role="client"
        )

        # Шаг 1: Открыть /register/
        # Шаг 2: Ввести уже существующий email
        response = self.client.post("/register/", {
            "username": "newuser",
            "email": "dup@test.com",  # уже существующий email
            "password": "pass123",
            "first_name": "Новый",
            "last_name": "Пользователь",
            "phone": "+79991234567",
        })

        # Шаг 3: Нажать «Зарегистрироваться»
        # Ожидаемый результат: форма возвращается с ошибкой валидации
        self.assertEqual(response.status_code, 200)  # форма с ошибкой, не редирект
        self.assertContains(response, "Пользователь с таким email уже существует")

        # Проверка: новый пользователь не создан
        self.assertEqual(User.objects.filter(email="dup@test.com").count(), 1)

        # Проверка: вход не выполнен
        self.assertIsNone(self.client.session.get('user_id'))

    def test_tk03_create_appointment(self):
        """ТК-03: Успешное оформление записи клиентом"""
        # Предусловия: клиент авторизован
        client_user = User.objects.create(
            username="client",
            password="pass123",
            email="client@test.com",
            first_name="Клиент",
            last_name="Иванов",
            role="client"
        )

        # Предусловия: в БД есть активные услуги
        category = Category.objects.create(name="Мойка")
        service = Service.objects.create(
            category=category,
            name="Экспресс-мойка",
            price=500,
            duration_min=30,
            is_active=True
        )

        # Предусловия: в БД есть свободные слоты
        slot = TimeSlot.objects.create(
            slot_date=date.today() + timedelta(days=1),
            slot_time="10:00",
            is_available=True
        )

        # Авторизуем клиента
        client_auth = Client()
        session = client_auth.session
        session['user_id'] = client_user.id
        session.save()

        # Шаг 1: Выбрать услуги на /booking/
        # Шаг 2: Выбрать свободный слот
        # Шаг 3: Нажать «Записаться»
        response = client_auth.post("/booking/", {
            "services": [service.id],
            "slot": slot.id,
        })

        # Ожидаемый результат: редирект на /my-appointments/
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, "/my-appointments/")

        # Проверка: запись создана в БД
        appointment = Appointment.objects.first()
        self.assertIsNotNone(appointment)
        self.assertEqual(appointment.client, client_user)
        self.assertEqual(appointment.total_price, 500)
        self.assertEqual(appointment.status, "pending")

        # Проверка: слот помечен is_available=False
        slot.refresh_from_db()
        self.assertFalse(slot.is_available)

    def test_tk04_apply_promo_code(self):
        """ТК-04: Применение действующего промокода"""
        # Предусловия: в БД есть активный промокод DIV20 со скидкой 20%
        promo = PromoCode.objects.create(
            code="DIV20",
            discount_percent=20,
            valid_until=date.today() + timedelta(days=30),
            max_uses=100,
            used_count=0
        )

        # Шаг 1: На /booking/ ввести код DIV20
        # Шаг 2: Нажать «Применить»
        response = self.client.get("/booking/validate-promo/", {"code": "DIV20"})

        # Ожидаемый результат: AJAX-ответ с valid=true и discount_percent=20
        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertTrue(data["valid"])
        self.assertEqual(data["discount_percent"], 20.0)

        # Дополнительная проверка: итоговая сумма пересчитана
        # (проверяется в представлении booking_view, здесь только API)

        # Проверка недействительного промокода
        response_invalid = self.client.get("/booking/validate-promo/", {"code": "INVALID"})
        self.assertEqual(response_invalid.status_code, 200)
        self.assertFalse(response_invalid.json()["valid"])

    def test_tk05_manager_cannot_book(self):
        """ТК-05: Менеджер не может создать запись"""
        # Предусловия: менеджер авторизован
        manager_user = User.objects.create(
            username="manager",
            password="pass123",
            email="manager@test.com",
            first_name="Менеджер",
            last_name="Сидоров",
            role="manager"
        )

        # Авторизуем менеджера
        manager_client = Client()
        session = manager_client.session
        session['user_id'] = manager_user.id
        session.save()

        # Шаг 1: Открыть /booking/ под учётной записью менеджера
        response = manager_client.get("/booking/")

        # Ожидаемый результат: редирект на страницу менеджера (/manager/appointments/)
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, "/manager/appointments/")

        # Дополнительная проверка: менеджер не может создать запись через POST
        # (даже если попытается отправить данные напрямую)
        category = Category.objects.create(name="Мойка")
        service = Service.objects.create(
            category=category,
            name="Мойка",
            price=500,
            duration_min=30,
            is_active=True
        )
        slot = TimeSlot.objects.create(
            slot_date=date.today() + timedelta(days=1),
            slot_time="10:00",
            is_available=True
        )

        response = manager_client.post("/booking/", {
            "services": [service.id],
            "slot": slot.id,
        })

        # Должен быть редирект, а не создание записи
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, "/manager/appointments/")

        # Проверка: запись не создана
        self.assertEqual(Appointment.objects.count(), 0)

        # Проверка: слот остался свободным
        slot.refresh_from_db()
        self.assertTrue(slot.is_available)