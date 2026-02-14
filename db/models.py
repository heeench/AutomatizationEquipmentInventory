from sqlalchemy import (
    Column, Integer, String, DateTime, Enum, ForeignKey, BigInteger,
)
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime
import enum

Base = declarative_base()

class OperationType(enum.Enum):
    INIT = "INIT"
    IN = "IN"
    OUT = "OUT"
    WRITE_OFF = "WRITE_OFF"

class Cartridge(Base):
    __tablename__ = "cartridges"

    id = Column(Integer, primary_key=True)
    model = Column(String, unique=True, nullable=False)

    operations = relationship("Operation", back_populates="cartridge")
    # Связанные принтеры через таблицу совместимости
    # (один картридж может подходить к нескольким моделям принтеров)
    compatible_printers = relationship("CartridgePrinter", back_populates="cartridge")

class Warehouse(Base):
    __tablename__ = "warehouses"

    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, nullable=False)

class InstallAddress(Base):
    __tablename__ = "install_addresses"

    id = Column(Integer, primary_key=True)
    location = Column(String, unique=True, nullable=False)

class Operation(Base):
    __tablename__ = "operations"

    id = Column(Integer, primary_key=True)
    operation_type = Column(Enum(OperationType), nullable=False)

    cartridge_id = Column(Integer, ForeignKey("cartridges.id"), nullable=False)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id"), nullable=True)
    install_address_id = Column(Integer, ForeignKey("install_addresses.id"), nullable=True)

    quantity = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    comment = Column(String)

    user_id = Column(BigInteger, nullable=True)
    user_name = Column(String, nullable=True)

    cartridge = relationship("Cartridge", back_populates="operations")


class CartridgePrinter(Base):
    """
    Таблица совместимости картриджей и принтеров.
    Хранит список моделей принтеров, к которым подходит конкретный картридж.
    """
    __tablename__ = "cartridge_printers"

    id = Column(Integer, primary_key=True)
    cartridge_id = Column(Integer, ForeignKey("cartridges.id"), nullable=False)
    printer_model = Column(String, nullable=False)

    cartridge = relationship("Cartridge", back_populates="compatible_printers")

from sqlalchemy import UniqueConstraint

class WarehouseStock(Base):
    __tablename__ = "warehouse_stocks"

    id = Column(Integer, primary_key=True)

    warehouse_id = Column(
        Integer, ForeignKey("warehouses.id"), nullable=False
    )
    cartridge_id = Column(
        Integer, ForeignKey("cartridges.id"), nullable=False
    )

    quantity = Column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("warehouse_id", "cartridge_id"),
    )

    warehouse = relationship("Warehouse")
    cartridge = relationship("Cartridge")

