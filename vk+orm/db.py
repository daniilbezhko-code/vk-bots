"""Модели и функции работы с БД (SQLAlchemy ORM).

Все операции с задачами принимают user_id и всегда фильтруют по нему,
поэтому пользователь физически не может получить чужие задачи.
"""
import os
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Integer, String, UniqueConstraint,
    create_engine, func, select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///tasks.db")

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Task(Base):
    __tablename__ = "tasks"
    # Нумерация задач своя у каждого пользователя: 1, 2, 3...
    __table_args__ = (UniqueConstraint("user_id", "number", name="uq_user_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    number: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(String(500))
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class UserState(Base):
    """Текущий шаг диалога (хранится в БД, чтобы пережить перезапуск)."""
    __tablename__ = "user_states"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    state: Mapped[str] = mapped_column(String(32))


def init_db() -> None:
    Base.metadata.create_all(engine)


@contextmanager
def session_scope():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# ---------- Задачи ----------

def add_task(user_id: int, text: str) -> Task:
    with session_scope() as s:
        last = s.scalar(
            select(func.max(Task.number)).where(Task.user_id == user_id)
        ) or 0
        task = Task(user_id=user_id, number=last + 1, text=text)
        s.add(task)
        return task


def get_tasks(user_id: int) -> list[Task]:
    with session_scope() as s:
        return list(s.scalars(
            select(Task).where(Task.user_id == user_id).order_by(Task.number)
        ))


def mark_done(user_id: int, number: int) -> tuple[str, Task | None]:
    """Возвращает ('ok' | 'already' | 'not_found', задача)."""
    with session_scope() as s:
        task = s.scalar(
            select(Task).where(Task.user_id == user_id, Task.number == number)
        )
        if task is None:
            return "not_found", None
        if task.is_done:
            return "already", task
        task.is_done = True
        task.done_at = datetime.utcnow()
        return "ok", task


# ---------- Состояние диалога ----------

def get_state(user_id: int) -> str | None:
    with session_scope() as s:
        row = s.get(UserState, user_id)
        return row.state if row else None


def set_state(user_id: int, state: str | None) -> None:
    with session_scope() as s:
        row = s.get(UserState, user_id)
        if state is None:
            if row:
                s.delete(row)
        elif row:
            row.state = state
        else:
            s.add(UserState(user_id=user_id, state=state))
