from fastapi import FastAPI, Depends, HTTPException, Query, BackgroundTasks, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from typing import List
from datetime import date, timedelta, datetime
import calendar
import os
import uuid
import logging
from telegram import Bot

from . import models, schemas
from .database import engine, get_db
from .auth import verify_password, create_access_token, get_current_admin
from .telegram_service import telegram_notifier

# Створення таблиць
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Photo Studio Booking System", version="2.0.0")


async def send_reschedule_notification(
    telegram_user_id: int,
    client_name: str,
    old_date: date,
    old_hour: int,
    new_date: date,
    new_hour: int,
    booking: models.Booking
):
    """Відправити повідомлення клієнту про перенесення бронювання"""
    BOT_TOKEN = os.getenv("BOT_TOKEN")
    if not BOT_TOKEN:
        return
    
    bot = Bot(token=BOT_TOKEN)
    
    # Форматування деталей
    zones = {'light': '☀️ Світла', 'dark': '🌙 Темна', 'both': '✨ Обидві'}
    bgs = {'none': 'Без фону', 'white': '⚪ Білий', 'black': '⚫ Чорний', 'red': '🔴 Червоний'}
    photographers = {'client': '🙋 Ваш фотограф', 'studio': '👨‍💼 Наш фотограф'}
    
    services_info = []
    if booking.people_count:
        services_info.append(f"👥 Людей: {booking.people_count}")
    if booking.zone_choice:
        services_info.append(f"📸 Зона: {zones.get(booking.zone_choice, booking.zone_choice)}")
    if booking.animals_count:
        services_info.append(f"🐾 Тварини: {booking.animals_count}")
    if booking.background_choice:
        services_info.append(f"🎨 Фон: {bgs.get(booking.background_choice, booking.background_choice)}")
    if booking.photographer_choice:
        services_info.append(f"📷 Фотограф: {photographers.get(booking.photographer_choice, booking.photographer_choice)}")
    
    services_summary = "\n".join(services_info) if services_info else "Базові послуги"
    
    message = f"""📅 <b>Ваше бронювання перенесено!</b>

👤 {client_name}

<b>Було:</b>
📆 {old_date.strftime('%d.%m.%Y')}
🕐 {old_hour}:00

<b>Стало:</b>
📆 {new_date.strftime('%d.%m.%Y')}
🕐 {new_hour}:00

━━━━━━━━━━━━━━━━

📋 <b>Деталі бронювання:</b>
{services_summary}

💰 <b>Вартість:</b> {booking.total_price} грн

━━━━━━━━━━━━━━━━

📍 <b>Адреса:</b> м. Бровари, провулок Івана Сокура, 1
📞 <b>Контакт:</b> @clique_admin

Чекаємо на вас! 📸"""
    
    try:
        await bot.send_message(
            chat_id=telegram_user_id,
            text=message,
            parse_mode='HTML'
        )
    except Exception as e:
        logging.error(f"Failed to send reschedule notification: {e}")


async def send_booking_deleted_notification(
    telegram_user_id: int,
    client_name: str,
    booking_date: date,
    deleted_hours = None,
    booking_hour: int = None,
    is_full_cancellation: bool = False
):
    """Відправити повідомлення клієнту про видалення бронювання"""
    BOT_TOKEN = os.getenv("BOT_TOKEN")
    if not BOT_TOKEN:
        return
    
    bot = Bot(token=BOT_TOKEN)
    
    if is_full_cancellation:
        # Видалена вся група
        hours_display = format_hours_display(deleted_hours)
        message = f"""❌ <b>Ваше бронювання скасовано</b>

👤 {client_name}

📅 <b>Дата:</b> {booking_date.strftime('%d.%m.%Y')}
🕐 <b>Час:</b> {hours_display}

━━━━━━━━━━━━━━━━

Ваше бронювання було скасовано адміністратором.

Якщо у вас виникли питання, будь ласка, зв'яжіться з нами:
📞 <b>Контакт:</b> @clique_admin

Будемо раді бачити вас знову! 📸"""
    else:
        # Видалена одна година
        message = f"""⚠️ <b>Зміна в бронюванні</b>

👤 {client_name}

📅 <b>Дата:</b> {booking_date.strftime('%d.%m.%Y')}
🕐 <b>Скасована година:</b> {booking_hour}:00

━━━━━━━━━━━━━━━━

Одну годину вашого бронювання було скасовано адміністратором.

Якщо у вас залишились інші години - вони залишаються активними.

Якщо у вас виникли питання:
📞 <b>Контакт:</b> @clique_admin"""
    
    try:
        await bot.send_message(
            chat_id=telegram_user_id,
            text=message,
            parse_mode='HTML'
        )
    except Exception as e:
        logging.error(f"Failed to send deletion notification: {e}")        


async def send_details_update_notification(
    telegram_user_id: int,
    client_name: str,
    booking: models.Booking
):
    """Відправити повідомлення клієнту про оновлення деталей"""
    BOT_TOKEN = os.getenv("BOT_TOKEN")
    if not BOT_TOKEN:
        return
    
    bot = Bot(token=BOT_TOKEN)
    
    # Форматування деталей
    zones = {'light': '☀️ Світла', 'dark': '🌙 Темна', 'both': '✨ Обidві'}
    bgs = {'none': 'Без фону', 'white': '⚪ Білий', 'black': '⚫ Чорний', 'red': '🔴 Червоний'}
    photographers = {'client': '🙋 Ваш фотограф', 'studio': '👨‍💼 Наш фотограф'}
    
    services_info = []
    if booking.people_count:
        services_info.append(f"👥 Людей: {booking.people_count}")
    if booking.zone_choice:
        services_info.append(f"📸 Зона: {zones.get(booking.zone_choice, booking.zone_choice)}")
    if booking.animals_count:
        services_info.append(f"🐾 Тварини: {booking.animals_count}")
    if booking.background_choice:
        services_info.append(f"🎨 Фон: {bgs.get(booking.background_choice, booking.background_choice)}")
    if booking.photographer_choice:
        services_info.append(f"📷 Фотограф: {photographers.get(booking.photographer_choice, booking.photographer_choice)}")
    
    services_summary = "\n".join(services_info) if services_info else "Базові послуги"
    
    message = f"""📝 <b>Деталі вашого бронювання оновлено!</b>

👤 {client_name}

📅 <b>Дата:</b> {booking.booking_date.strftime('%d.%m.%Y')}
🕐 <b>Час:</b> {booking.booking_hour}:00

━━━━━━━━━━━━━━━━

📋 <b>Оновлені деталі:</b>
{services_summary}

💰 <b>Вартість:</b> {booking.total_price} грн

━━━━━━━━━━━━━━━━

📍 <b>Адреса:</b> м. Бровари, провулок Івана Сокура, 1
📞 <b>Контакт:</b> @clique_admin

Чекаємо на вас! 📸"""
    
    try:
        await bot.send_message(
            chat_id=telegram_user_id,
            text=message,
            parse_mode='HTML'
        )
    except Exception as e:
        logging.error(f"Failed to send details update notification: {e}")


# Статичні файли
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def root():
    """Головна сторінка з календарем (для користувачів)"""
    return FileResponse("static/index.html")

@app.get("/admin")
@app.get("/admin/")
async def admin_page():
    """Сторінка адміністратора"""
    return FileResponse("static/admin.html")

# Admin Authentication
@app.post("/api/admin/login", response_model=schemas.LoginResponse)
def admin_login(login_data: schemas.LoginRequest):
    """Авторизація адміна"""
    if not verify_password(login_data.password):
        raise HTTPException(
            status_code=401,
            detail="Неправильний пароль"
        )
    
    access_token = create_access_token(data={"role": "admin"})
    return schemas.LoginResponse(access_token=access_token)

@app.post("/api/bookings/", response_model=schemas.BookingGroupResponse, status_code=201)
async def create_booking(
    booking: schemas.BookingCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Створити нове бронювання з МНОЖИННИМИ ГОДИНАМИ
    
    Клієнт може обрати декілька годин (наприклад [14, 15, 16])
    Система створить окремий запис для кожної години
    Всі записи будуть зв'язані через booking_group_id
    """
    
    # Перевірити, чи всі обрані години доступні
    for hour in booking.booking_hours:
        existing_booking = db.query(models.Booking).filter(
            models.Booking.booking_date == booking.booking_date,
            models.Booking.booking_hour == hour,
            models.Booking.status.in_(['pending', 'confirmed', 'paid'])
        ).first()
        
        if existing_booking:
            raise HTTPException(
                status_code=400, 
                detail=f"Година {hour}:00 вже зайнята. Оберіть іншу годину."
            )
    
    try:
        # Знайти або створити клієнта
        client = db.query(models.Client).filter(
            models.Client.phone == booking.phone
        ).first()
        
        if not client:
            client = models.Client(name=booking.name, phone=booking.phone)
            db.add(client)
            db.flush()
        else:
            # ✅ Оновити ім'я клієнта якщо воно змінилось
            if client.name != booking.name:
                client.name = booking.name
                db.flush()
        
        # Згенерувати booking_group_id для зв'язку всіх годин
        booking_group_id = str(uuid.uuid4())
        
        # Створити ОКРЕМИЙ запис для КОЖНОЇ години
        booking_ids = []
        
        for hour in booking.booking_hours:
            db_booking = models.Booking(
                client_id=client.id,
                booking_date=booking.booking_date,
                booking_hour=hour,
                booking_group_id=booking_group_id,
                status="pending",
                # Всі послуги однакові для всіх годин
                people_count=booking.people_count,
                zone_choice=booking.zone_choice,
                animals_count=booking.animals_count,
                background_choice=booking.background_choice,
                photographer_choice=booking.photographer_choice,
                total_price=booking.total_price
            )
            db.add(db_booking)
            db.flush()
            booking_ids.append(db_booking.id)
        
        db.commit()
        
        # Створити Telegram deep link (використовуємо ID першого бронювання)
        first_booking_id = booking_ids[0]
        bot_username = os.getenv("BOT_USERNAME", "clique_booking_bot")
        telegram_link = f"https://t.me/{bot_username}?start=booking_{first_booking_id}"

        # Відправити сповіщення адміну (в фоновому режимі)
        hours_display = format_hours_display(booking.booking_hours)
        background_tasks.add_task(
            telegram_notifier.send_new_booking_notification,
            client_name=booking.name,
            client_phone=booking.phone,
            booking_hour=hours_display,
            booking_date=str(booking.booking_date),
            booking_id=first_booking_id,
        )
        
        # Повернути відповідь
        return schemas.BookingGroupResponse(
            booking_group_id=booking_group_id,
            booking_ids=booking_ids,
            hours=booking.booking_hours,
            client_name=booking.name,
            client_phone=booking.phone,
            booking_date=booking.booking_date,
            status="pending",
            people_count=booking.people_count,
            zone_choice=booking.zone_choice,
            animals_count=booking.animals_count,
            background_choice=booking.background_choice,
            photographer_choice=booking.photographer_choice,
            total_price=booking.total_price,
            telegram_link=telegram_link
        )
        
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Одна з обраних годин щойно була заброньована. Спробуйте ще раз."
        )


@app.post("/api/admin/bookings/create", response_model=schemas.BookingGroupResponse, status_code=201)
async def create_admin_booking(
    booking: schemas.BookingCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_admin: dict = Depends(get_current_admin)
):
    """
    Створити нове бронювання через АДМІН-ПАНЕЛЬ
    Автоматично встановлює статус 'confirmed'
    """
    
    # Перевірити, чи всі обрані години доступні
    for hour in booking.booking_hours:
        existing_booking = db.query(models.Booking).filter(
            models.Booking.booking_date == booking.booking_date,
            models.Booking.booking_hour == hour,
            models.Booking.status.in_(['pending', 'confirmed', 'paid'])
        ).first()
        
        if existing_booking:
            raise HTTPException(
                status_code=400, 
                detail=f"Година {hour}:00 вже зайнята. Оберіть іншу годину."
            )
    
    try:
        # Знайти або створити клієнта
        client = db.query(models.Client).filter(
            models.Client.phone == booking.phone
        ).first()
        
        if not client:
            client = models.Client(name=booking.name, phone=booking.phone)
            db.add(client)
            db.flush()
        else:
            # Оновити ім'я клієнта якщо воно змінилось
            if client.name != booking.name:
                client.name = booking.name
                db.flush()
        
        # Згенерувати booking_group_id для зв'язку всіх годин
        booking_group_id = str(uuid.uuid4())
        
        # Створити ОКРЕМИЙ запис для КОЖНОЇ години
        booking_ids = []
        
        for hour in booking.booking_hours:
            db_booking = models.Booking(
                client_id=client.id,
                booking_date=booking.booking_date,
                booking_hour=hour,
                booking_group_id=booking_group_id,
                status="confirmed",  # ← АДМІН створює зі статусом confirmed!
                # Всі послуги однакові для всіх годин
                people_count=booking.people_count,
                zone_choice=booking.zone_choice,
                animals_count=booking.animals_count,
                background_choice=booking.background_choice,
                photographer_choice=booking.photographer_choice,
                total_price=booking.total_price
            )
            db.add(db_booking)
            db.flush()
            booking_ids.append(db_booking.id)
        
        db.commit()
        
        # Створити Telegram deep link (використовуємо ID першого бронювання)
        first_booking_id = booking_ids[0]
        bot_username = os.getenv("BOT_USERNAME", "clique_booking_bot")
        telegram_link = f"https://t.me/{bot_username}?start=booking_{first_booking_id}"
        
        # Відправити сповіщення адміну (в фоновому режимі)
        hours_display = format_hours_display(booking.booking_hours)
        background_tasks.add_task(
            telegram_notifier.send_new_booking_notification,
            client_name=booking.name,
            client_phone=booking.phone,
            booking_hour=hours_display,
            booking_date=str(booking.booking_date),
            booking_id=first_booking_id,
        )
        
        # Повернути відповідь
        return schemas.BookingGroupResponse(
            booking_group_id=booking_group_id,
            booking_ids=booking_ids,
            hours=booking.booking_hours,
            client_name=booking.name,
            client_phone=booking.phone,
            booking_date=booking.booking_date,
            status="confirmed",  # ← Повертаємо confirmed
            people_count=booking.people_count,
            zone_choice=booking.zone_choice,
            animals_count=booking.animals_count,
            background_choice=booking.background_choice,
            photographer_choice=booking.photographer_choice,
            total_price=booking.total_price,
            telegram_link=telegram_link
        )
        
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Одна з обраних годин щойно була заброньована. Спробуйте ще раз."
        )


def format_hours_display(hours: List[int]) -> str:
    """
    Форматувати години для відображення
    [14, 15, 16] → "14:00-17:00"
    [14, 17] → "14:00, 17:00"
    """
    if not hours:
        return ""
    if len(hours) == 1:
        return f"{hours[0]}:00"
    
    # Перевірити чи години підряд
    is_consecutive = all(hours[i] == hours[i-1] + 1 for i in range(1, len(hours)))
    
    if is_consecutive:
        # Показати як діапазон
        return f"{hours[0]}:00-{hours[-1] + 1}:00"
    else:
        # Показати окремо
        return ", ".join(f"{h}:00" for h in hours)

@app.get("/api/bookings/", response_model=List[schemas.BookingResponse])
def get_bookings(
    start_date: date = Query(None),
    end_date: date = Query(None),
    db: Session = Depends(get_db)
):
    """Отримати всі бронювання з фільтрацією по датах"""
    query = db.query(models.Booking)
    
    if start_date:
        query = query.filter(models.Booking.booking_date >= start_date)
    if end_date:
        query = query.filter(models.Booking.booking_date <= end_date)
    
    bookings = query.order_by(
        models.Booking.booking_date,
        models.Booking.booking_hour
    ).all()
    
    return bookings

@app.get("/api/calendar/{year}/{month}", response_model=List[schemas.DayStatusResponse])
def get_month_calendar(
    year: int,
    month: int,
    db: Session = Depends(get_db)
):
    """Отримати статус всіх днів місяця"""
    
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="Місяць повинен бути від 1 до 12")
    
    # Отримати всі дні місяця
    _, num_days = calendar.monthrange(year, month)
    first_day = date(year, month, 1)
    last_day = date(year, month, num_days)
    
    # Отримати всі АКТИВНІ бронювання за місяць
    bookings = db.query(models.Booking).filter(
        models.Booking.booking_date >= first_day,
        models.Booking.booking_date <= last_day,
        models.Booking.status.in_(['pending', 'confirmed', 'paid'])
    ).all()
    
    # Групувати бронювання по датах
    bookings_by_date = {}
    for booking in bookings:
        if booking.booking_date not in bookings_by_date:
            bookings_by_date[booking.booking_date] = []
        bookings_by_date[booking.booking_date].append(booking.booking_hour)
    
    # Робочі години студії
    WORK_HOURS = list(range(9, 22))  # 9-21
    
    # Створити відповідь для кожного дня
    result = []
    for day in range(1, num_days + 1):
        current_date = date(year, month, day)
        booked_hours = bookings_by_date.get(current_date, [])
        available_hours = [h for h in WORK_HOURS if h not in booked_hours]
        
        result.append(schemas.DayStatusResponse(
            date=current_date,
            has_bookings=len(booked_hours) > 0,
            available_hours=available_hours,
            booked_hours=booked_hours
        ))
    
    return result

@app.get("/api/day/{booking_date}", response_model=schemas.DayStatusResponse)
def get_day_status(
    booking_date: date,
    db: Session = Depends(get_db)
):
    """Отримати статус конкретного дня"""
    
    bookings = db.query(models.Booking).filter(
        models.Booking.booking_date == booking_date,
        models.Booking.status.in_(['pending', 'confirmed', 'paid'])
    ).all()
    
    WORK_HOURS = list(range(9, 22))
    booked_hours = [b.booking_hour for b in bookings]
    available_hours = [h for h in WORK_HOURS if h not in booked_hours]
    
    return schemas.DayStatusResponse(
        date=booking_date,
        has_bookings=len(bookings) > 0,
        available_hours=available_hours,
        booked_hours=booked_hours
    )

# ADMIN ENDPOINTS

@app.get("/api/admin/bookings/list")
def get_admin_bookings_list(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
    current_admin: dict = Depends(get_current_admin)
):
    """Отримати список всіх бронювань за період (для адміна)"""
    
    bookings = db.query(models.Booking).filter(
        models.Booking.booking_date >= start_date,
        models.Booking.booking_date <= end_date,
        models.Booking.status.in_(['pending', 'confirmed', 'paid'])
    ).order_by(models.Booking.booking_date, models.Booking.booking_hour).all()
    
    # Форматувати результат
    result = []
    for booking in bookings:
        # Підрахувати години в групі
        hours_in_group = 1
        if booking.booking_group_id:
            hours_in_group = db.query(models.Booking).filter(
                models.Booking.booking_group_id == booking.booking_group_id,
                models.Booking.status.in_(['pending', 'confirmed', 'paid'])
            ).count()
        
        has_discount = hours_in_group >= 3
        
        result.append({
            'id': booking.id,
            'booking_date': booking.booking_date,
            'booking_hour': booking.booking_hour,
            'booking_group_id': booking.booking_group_id,
            'status': booking.status,
            'client': {
                'id': booking.client.id,
                'name': booking.client.name,
                'phone': booking.client.phone
            },
            'people_count': booking.people_count,
            'zone_choice': booking.zone_choice,
            'animals_count': booking.animals_count,
            'background_choice': booking.background_choice,
            'photographer_choice': booking.photographer_choice,
            'total_price': booking.total_price,
            'hours_in_group': hours_in_group,
            'has_discount': has_discount,
            'created_at': booking.created_at
        })
    
    return result

@app.get("/api/admin/day/{booking_date}", response_model=schemas.AdminDayStatusResponse)
@app.get("/api/admin/bookings/{booking_date}", response_model=schemas.AdminDayStatusResponse)
def get_admin_day_status(
    booking_date: date,
    db: Session = Depends(get_db),
    current_admin: dict = Depends(get_current_admin)
):
    """Отримати детальну інформацію про всі бронювання в конкретний день (для адміна)"""
    
    # Отримати всі бронювання на цю дату (включаючи скасовані)
    bookings = db.query(models.Booking).filter(
        models.Booking.booking_date == booking_date
    ).all()
    
    # Підрахувати кількість годин в кожній групі
    group_hours_count = {}
    for booking in bookings:
        if booking.status in ['pending', 'confirmed', 'paid'] and booking.booking_group_id:
            if booking.booking_group_id not in group_hours_count:
                group_hours_count[booking.booking_group_id] = 0
            group_hours_count[booking.booking_group_id] += 1
    
    # Створити словник з інформацією про бронювання
    booking_info = {}
    for booking in bookings:
        if booking.status in ['pending', 'confirmed', 'paid']:
            client = booking.client
            hours_in_group = group_hours_count.get(booking.booking_group_id, 1) if booking.booking_group_id else 1
            has_discount = hours_in_group >= 3
            
            booking_info[booking.booking_hour] = {
                'client_name': client.name,
                'client_phone': client.phone,
                'booking_id': booking.id,
                'booking_group_id': booking.booking_group_id,
                'photographer_choice': booking.photographer_choice,
                'total_price': booking.total_price,
                'hours_in_group': hours_in_group,
                'has_discount': has_discount,
                'status': booking.status
            }
    
    # Створити список для всіх робочих годин
    WORK_HOURS = list(range(9, 22))
    result_bookings = []
    
    for hour in WORK_HOURS:
        if hour in booking_info:
            info = booking_info[hour]
            result_bookings.append(schemas.BookingDetailResponse(
                hour=hour,
                is_booked=True,
                client_name=info['client_name'],
                client_phone=info['client_phone'],
                booking_id=info['booking_id'],
                booking_group_id=info['booking_group_id'],
                photographer_choice=info['photographer_choice'],
                total_price=info['total_price'],
                hours_in_group=info['hours_in_group'],
                has_discount=info['has_discount'],
                status=info['status']
            ))
        else:
            result_bookings.append(schemas.BookingDetailResponse(
                hour=hour,
                is_booked=False
            ))
    
    return schemas.AdminDayStatusResponse(
        date=booking_date,
        has_bookings=len(booking_info) > 0,
        bookings=result_bookings
    )

@app.delete("/api/admin/bookings/{booking_id}")
async def delete_booking(
    booking_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_admin: dict = Depends(get_current_admin)
):
    """Видалити ОДНУ годину бронювання (адмін може видаляти години окремо)"""
    
    booking = db.query(models.Booking).filter(models.Booking.id == booking_id).first()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Бронювання не знайдено")
    
    # Зберегти дані для повідомлення
    client = db.query(models.Client).filter(models.Client.id == booking.client_id).first()
    booking_date = booking.booking_date
    booking_hour = booking.booking_hour
    telegram_user_id = booking.telegram_user_id
    
    db.delete(booking)
    db.commit()
    
    # Відправити повідомлення клієнту
    if telegram_user_id:
        background_tasks.add_task(
            send_booking_deleted_notification,
            telegram_user_id=telegram_user_id,
            client_name=client.name,
            booking_date=booking_date,
            booking_hour=booking_hour,
            is_full_cancellation=False
        )
    
    return {
        "message": "Бронювання видалено",
        "booking_id": booking_id,
        "hour": booking_hour
    }

@app.delete("/api/admin/bookings/group/{booking_group_id}")
async def delete_booking_group(
    booking_group_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_admin: dict = Depends(get_current_admin)
):
    """Видалити ВСЮ ГРУПУ бронювань (всі години)"""
    
    bookings = db.query(models.Booking).filter(
        models.Booking.booking_group_id == booking_group_id
    ).all()
    
    if not bookings:
        raise HTTPException(status_code=404, detail="Група бронювань не знайдена")
    
    # Зберегти дані для повідомлення
    first_booking = bookings[0]
    client = db.query(models.Client).filter(models.Client.id == first_booking.client_id).first()
    booking_date = first_booking.booking_date
    deleted_hours = sorted([b.booking_hour for b in bookings])
    telegram_user_id = first_booking.telegram_user_id
    
    for booking in bookings:
        db.delete(booking)
    
    db.commit()
    
    # Відправити повідомлення клієнту
    if telegram_user_id:
        background_tasks.add_task(
            send_booking_deleted_notification,
            telegram_user_id=telegram_user_id,
            client_name=client.name,
            booking_date=booking_date,
            deleted_hours=deleted_hours,
            is_full_cancellation=True
        )
    
    return {
        "message": "Вся група видалена",
        "booking_group_id": booking_group_id,
        "deleted_hours": deleted_hours,
        "count": len(deleted_hours)
    }


@app.put("/api/admin/bookings/{booking_id}/reschedule")
async def reschedule_booking(
    booking_id: int,
    reschedule_data: schemas.RescheduleBooking,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_admin: dict = Depends(get_current_admin)
):
    """Перенести бронювання на нову дату/час (зберігаючи telegram_user_id)"""
    
    booking = db.query(models.Booking).filter(models.Booking.id == booking_id).first()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Бронювання не знайдено")
    
    # Зберегти старі дані для повідомлення
    old_date = booking.booking_date
    old_hour = booking.booking_hour
    client = db.query(models.Client).filter(models.Client.id == booking.client_id).first()
    
    # Перевірити чи нова година доступна
    if reschedule_data.new_hour is not None:
        new_hour = reschedule_data.new_hour
        check_date = reschedule_data.new_date if reschedule_data.new_date else booking.booking_date
        
        existing = db.query(models.Booking).filter(
            models.Booking.booking_date == check_date,
            models.Booking.booking_hour == new_hour,
            models.Booking.id != booking_id,
            models.Booking.status.in_(['pending', 'confirmed', 'paid'])
        ).first()
        
        if existing:
            raise HTTPException(
                status_code=400,
                detail=f"Година {new_hour}:00 на дату {check_date} вже зайнята"
            )
    
    # Оновити дату та/або час
    if reschedule_data.new_date:
        booking.booking_date = reschedule_data.new_date
    if reschedule_data.new_hour is not None:
        booking.booking_hour = reschedule_data.new_hour
    
    db.commit()
    db.refresh(booking)
    
    # Відправити повідомлення клієнту про перенесення
    if booking.telegram_user_id:
        background_tasks.add_task(
            send_reschedule_notification,
            telegram_user_id=booking.telegram_user_id,
            client_name=client.name,
            old_date=old_date,
            old_hour=old_hour,
            new_date=booking.booking_date,
            new_hour=booking.booking_hour,
            booking=booking
        )
    
    return {
        "message": "Бронювання перенесено",
        "booking_id": booking_id,
        "old_date": str(old_date),
        "old_hour": old_hour,
        "new_date": str(booking.booking_date),
        "new_hour": booking.booking_hour
    }


@app.put("/api/admin/bookings/{booking_id}/details")
async def update_booking_details(
    booking_id: int,
    details_data: schemas.UpdateBookingDetails,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_admin: dict = Depends(get_current_admin)
):
    """Оновити деталі бронювання (фон, зона, к-ть людей тощо)"""
    
    booking = db.query(models.Booking).filter(models.Booking.id == booking_id).first()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Бронювання не знайдено")
    
    client = db.query(models.Client).filter(models.Client.id == booking.client_id).first()
    
    # Оновити ім'я клієнта якщо передано
    if details_data.client_name is not None and details_data.client_name.strip():
        client.name = details_data.client_name.strip()
    # Оновити деталі
    if details_data.people_count is not None:
        booking.people_count = details_data.people_count
    if details_data.zone_choice is not None:
        booking.zone_choice = details_data.zone_choice
    if details_data.animals_count is not None:
        booking.animals_count = details_data.animals_count
    if details_data.background_choice is not None:
        booking.background_choice = details_data.background_choice
    if details_data.photographer_choice is not None:
        booking.photographer_choice = details_data.photographer_choice
    if details_data.total_price is not None:
        booking.total_price = details_data.total_price

    db.refresh(client)
    db.commit()
    db.refresh(booking)
    
    # Відправити повідомлення клієнту про оновлення деталей
    if booking.telegram_user_id:
        background_tasks.add_task(
            send_details_update_notification,
            telegram_user_id=booking.telegram_user_id,
            client_name=client.name,
            booking=booking
        )
    
    return {
        "message": "Деталі бронювання оновлено",
        "booking_id": booking_id,
        "client_name": client.name  # ← ДОДАТИ ЦЕЙ РЯДОК
    }


@app.post("/api/admin/bookings/confirm-payment")
async def confirm_payment_from_admin(
    payment_data: dict,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_admin: dict = Depends(get_current_admin)
):
    """Підтвердити оплату з адмін-панелі"""
    
    booking_id = payment_data.get('booking_id')
    booking_group_id = payment_data.get('booking_group_id')
    
    booking = db.query(models.Booking).filter(models.Booking.id == booking_id).first()
    
    if not booking:
        raise HTTPException(status_code=404, detail="Бронювання не знайдено")
    
    # Знайти всі бронювання в групі
    if booking_group_id:
        bookings = db.query(models.Booking).filter(
            models.Booking.booking_group_id == booking_group_id
        ).all()
    else:
        bookings = [booking]
    
    # Оновити статус всіх бронювань на 'paid'
    for b in bookings:
        b.status = 'paid'
    
    db.commit()
    
    # Відправити повідомлення клієнту
    client = db.query(models.Client).filter(models.Client.id == booking.client_id).first()
    hours = sorted([b.booking_hour for b in bookings])
    
    if booking.telegram_user_id:
        background_tasks.add_task(
            send_payment_confirmed_notification,
            telegram_user_id=booking.telegram_user_id,
            client_name=client.name,
            booking_date=booking.booking_date,
            hours=hours,
            total_price=booking.total_price,
            photographer_choice=booking.photographer_choice
        )
    
    # НОВИЙ КОД - Відправити фотографу якщо студійний фотограф
    if booking.photographer_choice == 'studio':
        PHOTOGRAPHER_ID_STR = os.getenv("PHOTOGRAPHER_ID", "")
        if PHOTOGRAPHER_ID_STR.strip():
            PHOTOGRAPHER_ID = int(PHOTOGRAPHER_ID_STR)
            background_tasks.add_task(
                send_photographer_notification,
                photographer_id=PHOTOGRAPHER_ID,
                client_name=client.name,
                client_phone=client.phone,
                booking_date=booking.booking_date,
                hours=hours,
                total_price=booking.total_price,
                booking=booking
            )

    return {
        "message": "Оплату підтверджено",
        "booking_id": booking_id,
        "status": "paid"
    }


async def send_payment_confirmed_notification(
    telegram_user_id: int,
    client_name: str,
    booking_date: date,
    hours: list,
    total_price: int,
    photographer_choice: str
):
    """Відправити повідомлення клієнту про підтвердження оплати"""
    BOT_TOKEN = os.getenv("BOT_TOKEN")
    if not BOT_TOKEN:
        return
    
    bot = Bot(token=BOT_TOKEN)
    
    hours_display = format_hours_display(hours)
    has_discount = len(hours) >= 3
    
    photographer_contact = ""
    if photographer_choice == 'studio':
        photographer_contact = "\n\n💬 <b>Зв'язатись з фотографом:</b> @yuliiiik_k"
    
    message = f"""✅ <b>Оплату підтверджено!</b>

Ваше бронювання успішно оплачено та підтверджено.

📅 <b>Дата:</b> {booking_date.strftime('%d.%m.%Y')}
🕐 <b>Час:</b> {hours_display} ({len(hours)} год)
💰 <b>Сума:</b> {total_price} грн
{"🎉 <b>Знижка 10% застосована!</b>" if has_discount else ""}

━━━━━━━━━━━━━━━━

📍 <b>Адреса студії:</b>
м. Бровари, Київська область
провулок Івана Сокура, 1

📞 <b>Контакт:</b> @clique_admin{photographer_contact}

Чекаємо на вас! 🎉"""
    
    try:
        await bot.send_message(
            chat_id=telegram_user_id,
            text=message,
            parse_mode='HTML'
        )
    except Exception as e:
        logging.error(f"Failed to send payment confirmation: {e}")


async def send_photographer_notification(
    photographer_id: int,
    client_name: str,
    client_phone: str,
    booking_date: date,
    hours: list,
    total_price: int,
    booking: models.Booking
):
    """Відправити повідомлення фотографу про підтверджене бронювання"""
    BOT_TOKEN = os.getenv("BOT_TOKEN")
    if not BOT_TOKEN:
        return
    
    bot = Bot(token=BOT_TOKEN)
    
    hours_display = format_hours_display(hours)
    has_discount = len(hours) >= 3
    
    # Підготовка інформації про послуги
    services_info = []
    if booking.people_count:
        services_info.append(f"👥 Людей: {booking.people_count}")
    if booking.zone_choice:
        zone_display = {"light": "🌞 Світла", "dark": "🌙 Темна", "both": "🌓 Обидві"}.get(booking.zone_choice, booking.zone_choice)
        services_info.append(f"Зона: {zone_display}")
    if booking.animals_count:
        services_info.append(f"🐾 Тварин: {booking.animals_count}")
    if booking.background_choice and booking.background_choice != 'none':
        bg_display = {"white": "⚪ Білий", "black": "⚫ Чорний", "red": "🔴 Червоний"}.get(booking.background_choice, booking.background_choice)
        services_info.append(f"🎨 Фон: {bg_display}")
    
    services_summary = "\n".join(services_info) if services_info else "Базові послуги"
    discount_info = " (зі знижкою 10%)" if has_discount else ""
    
    telegram_info = ""
    if booking.telegram_user_id:
        try:
            # Спробувати отримати інфо про користувача
            chat = await bot.get_chat(booking.telegram_user_id)
            if chat.username:
                telegram_info = f"\n💬 Telegram: @{chat.username}"
            else:
                telegram_info = f"\n💬 Telegram: <a href='tg://user?id={booking.telegram_user_id}'>Написати клієнту</a>"
        except Exception as e:
            # Якщо не вдалось отримати - просто посилання
            telegram_info = f"\n💬 Telegram: <a href='tg://user?id={booking.telegram_user_id}'>Написати клієнту</a>"
    
    message = f"""✅ <b>Оплата підтверджена!</b>

📸 <b>Ваша фотосесія:</b>

📅 Дата: {booking_date.strftime('%d.%m.%Y')}
🕐 Час: {hours_display} ({len(hours)} год)

👤 Клієнт: {client_name}
📞 Телефон: {client_phone}{telegram_info}

📋 <b>Деталі:</b>
{services_summary}

💰 Оплату отримано і перевірено{discount_info}

🎯 <b>Будьте готові!</b>
Клієнт чекає на вас у студії в призначений час."""
    
    try:
        await bot.send_message(
            chat_id=photographer_id,
            text=message,
            parse_mode='HTML'
        )
    except Exception as e:
        logging.error(f"Failed to send to photographer: {e}")


@app.post("/api/monobank/webhook")
async def monobank_webhook(request: Request):
    """Webhook від Monobank коли клієнт оплатив"""
    try:
        webhook_data = await request.json()
        logging.info(f"Monobank webhook received: {webhook_data}")
        
        status = webhook_data.get('status')
        reference = webhook_data.get('reference')
        
        if status == 'success':
            booking_id = int(reference)
            db = next(get_db())
            
            try:
                booking = db.query(models.Booking).filter(models.Booking.id == booking_id).first()
                
                if booking:
                    booking.status = 'paid'
                    
                    group_id = booking.booking_group_id
                    if group_id:
                        bookings = db.query(models.Booking).filter(
                            models.Booking.booking_group_id == group_id
                        ).all()
                        for b in bookings:
                            b.status = 'paid'
                    else:
                        bookings = [booking]
                    
                    db.commit()
                    
                    client = db.query(models.Client).filter(models.Client.id == booking.client_id).first()
                    hours = sorted([b.booking_hour for b in bookings])
                    hours_display = format_hours_display(hours)
                    
                    # Підготовка інформації про послуги
                    services_info = []
                    if booking.people_count:
                        services_info.append(f"👥 Людей: {booking.people_count}")
                    if booking.zone_choice:
                        zone_display = {"light": "🌞 Світла", "dark": "🌙 Темна", "both": "🌓 Обидві"}.get(booking.zone_choice, booking.zone_choice)
                        services_info.append(f"Зона: {zone_display}")
                    if booking.animals_count:
                        services_info.append(f"🐾 Тварин: {booking.animals_count}")
                    if booking.background_choice and booking.background_choice != 'none':
                        services_info.append(f"🎨 Фон: {booking.background_choice}")
                    if booking.photographer_choice:
                        photographer_display = {"studio": "📸 Студійний", "client": "👤 Свій"}.get(booking.photographer_choice, booking.photographer_choice)
                        services_info.append(f"Фотограф: {photographer_display}")
                    
                    services_summary = "\n".join(services_info) if services_info else "Базові послуги"
                    
                    # Перевірка на знижку (3+ години)
                    has_discount = len(hours) >= 3
                    discount_info = "\n🎉 <b>Застосовано знижку за 3+ години!</b>" if has_discount else ""
                    
                    BOT_TOKEN = os.getenv("BOT_TOKEN")
                    if BOT_TOKEN:
                        bot = Bot(token=BOT_TOKEN)
                        
                        # 1. Відправити клієнту (якщо є telegram_user_id)
                        if booking.telegram_user_id:
                            client_message = f"""✅ <b>Оплата отримана!</b>

Дякуємо! Ваше бронювання підтверджено.

📅 <b>Дата:</b> {booking.booking_date.strftime('%d.%m.%Y')}
🕐 <b>Час:</b> {hours_display} ({len(hours)} год)

💰 <b>Оплачено:</b> {booking.total_price} грн{discount_info}

━━━━━━━━━━━━━━━━

📍 <b>Адреса студії:</b>
м. Бровари, Київська область
провулок Івана Сокура, 1

📞 <b>Контакт:</b> @clique_admin

Чекаємо вас! 📸"""
                            
                            try:
                                await bot.send_message(
                                    chat_id=booking.telegram_user_id,
                                    text=client_message,
                                    parse_mode='HTML'
                                )
                            except Exception as e:
                                logging.error(f"Failed to send to client: {e}")
                        
                        # 2. Відправити адмінам
                        ADMIN_IDS_STR = os.getenv("TELEGRAM_ADMIN_CHAT_IDS", "")
                        ADMIN_IDS = [int(x.strip()) for x in ADMIN_IDS_STR.split(",") if x.strip()]
                        
                        admin_message = f"""💰 <b>Нова оплата підтверджена!</b>

📅 <b>Дата:</b> {booking.booking_date.strftime('%d.%m.%Y')}
🕐 <b>Час:</b> {hours_display} ({len(hours)} год)

👤 <b>Клієнт:</b> {client.name}
📞 <b>Телефон:</b> {client.phone}

📋 <b>Деталі:</b>
{services_summary}

💰 <b>Сума:</b> {booking.total_price} грн{discount_info}

🔖 <b>Booking ID:</b> {booking_id}
🆔 <b>Group ID:</b> {booking.booking_group_id or 'N/A'}"""
                        
                        for admin_id in ADMIN_IDS:
                            try:
                                await bot.send_message(
                                    chat_id=admin_id,
                                    text=admin_message,
                                    parse_mode='HTML'
                                )
                            except Exception as e:
                                logging.error(f"Failed to send to admin {admin_id}: {e}")
                        
                        # 3. Відправити фотографу (якщо вибрано студійного фотографа)
                        if booking.photographer_choice == 'studio':
                            PHOTOGRAPHER_ID_STR = os.getenv("PHOTOGRAPHER_ID", "")
                            if PHOTOGRAPHER_ID_STR.strip():
                                PHOTOGRAPHER_ID = int(PHOTOGRAPHER_ID_STR)
                                
                                photographer_message = f"""✅ <b>Оплата підтверджена!</b>

📸 <b>Ваша фотосесія:</b>

📅 Дата: {booking.booking_date.strftime('%d.%m.%Y')}
🕐 Час: {hours_display} ({len(hours)} год)

👤 Клієнт: {client.name}
📞 Телефон: {client.phone}

📋 <b>Деталі:</b>
{services_summary}

💰 Оплату отримано і перевірено{discount_info}

🎯 <b>Будьте готові!</b>
Клієнт чекає на вас у студії в призначений час."""
                                
                                try:
                                    await bot.send_message(
                                        chat_id=PHOTOGRAPHER_ID,
                                        text=photographer_message,
                                        parse_mode='HTML'
                                    )
                                except Exception as e:
                                    logging.error(f"Failed to send to photographer: {e}")
                    
                    logging.info(f"Booking #{booking_id} marked as paid via Monobank")
            
            finally:
                db.close()
        
        return {"status": "ok"}
    
    except Exception as e:
        logging.error(f"Monobank webhook error: {e}")
        return {"status": "error", "message": str(e)}