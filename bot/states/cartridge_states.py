from aiogram.fsm.state import StatesGroup, State


class AddCartridge(StatesGroup):
    waiting_for_name = State()


class RenameCartridge(StatesGroup):
    waiting_for_old = State()
    waiting_for_new = State()


class DeleteCartridge(StatesGroup):
    waiting_for_model = State()


class CartridgePrinters(StatesGroup):
    waiting_for_model = State()
    waiting_for_printers = State()
