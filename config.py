import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
LZT_USERNAME = os.getenv("LZT_USERNAME")
LZT_PASSWORD = os.getenv("LZT_PASSWORD")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
