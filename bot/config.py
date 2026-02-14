import os
from typing import Final

BOT_TOKEN: Final[str] = os.getenv("BOT_TOKEN", "8369452002:AAFwhSxPTOnic5M2wYMflQCU3fRWaDd-cM0")
ADMIN_IDS: Final[set[int]] = {835642767, 91063670}

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS
