from sqlalchemy import String, Integer
from sqlalchemy.orm import Mapped, mapped_column
from config.db import Base


class CalificacionesRed(Base):
    __tablename__ = "usuarios_calificacion"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    identificacion: Mapped[str] = mapped_column(String(250), nullable=True)
    calificacion: Mapped[str] = mapped_column(String(30), nullable=True)
    recipient: Mapped[str] = mapped_column(String(250), nullable=True)
    canal: Mapped[str] = mapped_column(String(250), nullable=True)
    bot: Mapped[str] = mapped_column(String(250), nullable=True)
    internal_user: Mapped[int] = mapped_column(Integer, nullable=True)
