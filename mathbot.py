
import random
import math

import vk_api
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
from vk_api.keyboard import VkKeyboard, VkKeyboardColor
from PERSONAL_DATA import VK_TOKEN, GROUP_ID

TOKEN = VK_TOKEN
group_id = GROUP_ID

# Состояния пользователей/диалогов
states = {}


def create_keyboard():
    keyboard = VkKeyboard(one_time=False)

    keyboard.add_button("Уравнение", color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    keyboard.add_button("Помощь", color=VkKeyboardColor.SECONDARY)
    keyboard.add_button("Отмена", color=VkKeyboardColor.NEGATIVE)

    return keyboard.get_keyboard()


def main_menu():
    return (
        "Главное меню.\n"
        "Доступные команды:\n"
        "«Уравнение» — решить ax² + bx + c = 0\n"
        "«Помощь» — показать справку\n"
        "«Отмена» — отменить текущий ввод"
    )


def parse_number(text):
    try:
        return float(text.strip().replace(",", "."))
    except (ValueError, AttributeError):
        return None


def format_number(number):
    if number == int(number):
        return str(int(number))
    return f"{number:.6g}"


def solve_equation(a, b, c):
    if a == 0:
        if b == 0:
            if c == 0:
                return "Уравнение имеет бесконечно много решений."
            return "Уравнение не имеет решений."

        x = -c / b
        return f"Это линейное уравнение. Корень: x = {format_number(x)}"

    discriminant = b ** 2 - 4 * a * c

    if discriminant > 0:
        x1 = (-b - math.sqrt(discriminant)) / (2 * a)
        x2 = (-b + math.sqrt(discriminant)) / (2 * a)

        return (
            f"D = {format_number(discriminant)} > 0.\n"
            f"Два действительных корня:\n"
            f"x₁ = {format_number(x1)}\n"
            f"x₂ = {format_number(x2)}"
        )

    if discriminant == 0:
        x = -b / (2 * a)

        return (
            f"D = 0.\n"
            f"Один действительный корень:\n"
            f"x = {format_number(x)}"
        )

    return (
        f"D = {format_number(discriminant)} < 0.\n"
        "Действительных корней нет."
    )


def start_equation(peer_id):
    states[peer_id] = {
        "state": "waiting_a",
        "a": None,
        "b": None,
        "c": None,
    }

    return "Введите коэффициент a.\nДля отмены введите «Отмена»."


def process_message(peer_id, text):
    command = text.strip().lower()

    if command == "начать":
        states.pop(peer_id, None)
        return (
            "Здравствуйте!\n\n"
            "Я помогу решить уравнение ax² + bx + c = 0.\n\n"
            + main_menu()
        )

    if command == "помощь":
        return (
            "Справка:\n"
            "1. Введите «Уравнение».\n"
            "2. Последовательно укажите коэффициенты a, b и c.\n"
            "3. Бот вычислит действительные корни.\n\n"
            "Во время ввода можно использовать команду «Отмена»."
        )

    if command == "отмена":
        states.pop(peer_id, None)
        return "Решение отменено.\n\n" + main_menu()

    if command == "уравнение":
            return start_equation(peer_id)

    if peer_id not in states:
         return (
            "Неизвестная команда. Используйте «Уравнение», "
            "«Помощь» или «Начать»."
        )

    current_state = states[peer_id]["state"]
    value = parse_number(text)

    if value is None:
        if current_state == "waiting_a":
            return "Ошибка: введите число для коэффициента a."
        elif current_state == "waiting_b":
            return "Ошибка: введите число для коэффициента b."
        else:
            return "Ошибка: введите число для коэффициента c."

    if current_state == "waiting_a":
        states[peer_id]["a"] = value
        states[peer_id]["state"] = "waiting_b"
        return "Коэффициент a сохранён. Введите коэффициент b."

    if current_state == "waiting_b":
            states[peer_id]["b"] = value
            states[peer_id]["state"] = "waiting_c"
            return "Коэффициент b сохранён. Введите коэффициент c."

    if current_state == "waiting_c":
            states[peer_id]["c"] = value

            a = states[peer_id]["a"]
            b = states[peer_id]["b"]
            c = states[peer_id]["c"]

            answer = solve_equation(a, b, c)

            # Решение завершено, удаляем состояние пользователя
            states.pop(peer_id, None)

            return (
                f"Уравнение: {format_number(a)}x² "
                f"+ {format_number(b)}x "
                f"+ {format_number(c)} = 0\n\n"
                f"{answer}\n\n"
                "Для нового решения введите «Уравнение»."
            )

        # Защита от неизвестного состояния
    states.pop(peer_id, None)
    return "Состояние сброшено. Введите «Уравнение», чтобы начать заново."

def main():


    vk_session = vk_api.VkApi(token=TOKEN)
    vk = vk_session.get_api()


    longpoll = VkBotLongPoll(vk_session, group_id)

    keyboard = create_keyboard()

    print(f"Бот запущен. ID сообщества: {group_id}")

    for event in longpoll.listen():
        if event.type != VkBotEventType.MESSAGE_NEW:
            continue

        message = event.object.message

        peer_id = message.get("peer_id")
        sender_id = message.get("from_id")
        text = message.get("text") or ""

            # Не отвечаем на собственные сообщения сообщества
        if message.get("out") == 1 or sender_id == -group_id:
            continue

        print(f"peer_id={peer_id}, text={text!r}")

        answer = process_message(peer_id, text)

        vk.messages.send(
                peer_id=peer_id,
                random_id=random.randint(1, 2_147_483_647),
                message=answer,
                keyboard=keyboard,
            )

if __name__ == "__main__":
    main()