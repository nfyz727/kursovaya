# booking/views.py

from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.db import transaction
from django.utils import timezone
from decimal import Decimal

from .models import User, Service, Category, TimeSlot, Appointment, AppointmentService, PromoCode


# ---------- вспомогательная функция: получить текущего пользователя из сессии ----------

def get_current_user(request):
    user_id = request.session.get('user_id')
    if user_id:
        try:
            return User.objects.get(id=user_id)
        except User.DoesNotExist:
            pass
    return None


def login_required_custom(view_func):
    """Декоратор: если не авторизован — на страницу входа."""
    def wrapper(request, *args, **kwargs):
        if not request.session.get('user_id'):
            return redirect('login')
        return view_func(request, *args, **kwargs)
    return wrapper


def manager_required(view_func):
    """Декоратор: только для менеджера."""
    def wrapper(request, *args, **kwargs):
        user = get_current_user(request)
        if not user or not user.is_manager():
            return redirect('service_list')
        return view_func(request, *args, **kwargs)
    return wrapper


# ---------- авторизация ----------

def login_view(request):
    if request.session.get('user_id'):
        return redirect('service_list')

    error = None
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        try:
            user = User.objects.get(username=username, password=password)
            request.session['user_id'] = user.id
            return redirect('service_list')
        except User.DoesNotExist:
            error = 'Неверный логин или пароль.'

    return render(request, 'booking/login.html', {'error': error})


def logout_view(request):
    request.session.flush()
    return redirect('login')


def register_view(request):
    if request.session.get('user_id'):
        return redirect('service_list')

    error = None
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()

        if not username or not password or not email:
            error = 'Заполните все обязательные поля.'
        elif User.objects.filter(username=username).exists():
            error = 'Пользователь с таким логином уже существует.'
        elif User.objects.filter(email=email).exists():
            error = 'Пользователь с таким email уже существует.'
        else:
            user = User.objects.create(
                username=username,
                password=password,
                first_name=first_name,
                last_name=last_name,
                email=email,
                phone=phone,
                role='client',
            )
            request.session['user_id'] = user.id
            return redirect('service_list')

    return render(request, 'booking/register.html', {'error': error})


# ---------- каталог услуг ----------

@login_required_custom
def service_list(request):
    user = get_current_user(request)
    services = Service.objects.filter(is_active=True).select_related('category')
    categories = Category.objects.all()

    cat_id = request.GET.get('category')
    if cat_id:
        services = services.filter(category_id=cat_id)

    return render(request, 'booking/service_list.html', {
        'services': services,
        'categories': categories,
        'selected_cat': cat_id,
        'user': user,
    })


# ---------- оформление записи (только клиент) ----------
@login_required_custom
def booking_view(request):
    user = get_current_user(request)
    if user.is_manager():
        return redirect('manager_appointments')

    error = None
    promo_message = None
    total = Decimal('0')
    subtotal = Decimal('0')
    discount = Decimal('0')
    promo_obj = None

    services = Service.objects.filter(is_active=True).select_related('category')
    today = timezone.now().date()
    available_dates = (
        TimeSlot.objects
        .filter(is_available=True, slot_date__gte=today)
        .values_list('slot_date', flat=True)
        .distinct()
        .order_by('slot_date')[:30]
    )

    # данные из формы (сохраняем между нажатиями)
    selected_date = request.POST.get('date', request.GET.get('date', ''))
    service_ids = request.POST.getlist('services')
    promo_code_str = request.POST.get('promo_code', '').strip()
    action = request.POST.get('action', '')

    # слоты на выбранную дату
    slots = []
    if selected_date:
        try:
            slots = TimeSlot.objects.filter(slot_date=selected_date, is_available=True)
        except Exception:
            selected_date = ''

    # выбранные услуги
    selected_services = []
    if service_ids:
        selected_services = list(Service.objects.filter(id__in=service_ids, is_active=True))
        subtotal = sum(s.price for s in selected_services)
        total = subtotal

    # --- кнопка «Применить промокод» ---
    if action == 'apply_promo':
        if promo_code_str:
            try:
                promo_obj = PromoCode.objects.get(code=promo_code_str)
                if promo_obj.is_valid:
                    discount = subtotal * promo_obj.discount_percent / 100
                    total = subtotal - discount
                    promo_message = f'Промокод применён! Скидка {promo_obj.discount_percent}%'
                else:
                    promo_message = 'Промокод недействителен или исчерпан.'
                    promo_obj = None
            except PromoCode.DoesNotExist:
                promo_message = 'Промокод не найден.'
        else:
            promo_message = 'Введите код промокода.'

    # --- кнопка «Пересчитать» ---
    elif action == 'recalc':
        # просто пересчитываем сумму — ничего дополнительно не делаем
        # если промокод уже был введён — применяем снова
        if promo_code_str:
            try:
                promo_obj = PromoCode.objects.get(code=promo_code_str)
                if promo_obj.is_valid:
                    discount = subtotal * promo_obj.discount_percent / 100
                    total = subtotal - discount
                    promo_message = f'Промокод применён! Скидка {promo_obj.discount_percent}%'
                else:
                    promo_obj = None
            except PromoCode.DoesNotExist:
                promo_obj = None

    # --- кнопка «Записаться» ---
    elif action == 'book':
        slot_id = request.POST.get('slot', '').strip()

        if not service_ids:
            error = 'Выберите хотя бы одну услугу.'
        elif not selected_date:
            error = 'Выберите дату.'
        elif not slot_id:
            error = 'Выберите время записи.'
        else:
            # проверяем промокод если введён
            if promo_code_str:
                try:
                    promo_obj = PromoCode.objects.get(code=promo_code_str)
                    if promo_obj.is_valid:
                        discount = subtotal * promo_obj.discount_percent / 100
                        total = subtotal - discount
                    else:
                        promo_obj = None
                except PromoCode.DoesNotExist:
                    promo_obj = None

            total = subtotal - discount

            try:
                with transaction.atomic():
                    slot = TimeSlot.objects.select_for_update().get(
                        id=slot_id, is_available=True
                    )
                    appt = Appointment.objects.create(
                        client=user,
                        slot=slot,
                        promo_code=promo_obj,
                        total_price=total,
                        discount_amount=discount,
                    )
                    for svc in selected_services:
                        AppointmentService.objects.create(
                            appointment=appt,
                            service=svc,
                            price_at_booking=svc.price,
                        )
                    slot.is_available = False
                    slot.save()

                    if promo_obj:
                        promo_obj.used_count += 1
                        promo_obj.save()

                return redirect('my_appointments')

            except TimeSlot.DoesNotExist:
                error = 'Этот слот уже занят. Выберите другое время.'

    return render(request, 'booking/booking.html', {
        'user': user,
        'services': services,
        'available_dates': available_dates,
        'selected_date': selected_date,
        'slots': slots,
        'selected_services': [str(s.id) for s in selected_services],
        'promo_code_str': promo_code_str,
        'promo_message': promo_message,
        'subtotal': subtotal,
        'discount': discount,
        'total': total,
        'error': error,
    })

# ---------- AJAX: валидация промокода ----------

def validate_promo(request):
    code = request.GET.get('code', '').strip()
    try:
        promo = PromoCode.objects.get(code=code)
        if promo.is_valid:
            return JsonResponse({'valid': True, 'discount_percent': float(promo.discount_percent)})
        return JsonResponse({'valid': False, 'error': 'Промокод недействителен или исчерпан'})
    except PromoCode.DoesNotExist:
        return JsonResponse({'valid': False, 'error': 'Промокод не найден'})


# ---------- мои записи ----------

@login_required_custom
def my_appointments(request):
    user = get_current_user(request)
    appointments = (
        Appointment.objects
        .filter(client=user)
        .select_related('slot', 'promo_code')
        .prefetch_related('items__service')
        .order_by('-created_at')
    )
    return render(request, 'booking/my_appointments.html', {
        'user': user,
        'appointments': appointments,
    })


# ---------- менеджер: список услуг ----------

@login_required_custom
@manager_required
def manager_service_list(request):
    user = get_current_user(request)
    services = Service.objects.select_related('category').order_by('category', 'name')
    return render(request, 'booking/manager_service_list.html', {
        'user': user,
        'services': services,
    })


@login_required_custom
@manager_required
def service_add(request):
    user = get_current_user(request)
    categories = Category.objects.all()
    error  = None

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        description = request.POST.get('description', '').strip()
        price = request.POST.get('price', '').strip()
        duration_min = request.POST.get('duration_min', '').strip()
        category_id = request.POST.get('category')
        is_active = request.POST.get('is_active') == 'on'

        if not name or not price or not duration_min:
            error = 'Заполните все обязательные поля.'
        else:
            try:
                Service.objects.create(
                    name=name,
                    description=description,
                    price=Decimal(price),
                    duration_min=int(duration_min),
                    category_id=category_id or None,
                    is_active=is_active,
                )
                return redirect('manager_services')
            except Exception:
                error = 'Ошибка при сохранении. Проверьте данные.'

    return render(request, 'booking/service_form.html', {
        'user': user,
        'categories': categories,
        'action': 'Добавить услугу',
        'error': error,
    })


@login_required_custom
@manager_required
def service_edit(request, pk):
    user = get_current_user(request)
    service = get_object_or_404(Service, pk=pk)
    categories = Category.objects.all()
    error = None

    if request.method == 'POST':
        service.name  = request.POST.get('name', '').strip()
        service.description = request.POST.get('description', '').strip()
        service.category_id = request.POST.get('category') or None
        service.is_active = request.POST.get('is_active') == 'on'
        try:
            service.price = Decimal(request.POST.get('price', '0'))
            service.duration_min = int(request.POST.get('duration_min', '0'))
            service.save()
            return redirect('manager_services')
        except Exception:
            error = 'Ошибка при сохранении. Проверьте данные.'

    return render(request, 'booking/service_form.html', {
        'user': user,
        'service': service,
        'categories': categories,
        'action': 'Редактировать услугу',
        'error': error,
    })


@login_required_custom
@manager_required
def service_delete(request, pk):
    user    = get_current_user(request)
    service = get_object_or_404(Service, pk=pk)

    # проверяем есть ли связанные записи
    has_appointments = AppointmentService.objects.filter(service=service).exists()

    if request.method == 'POST':
        if has_appointments:
            # есть записи - скрыть
            service.is_active = False
            service.save()
        else:
            # нет записей - удалить
            service.delete()
        return redirect('manager_services')

    return render(request, 'booking/service_confirm_delete.html', {
        'user':             user,
        'service':          service,
        'has_appointments': has_appointments,
    })


# ---------- менеджер: записи клиентов ----------

@login_required_custom
@manager_required
def manager_appointments(request):
    user = get_current_user(request)
    qs = (
        Appointment.objects
        .select_related('client', 'slot', 'promo_code')
        .prefetch_related('items__service')
        .order_by('-created_at')
    )
    filter_date = request.GET.get('date', '')
    if filter_date:
        qs = qs.filter(slot__slot_date=filter_date)

    return render(request, 'booking/manager_appointments.html', {
        'user': user,
        'appointments': qs,
        'filter_date': filter_date,
    })


# ---------- менеджер: промокоды ----------

@login_required_custom
@manager_required
def promo_list(request):
    user = get_current_user(request)
    promos = PromoCode.objects.all().order_by('-id')
    error = None

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add':
            code = request.POST.get('code', '').strip()
            discount_percent = request.POST.get('discount_percent', '').strip()
            valid_until = request.POST.get('valid_until', '').strip()
            max_uses = request.POST.get('max_uses', '100').strip()

            if not code or not discount_percent or not valid_until:
                error = 'Заполните все поля.'
            elif PromoCode.objects.filter(code=code).exists():
                error = 'Промокод с таким кодом уже существует.'
            else:
                try:
                    PromoCode.objects.create(
                        code=code,
                        discount_percent=Decimal(discount_percent),
                        valid_until=valid_until,
                        max_uses=int(max_uses),
                    )
                    return redirect('promo_list')
                except Exception:
                    error = 'Ошибка при сохранении. Проверьте данные.'

        elif action == 'delete':
            promo_id = request.POST.get('promo_id')
            PromoCode.objects.filter(id=promo_id).delete()
            return redirect('promo_list')

    return render(request, 'booking/promo_list.html', {
        'user': user,
        'promos': promos,
        'error': error,
    })
