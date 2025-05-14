import logging
import os
import asyncio
from telegram import Update
from telegram.ext import (
    Application, 
    filters,
    MessageHandler,
    CommandHandler, 
    ContextTypes, 
    CallbackQueryHandler,
    ChatMemberHandler
)
from db.database import (
    initialize_database
)

from bot.command import (
    start,
    my_referrals,
    leaderboard,
    get_referrals,
    channel_member_updated
    
)

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


from constants import (
    BOT_TOKEN
)



    
    
def main():
    loop = asyncio.get_event_loop()
    loop.run_until_complete(initialize_database())
    
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("myreferrals", my_referrals))
    application.add_handler(CommandHandler("leaderboard", leaderboard))
    application.add_handler(CommandHandler("getreferrals", get_referrals))
    
    # Add channel member update handler
    application.add_handler(ChatMemberHandler(channel_member_updated, ChatMemberHandler.CHAT_MEMBER))
    
    # Start the bot
    application.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
    logger.info("Bot started")