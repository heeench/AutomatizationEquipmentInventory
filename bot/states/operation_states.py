from aiogram.fsm.state import StatesGroup, State


class OperationStates(StatesGroup):
    waiting_for_cartridge = State()
    waiting_for_place = State()          # обычный склад
    waiting_for_quantity = State()       # обычная операция
    waiting_for_comment = State()        # обычный комментарий

    # --- для трансфера ---
    waiting_for_from_warehouse = State()
    waiting_for_to_warehouse = State()
    waiting_for_transfer_quantity = State()
    waiting_for_transfer_comment = State()



