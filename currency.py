import json
#import os
import random
from datetime import datetime, timezone

import requests
import vk_api
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
from vk_api.keyboard import VkKeyboard, VkKeyboardColor
from PERSONAL_DATA import VK_TOKEN, GROUP_ID

TOKEN = VK_TOKEN
group_id = GROUP_ID


API_URL = "https://open.er-api.com/v6/latest"

SUPPORTED_CURRENCIES = {
    "RUB": "₽ Российский рубль",
    "USD": "$ Доллар США",
    "EUR": "€ Евро",
}

# Состояние хранится отдельно для каждого диалога
states = {}


def normalize_text(text):
    return (text or "").strip().lower()


def create_main_keyboard():
    keyboard = VkKeyboard(one_time=False)

    keyboard.add_button(
        "Начать",
        color=VkKeyboardColor.PRIMARY
    )
    keyboard.add_button(
        "Помощь",
        color=VkKeyboardColor.SECONDARY
    )

    keyboard.add_line()

    keyboard.add_button(
        "Отмена",
        color=VkKeyboardColor.NEGATIVE
    )

    return keyboard.get_keyboard()


def create_currency_keyboard():

    keyboard = VkKeyboard(inline=True)

    for index, currency in enumerate(SUPPORTED_CURRENCIES):
        payload = json.dumps(
            {
                "action": "currency",
                "currency": currency,
            },
            ensure_ascii=False,
        )

        keyboard.add_button(
            SUPPORTED_CURRENCIES[currency],
            color=VkKeyboardColor.PRIMARY,
            payload=payload,
        )

        if index == 1:
            keyboard.add_line()

    return keyboard.get_keyboard()


def get_rate(from_currency, to_currency):

    if from_currency == to_currency:
        return 1.0, datetime.now(timezone.utc)

    try:
        response = requests.get(
            f"{API_URL}/{from_currency}",
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()

    except (requests.RequestException, ValueError):
        return None, None

    # Проверяем статус ответа API
    if data.get("result") != "success":
        return None, None

    rates = data.get("rates")

    if not isinstance(rates, dict):
        return None, None

    rate = rates.get(to_currency)

    # Проверяем, что курс существует и положителен
    if not isinstance(rate, (int, float)) or rate <= 0:
        return None, None

    # Время получения ответа нашим ботом
    received_at = datetime.now(timezone.utc)

    return float(rate), received_at


def start_conversion(peer_id):
    states[peer_id] = {
        "state": "waiting_source_currency",
        "source_currency": None,
        "target_currency": None,
    }

    return (
        "Выберите исходную валюту:"
    ), create_currency_keyboard()


def process_command(peer_id, text):
    command = normalize_text(text)

    if command in ("начать", "уравнение"):
        states.pop(peer_id, None)
        return start_conversion(peer_id)

    if command == "помощь":
        return (
            "Я перевожу суммы между валютами.\n\n"
            "Порядок работы:\n"
            "1. Выберите исходную валюту.\n"
            "2. Выберите целевую валюту.\n"
            "3. Введите сумму.\n"
            "4. Я покажу результат и курс.\n\n"
            "Поддерживаются: RUB, USD и EUR.\n"
            "«Отмена» — отменить текущую операцию."
        ), create_main_keyboard()

    if command == "отмена":
        states.pop(peer_id, None)
        return (
            "Операция отменена.\n"
            "Чтобы начать новый перевод, нажмите «Начать»."
        ), create_main_keyboard()

    if peer_id not in states:
        return (
            "Сначала нажмите «Начать». "
            "Для справки используйте команду «Помощь»."
        ), create_main_keyboard()

    current_state = states[peer_id]["state"]

    if current_state == "waiting_amount":
        try:
            amount = float(text.replace(",", ".").replace(" ", ""))
        except (ValueError, AttributeError):
            return (
                "Некорректная сумма.\n"
                "Введите положительное число, например: 1500 или 12.50."
            ), None

        if amount <= 0:
            return (
                "Сумма должна быть положительной. "
                "Введите число больше нуля."
            ), None

        source_currency = states[peer_id]["source_currency"]
        target_currency = states[peer_id]["target_currency"]

        rate, received_at = get_rate(
            source_currency,
            target_currency,
        )

        # Не показываем выдуманный результат,
        # если внешний API недоступен или вернул ошибку.
        if rate is None:
            return (
                "Не удалось получить актуальный курс валют.\n"
                "Внешний сервис временно недоступен. "
                "Попробуйте повторить операцию позже."
            ), create_main_keyboard()

        result = amount * rate

        states.pop(peer_id, None)

        received_at_text = received_at.strftime(
            "%Y-%m-%d %H:%M:%S UTC"
        )

        return (
            f"{amount:.2f} {source_currency} = "
            f"{result:.2f} {target_currency}\n\n"
            f"Курс: 1 {source_currency} = "
            f"{rate:.6f} {target_currency}\n"
            f"Источник: ExchangeRate-API Open Access\n"
            f"https://www.exchangerate-api.com/docs/free\n"
            f"Дата и время получения курса: "
            f"{received_at_text}\n\n"
            "Для нового перевода нажмите «Начать»."
        ), create_main_keyboard()

    return (
        "Используйте кнопки выбора валюты "
        "или команду «Отмена»."
    ), None


def process_currency_payload(peer_id, payload):

    try:
        payload_data = json.loads(payload)
    except (TypeError, json.JSONDecodeError):
        return "Некорректные данные кнопки.", None

    if not isinstance(payload_data, dict):
        return "Некорректные данные кнопки.", None

    if payload_data.get("action") != "currency":
        return "Неизвестное действие кнопки.", None

    currency = payload_data.get("currency")

    if currency not in SUPPORTED_CURRENCIES:
        return "Выбрана неподдерживаемая валюта.", None

    if peer_id not in states:
        return (
            "Сначала нажмите «Начать», "
            "чтобы начать перевод."
        ), create_main_keyboard()

    state = states[peer_id]["state"]

    if state == "waiting_source_currency":
        states[peer_id]["source_currency"] = currency
        states[peer_id]["state"] = "waiting_target_currency"

        return (
            f"Исходная валюта: {currency}.\n"
            "Теперь выберите целевую валюту:"
        ), create_currency_keyboard()

    if state == "waiting_target_currency":
        source_currency = states[peer_id]["source_currency"]

        states[peer_id]["target_currency"] = currency
        states[peer_id]["state"] = "waiting_amount"

        return (
            f"Исходная валюта: {source_currency}\n"
            f"Целевая валюта: {currency}\n\n"
            "Введите сумму положительным числом:"
        ), create_main_keyboard()

    return (
        "Сейчас выбор валюты недоступен. "
        "Нажмите «Начать», чтобы начать заново."
    ), create_main_keyboard()

def send_message(vk, peer_id, text, keyboard=None):
    parameters = {
        "peer_id": peer_id,
        "message": text,
        "random_id": random.randint(0, 2 ** 31 - 1),
    }

    if keyboard is not None:
        parameters["keyboard"] = keyboard

    vk.messages.send(**parameters)


def main():
    if not TOKEN or TOKEN == "ТОКЕН_СООБЩЕСТВА":
        raise RuntimeError(
            "Укажите токен сообщества в переменной окружения VK_TOKEN."
        )

    vk_session = vk_api.VkApi(token=TOKEN)
    vk = vk_session.get_api()


    longpoll = VkBotLongPoll(vk_session, group_id)

    print("Бот запущен.")

    for event in longpoll.listen():
        if event.type != VkBotEventType.MESSAGE_NEW:
            continue

        object_data = event.object

        # В разных версиях vk_api данные могут находиться
        # либо в event.object, либо в event.object.message.
        if isinstance(object_data, dict):
            message_data = object_data.get(
                "message",
                object_data,
            )
        else:
            message_data = object_data

        peer_id = message_data.get("peer_id")
        text = message_data.get("text", "").strip()

        # Payload извлекается именно из MESSAGE_NEW.
        raw_payload = message_data.get("payload")

        if raw_payload:
            if isinstance(raw_payload, dict):
                payload = json.dumps(raw_payload)
            else:
                payload = raw_payload

            answer, keyboard = process_currency_payload(
                peer_id,
                payload,
            )
        else:
            answer, keyboard = process_command(
                peer_id,
                text,
            )

        send_message(vk, peer_id, answer, keyboard)


if __name__ == "__main__":
    main()
