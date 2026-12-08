import logging

from dotenv import load_dotenv

from PERSONAL_DATA import VK_TOKEN, GROUP_ID

load_dotenv()  # должен быть до импорта db (читает DATABASE_URL)

import vk_api
from vk_api.bot_longpoll import VkBotEventType, VkBotLongPoll
from vk_api.keyboard import VkKeyboard, VkKeyboardColor
from vk_api.utils import get_random_id

import db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tasks-bot")

BTN_LIST = "📋 Мои задачи"
BTN_ADD = "➕ Добавить задачу"
BTN_DONE = "✅ Выполнить задачу"
BTN_CANCEL = "Отмена"

STATE_ADDING = "adding"
STATE_DONE = "done"

MAX_TASK_LEN = 500
MAX_MSG_LEN = 4000

HELP = (
    "Привет! Я помогу вести список задач.\n\n"
    "Кнопки внизу или команды:\n"
    "• добавить <текст> — новая задача\n"
    "• список — показать задачи\n"
    "• выполнено <номер> — отметить выполненной"
)


def main_keyboard() -> str:
    kb = VkKeyboard(one_time=False)
    kb.add_button(BTN_LIST, VkKeyboardColor.PRIMARY)
    kb.add_line()
    kb.add_button(BTN_ADD, VkKeyboardColor.POSITIVE)
    kb.add_button(BTN_DONE, VkKeyboardColor.SECONDARY)
    return kb.get_keyboard()


def cancel_keyboard() -> str:
    kb = VkKeyboard(one_time=False)
    kb.add_button(BTN_CANCEL, VkKeyboardColor.NEGATIVE)
    return kb.get_keyboard()


class Bot:
    def __init__(self, token: str, group_id: int):
        self.session = vk_api.VkApi(token=token)
        self.api = self.session.get_api()
        self.longpoll = VkBotLongPoll(self.session, group_id)

    # ---- отправка ----
    def send(self, user_id: int, text: str, keyboard: str | None = None) -> None:
        chunks, cur = [], ""
        for line in text.split("\n"):
            if len(cur) + len(line) + 1 > MAX_MSG_LEN:
                chunks.append(cur)
                cur = ""
            cur += line + "\n"
        chunks.append(cur)

        for i, chunk in enumerate(chunks):
            params = dict(user_id=user_id, message=chunk.strip() or "—",
                          random_id=get_random_id())
            if keyboard and i == len(chunks) - 1:
                params["keyboard"] = keyboard
            self.api.messages.send(**params)

    # ---- действия ----
    def show_list(self, uid: int) -> None:
        tasks = db.get_tasks(uid)
        if not tasks:
            self.send(uid, "Список пуст. Добавьте первую задачу!", main_keyboard())
            return
        active = [t for t in tasks if not t.is_done]
        done = [t for t in tasks if t.is_done]
        lines = []
        if active:
            lines.append("В работе:")
            lines += [f"⬜ {t.number}. {t.text}" for t in active]
        if done:
            if lines:
                lines.append("")
            lines.append("Выполнено:")
            lines += [f"✅ {t.number}. {t.text}" for t in done]
        self.send(uid, "\n".join(lines), main_keyboard())

    def add(self, uid: int, text: str) -> None:
        text = text.strip()
        if not text:
            self.send(uid, "Текст задачи пустой. Напишите, что нужно сделать.",
                      cancel_keyboard())
            return
        if len(text) > MAX_TASK_LEN:
            self.send(uid, f"Слишком длинно (максимум {MAX_TASK_LEN} символов).",
                      cancel_keyboard())
            return
        db.set_state(uid, None)
        task = db.add_task(uid, text)
        self.send(uid, f"Добавлено: №{task.number} — {task.text}", main_keyboard())

    def complete(self, uid: int, raw: str) -> None:
        raw = raw.strip().lstrip("№#")
        if not raw.isdigit():
            self.send(uid, "Нужен номер задачи, например: 2", cancel_keyboard())
            return
        db.set_state(uid, None)
        result, task = db.mark_done(uid, int(raw))
        msg = {
            "ok": f"Готово! Задача №{raw} выполнена ✅",
            "already": f"Задача №{raw} уже выполнена.",
            "not_found": f"Задачи с номером {raw} нет в вашем списке.",
        }[result]
        self.send(uid, msg, main_keyboard())

    # ---- обработка сообщения ----
    def handle(self, uid: int, text: str) -> None:
        text = (text or "").strip()
        low = text.lower()

        # Отмена в любом состоянии
        if low in ("отмена", "/cancel"):
            db.set_state(uid, None)
            self.send(uid, "Отменено.", main_keyboard())
            return

        state = db.get_state(uid)
        if state == STATE_ADDING:
            return self.add(uid, text)
        if state == STATE_DONE:
            return self.complete(uid, text)

        if low in ("начать", "/start", "start", "помощь", "/help", "привет"):
            self.send(uid, HELP, main_keyboard())
        elif low in ("список", "/list", BTN_LIST.lower()):
            self.show_list(uid)
        elif text == BTN_ADD:
            db.set_state(uid, STATE_ADDING)
            self.send(uid, "Напишите текст новой задачи:", cancel_keyboard())
        elif text == BTN_DONE:
            if not [t for t in db.get_tasks(uid) if not t.is_done]:
                self.send(uid, "Нет невыполненных задач.", main_keyboard())
                return
            self.show_list(uid)
            db.set_state(uid, STATE_DONE)
            self.send(uid, "Введите номер выполненной задачи:", cancel_keyboard())
        elif low.startswith(("добавить", "/add")):
            self.add(uid, text.split(maxsplit=1)[1] if " " in text else "")
        elif low.startswith(("выполнено", "готово", "/done")):
            self.complete(uid, text.split(maxsplit=1)[1] if " " in text else "")
        else:
            self.send(uid, "Не понял команду.\n\n" + HELP, main_keyboard())

    def run(self) -> None:
        log.info("Бот запущен")
        for event in self.longpoll.listen():
            if event.type != VkBotEventType.MESSAGE_NEW:
                continue
            msg = event.obj.message
            # Только личные сообщения (не беседы)
            if msg["from_id"] != msg["peer_id"]:
                continue
            try:
                self.handle(msg["from_id"], msg.get("text", ""))
            except Exception:
                log.exception("Ошибка при обработке сообщения")


if __name__ == "__main__":
    db.init_db()
    Bot(token = VK_TOKEN, group_id = GROUP_ID).run()
