import os
import random

import vk_api
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
from vk_api.keyboard import VkKeyboard, VkKeyboardColor
from PERSONAL_DATA import VK_TOKEN, GROUP_ID

TOKEN = VK_TOKEN
group_id = GROUP_ID


def get_answer(text):

    command = (text or "").strip().lower()

    if command == "привет":
        return "Привет! Рад тебя видеть."
    elif command == "пока":
        return "Пока! До встречи."
    elif command == "помощь":
        return (
            "Доступные команды:\n"
            "«Привет» — поздороваться\n"
            "«Пока» — попрощаться\n"
            "«Помощь» — показать список команд"
        )
    else:
        return (
            "Неизвестная команда. Используйте «Привет», "
            "«Пока» или «Помощь»."
        )


def create_keyboard():
    keyboard = VkKeyboard(one_time=False)


    keyboard.add_button(
        "Привет",
        color=VkKeyboardColor.PRIMARY
    )
    keyboard.add_button(
        "Пока",
        color=VkKeyboardColor.NEGATIVE
    )

    keyboard.add_line()
    keyboard.add_button(
        "Помощь",
        color=VkKeyboardColor.POSITIVE
    )

    return keyboard.get_keyboard()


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
        text = message.get("text") or ""
        sender_id = message.get("from_id")

        # Не отвечаем на собственные сообщения сообщества
        if sender_id == -group_id or message.get("out") == 1:
            continue

        print(f"peer_id={peer_id}, text={text!r}")

        vk.messages.send(
            peer_id=peer_id,
            random_id=random.randint(1, 2_147_483_647),
            message=get_answer(text),
            keyboard=keyboard
        )


if __name__ == "__main__":
    main()