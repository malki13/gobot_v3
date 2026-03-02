from sqlalchemy import String, Integer, Boolean, TIMESTAMP, Text
from sqlalchemy.orm import Mapped, mapped_column
from config.db import Base
from datetime import datetime


class UsuarioRed(Base):
    __tablename__ = "usuarios_gonet"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    identificacion: Mapped[str] = mapped_column(String(20), nullable=True)
    recipient: Mapped[str] = mapped_column(String(50))
    red: Mapped[str] = mapped_column(String(20))
    activo: Mapped[bool] = mapped_column(default=False)
    internal_user: Mapped[int] = mapped_column(Integer, nullable=True)
    channel_id: Mapped[int] = mapped_column(Integer, nullable=True)
    active_date: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    session_id: Mapped[str] = mapped_column(String(30), nullable=True)
    chat_ia: Mapped[str] = mapped_column(Text, nullable=True)
    activo_ia: Mapped[bool] = mapped_column(default=False)
    grupo: Mapped[str] = mapped_column(String(50), nullable=True)
    menu_id: Mapped[str] = mapped_column(String(10))
    bot: Mapped[str] = mapped_column(String(200))
    calificacion: Mapped[str] = mapped_column(String(30), nullable=True)
    otp: Mapped[str] = mapped_column(String(30), nullable=True)
    valido: Mapped[bool] = mapped_column(default=False)
