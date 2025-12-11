import requests
from datetime import datetime
from collections import defaultdict, Counter
from transliterate import translit
from telegram import (
    Update, ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)

from db import init_db, add_user, add_order, get_orders_by_user

init_db()

# === Меню ===
main_menu = ReplyKeyboardMarkup(
    [["🌸 Замовити букет", "📦 Переглянути замовлення"],
     ["☁️ Погода", "💱 Обмін валют"],
     ["🔮 Гороскоп", "💡 Рекомендації"],
     ["ℹ️ Про компанію"]],
    resize_keyboard=True
)

bouquet_menu = ReplyKeyboardMarkup(
    [["🌹 Романтичний", "🌻 Весняний", "🌼 Святковий"], ["⬅️ Назад"]],
    resize_keyboard=True
)

zodiac_menu = ReplyKeyboardMarkup(
    [["Aries", "Taurus", "Gemini", "Cancer"],
     ["Leo", "Virgo", "Libra", "Scorpio"],
     ["Sagittarius", "Capricorn", "Aquarius", "Pisces"],
     ["⬅️ Назад"]],
    resize_keyboard=True
)

recommend_person_menu = ReplyKeyboardMarkup(
    [["Коханій", "Мамі"], ["Подрузі", "Колезі"], ["⬅️ Назад"]],
    resize_keyboard=True
)

recommend_reason_menu = ReplyKeyboardMarkup(
    [["День народження", "Побачення"],
     ["Вибачення", "Свято"],
     ["⬅️ Назад"]],
    resize_keyboard=True
)

# === API Keys ===
OWM_API_KEY = "1bc0cb331198cebe74c5f3c8ebaa1a06"
OWM_URL_FORECAST = "https://api.openweathermap.org/data/2.5/forecast"

CURRENCY_API_KEY = "e70864b830e5f11963c11264ea6b5909"
CURRENCY_API_URL = "https://api.currencylayer.com/live"

HOROSCOPE_API_KEY = "cPKtC/x3er16fYINXK3C+w==DXlXUvQ6288cs6nK"
HOROSCOPE_API_URL = "https://api.api-ninjas.com/v1/horoscope"

# === Каталог товарів ===
CATALOG = {
    "romantic": {
        "name": "🌹 Романтичний букет",
        "price": 700,
        "description": "Ідеальний вибір для романтичного побачення ❤️"
    },
    "spring": {
        "name": "🌻 Весняний букет",
        "price": 550,
        "description": "Яскравий та легкий весняний настрій ☀️"
    },
    "holiday": {
        "name": "🌼 Святковий букет",
        "price": 800,
        "description": "Універсальний букет для будь-якого свята 🎉"
    }
}

# === Погода ===
def get_forecast_for_city(city_name: str, days: int = 3):
    try:
        city_translit = translit(city_name, 'uk', reversed=True)
        params = {
            "q": city_translit,
            "appid": OWM_API_KEY,
            "units": "metric",
            "lang": "uk"
        }
        resp = requests.get(OWM_URL_FORECAST, params=params)
        data = resp.json()

        if resp.status_code != 200 or data.get("cod") not in ("200", 200):
            return None

        grouped = defaultdict(list)
        for entry in data["list"]:
            dt = datetime.utcfromtimestamp(entry["dt"])
            date_str = dt.strftime("%d.%m.%Y")
            temp = entry["main"]["temp"]
            wind = entry["wind"]["speed"]
            desc = entry["weather"][0]["description"]
            grouped[date_str].append((temp, wind, desc))

        forecast = []
        for date, records in list(grouped.items())[:days]:
            temps = [t for t, _, _ in records]
            winds = [w for _, w, _ in records]
            descs = [d for _, _, d in records]
            avg_temp = sum(temps) / len(temps)
            avg_wind = sum(winds) / len(winds)
            common_desc = Counter(descs).most_common(1)[0][0].capitalize()
            forecast.append((date, avg_temp, common_desc, avg_wind))

        return forecast
    except Exception as e:
        print("Weather forecast error:", e)
        return None


def format_forecast(forecast, city_name: str):
    msg = f"📅 Прогноз погоди у місті {city_name.capitalize()}:\n\n"
    for date, temp, desc, wind in forecast:
        msg += f"🔹 {date}\n🌡 Температура: {temp:.1f}°C\n☁️ {desc}\n💨 Вітер: {wind:.1f} м/с\n\n"
    return msg


# === Обмін валют ===
def convert_currency(amount, from_currency, to_currency):
    try:
        params = {"access_key": CURRENCY_API_KEY}
        resp = requests.get(CURRENCY_API_URL, params=params)
        data = resp.json()

        if not data.get("success"):
            return None

        quotes = data.get("quotes", {})
        from_currency = from_currency.upper()
        to_currency = to_currency.upper()

        rate_from = 1.0 if from_currency == "USD" else quotes.get(f"USD{from_currency}")
        rate_to = 1.0 if to_currency == "USD" else quotes.get(f"USD{to_currency}")

        if rate_from is None or rate_to is None:
            return None

        usd_amount = amount / rate_from
        return usd_amount * rate_to

    except Exception as e:
        print("Currency conversion error:", e)
        return None


# === Гороскоп ===
def get_horoscope_for_sign(sign: str):
    try:
        params = {"zodiac": sign.lower()}
        headers = {"x-api-key": HOROSCOPE_API_KEY}

        response = requests.get(HOROSCOPE_API_URL, params=params, headers=headers)
        data = response.json()

        if response.status_code != 200 or "horoscope" not in data:
            return None, None

        return data["horoscope"], data.get("date", "сьогодні")

    except Exception:
        return None, None


# === Команди ===
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    add_user(user.id, user.username, user.first_name)

    await update.message.reply_text(
        f"Вітаю, {user.first_name}! 🌷\n"
        f"Я — бот-магазин букетів *FlowerBot*.\n\n"
        f"Щоб переглянути всі можливості — скористайтесь командою */help*.\n\n"
        f"Оберіть дію нижче:",
        reply_markup=main_menu,
        parse_mode="Markdown"
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = (
        "📘 *Доступні команди:*\n\n"
        "/start — запуск бота\n"
        "/help — список команд\n"
        "/catalog — каталог товарів\n"
        "/weather — погода\n"
        "/currency\\_exchange — обмін валют\n"
        "/horoscope — гороскоп\n"
    )
    await update.message.reply_text(msg, parse_mode="MarkdownV2")

# === Команда /weather ===
async def weather_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Введіть назву міста для прогнозу погоди:")
    context.user_data["state"] = "await_city"


# === Команда /currency_exchange ===
async def currency_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Введіть суму у форматі: `100 USD в EUR`")
    context.user_data["state"] = "await_curr"


# === Команда /horoscope ===
async def horoscope_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Оберіть свій знак зодіаку:", reply_markup=zodiac_menu)
    context.user_data["state"] = "await_zodiac"


# === Каталог ===
async def catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton(item["name"], callback_data=key)]
        for key, item in CATALOG.items()
    ]
    await update.message.reply_text(
        "📦 Наш каталог товарів:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

# === Рекомендації букетів ===
def recommend_bouquet(person: str, reason: str):
    # Дуже проста логіка, але працює чудово
    if person in ("Коханій", "Подрузі") and reason in ("Побачення", "Вибачення"):
        return CATALOG["romantic"]

    if person in ("Мамі", "Колезі") and reason == "Свято":
        return CATALOG["holiday"]

    if reason == "День народження":
        return CATALOG["spring"]

    # Якщо нічого не підійшло — нейтральна рекомендація
    return CATALOG["spring"]

async def catalog_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    item = CATALOG.get(query.data)
    if not item:
        return

    text = (
        f"{item['name']}\n\n"
        f"💲 Ціна: {item['price']} грн\n"
        f"ℹ️ Опис: {item['description']}"
    )

    await query.message.reply_text(text)

# === Автовідповіді ===
FAQ = {
    "які товари": "Ми пропонуємо різні букети. Використайте команду /catalog щоб переглянути.",
    "які є товари": "Переглянь каталог: /catalog",
    "товари": "Переглянь каталог: /catalog",
    "букети": "Список букетів: /catalog",
    "як зробити замовлення": "Натисніть '🌸 Замовити букет' у меню.",
    "привіт": "Привіт! 👋 Радий вас бачити!",
    "хай": "Привіт! 👋 Радий вас бачити!",
    "добрий день": "Добрий день! 👋 Радий вас бачити!",
    "добрий вечір": "Добрий вечір! 👋 Радий вас бачити!",
    "скільки коштує": "Ціни вказані у каталозі: /catalog"
}


def detect_faq(text):
    t = text.lower()
    for key, answer in FAQ.items():
        if key in t:
            return answer
    return None


# === Основний хендлер повідомлень ===
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    user_id = update.effective_user.id

    # === FAQ авто-відповіді ===
    faq = detect_faq(text)
    if faq:
        await update.message.reply_text(faq)
        return

    # === Погода ===
    if text == "☁️ Погода":
        await update.message.reply_text("Введіть назву міста:")
        context.user_data["state"] = "await_city"
        return

    if context.user_data.get("state") == "await_city":
        city = text
        forecast = get_forecast_for_city(city, days=5)
        if forecast:
            await update.message.reply_text(format_forecast(forecast, city), reply_markup=main_menu)
        else:
            await update.message.reply_text("Не вдалося отримати прогноз для цього міста.", reply_markup=main_menu)
        context.user_data.pop("state", None)
        return

    # === Обмін валют ===
    if text == "💱 Обмін валют":
        await update.message.reply_text("Введіть у форматі: `100 USD в EUR`")
        context.user_data["state"] = "await_curr"
        return

    if context.user_data.get("state") == "await_curr":
        parts = text.replace(",", ".").upper().split()
        if len(parts) == 4 and parts[2] in ("В", "IN"):
            try:
                amount = float(parts[0])
                from_c = parts[1]
                to_c = parts[3]
                result = convert_currency(amount, from_c, to_c)
                if result:
                    await update.message.reply_text(f"{amount:.2f} {from_c} = {result:.2f} {to_c}", reply_markup=main_menu)
                else:
                    await update.message.reply_text("Помилка конвертації.", reply_markup=main_menu)
            except:
                await update.message.reply_text("Невірний формат.", reply_markup=main_menu)
        else:
            await update.message.reply_text("Приклад: 100 USD в EUR")
        context.user_data.pop("state", None)
        return

    # === Гороскоп ===
    if text == "🔮 Гороскоп":
        await update.message.reply_text("Оберіть знак:", reply_markup=zodiac_menu)
        context.user_data["state"] = "await_zodiac"
        return

    if context.user_data.get("state") == "await_zodiac":
        valid = {
            "aries","taurus","gemini","cancer","leo","virgo",
            "libra","scorpio","sagittarius","capricorn","aquarius","pisces"
        }
        sign = text.lower()
        if sign in valid:
            horoscope, date = get_horoscope_for_sign(sign)
            if horoscope:
                await update.message.reply_text(
                    f"Гороскоп для *{sign.capitalize()}* на {date}:\n{horoscope}",
                    parse_mode="Markdown",
                    reply_markup=main_menu
                )
            else:
                await update.message.reply_text("Гороскоп недоступний.", reply_markup=main_menu)
        else:
            await update.message.reply_text("Невірний знак.")
        context.user_data.pop("state", None)
        return

    # === Рекомендації букетів ===
    if text == "💡 Рекомендації":
        await update.message.reply_text("Кому призначений букет?", reply_markup=recommend_person_menu)
        context.user_data["state"] = "recommend_person"
        return

    # Вибір персони
    if context.user_data.get("state") == "recommend_person":
        person = text
        context.user_data["rec_person"] = person
        await update.message.reply_text("З якого приводу потрібен букет?", reply_markup=recommend_reason_menu)
        context.user_data["state"] = "recommend_reason"
        return

    # Вибір приводу
    if context.user_data.get("state") == "recommend_reason":
        reason = text
        person = context.user_data.get("rec_person")

        item = recommend_bouquet(person, reason)

        msg = (
            f"✨ Рекомендація для *{person.lower()}*, привід: *{reason.lower()}*\n\n"
            f"{item['name']}\n"
            f"💲 Ціна: {item['price']} грн\n"
            f"ℹ️ {item['description']}"
        )

        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=main_menu)
        context.user_data.clear()
        return

    # === Замовлення ===
    if text == "🌸 Замовити букет":
        await update.message.reply_text("Оберіть тип:", reply_markup=bouquet_menu)

    elif text in ["🌹 Романтичний", "🌻 Весняний", "🌼 Святковий"]:
        context.user_data["bouquet"] = text
        await update.message.reply_text("Скільки букетів?")
        context.user_data["state"] = "qty"

    elif context.user_data.get("state") == "qty":
        try:
            qty = int(text)
            context.user_data["qty"] = qty
            await update.message.reply_text("Вкажіть адресу:")
            context.user_data["state"] = "addr"
        except:
            await update.message.reply_text("Введіть число.")

    elif context.user_data.get("state") == "addr":
        addr = text
        b = context.user_data["bouquet"]
        q = context.user_data["qty"]
        add_order(user_id, b, q, addr)
        await update.message.reply_text(
            f"✅ Замовлення оформлено!\nБукет: {b}\nКількість: {q}\nАдреса: {addr}",
            reply_markup=main_menu
        )
        context.user_data.clear()

    elif text == "📦 Переглянути замовлення":
        orders = get_orders_by_user(user_id)
        if not orders:
            await update.message.reply_text("У вас немає замовлень.")
        else:
            msg = "📋 Ваші замовлення:\n\n"
            for i, (b, q, a) in enumerate(orders, start=1):
                msg += f"{i}. {b} — {q} шт.\n📍 {a}\n\n"
            await update.message.reply_text(msg)

    elif text == "ℹ️ Про компанію":
        await update.message.reply_text("🌷 FlowerBot — сервіс доставки букетів.\nПрацюємо щодня з 9:00 до 20:00.")

    elif text == "⬅️ Назад":
        await update.message.reply_text("Головне меню:", reply_markup=main_menu)

    else:
        await update.message.reply_text("Не зовсім розумію 😅\nСкористайтесь меню ⬇️")


# === Запуск бота ===
def main():
    TOKEN = "8383819822:AAFHCx3sAbJMgThexR47eEkcMXmwtWvJEQQ"
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("catalog", catalog))
    app.add_handler(CommandHandler("weather", weather_cmd))
    app.add_handler(CommandHandler("horoscope", horoscope_cmd))
    app.add_handler(CommandHandler("currency_exchange", currency_cmd))

    app.add_handler(CallbackQueryHandler(catalog_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("✅ Бот запущений")
    app.run_polling()


if __name__ == "__main__":
    main()


