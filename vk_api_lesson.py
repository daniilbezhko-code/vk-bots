from PERSONAL_DATA import VK_TOKEN, GROUP_ID

import vk_api
import random
from vk_api.bot_longpoll import VkBotLongPoll
from vk_api.bot_longpoll import VkBotEventType


vk_session = vk_api.VkApi(token=VK_TOKEN)
vk = vk_session.get_api()



longpoll = VkBotLongPoll(vk_session, GROUP_ID)

print(f"Бот запущен. ID сообщества: {GROUP_ID}")

for event in longpoll.listen():
    if event.type == VkBotEventType.MESSAGE_NEW:
        # В vk_api данные сообщения находятся в event.object.message
        message = event.object.message

        peer_id = message.get("peer_id")
        text = message.get("text") or ""

        is_outgoing = message.get("out") == 1
        is_from_bot = message.get("from_id") == GROUP_ID

        if is_outgoing or is_from_bot:
            continue
            # Выводим входящее сообщение в консоль.
            # repr позволяет явно увидеть пустую строку: ''
        print(f"peer_id={peer_id}, text={text!r}")

        if text.strip():
            response = f"Эхо: {text}"
        else:
            response = "Эхо: получено сообщение без текста, например только вложение."

        vk.messages.send(
            peer_id=peer_id,
            random_id=random.randint(1, 2_147_483_647),
            message=response,
        )