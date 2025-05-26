import logging
import os
from datetime import time
import asyncio
from zoneinfo import ZoneInfo 
from pprint import pprint
from telegram import Update
from datetime import datetime, timedelta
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
    initialize_database,
    unpaid_user_status
)

from bot.command import (
    start,
    my_referrals,
    leaderboard,
    get_referrals,
    channel_member_updated,
    mark_paid,
    pending_summary,
    check_referral,
    send_excel
    
)

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


from constants import (
    BOT_TOKEN,
    ADMIN_USER_ID
)

dubai_time = ZoneInfo("Asia/Dubai") 


async def send_payout_notification(context):
    print("checking if the notication is working...")
    today = datetime.now().date()
    today_date = today.day - 1
    if today_date != 15:
        print(f"today's date is not {today_date}")
        return
    
    first_day_prev_month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    last_day_prev_month = today.replace(day=1) - timedelta(days=1)
    rows = await unpaid_user_status(first_day_prev_month, last_day_prev_month)
    pprint(rows)
    
    if not rows:
        return

    message = f"📢 <b>Referral Payouts Due - {today.strftime('%B %d')}</b>\n\n"
    for row in rows:
        payout = row["total_referrals"] * 150
        message += (
            f"👤 @{row['username']}\n"
            f"• Referrals: {row['total_referrals']}\n"
            f"• Amount Due: ${payout}\n\n"
        )

    await context.bot.send_message(chat_id=ADMIN_USER_ID, text=message, parse_mode="HTML")

    
    
def main():
    loop = asyncio.get_event_loop()
    loop.run_until_complete(initialize_database())
    
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("myreferrals", my_referrals))
    application.add_handler(CommandHandler("leaderboard", leaderboard))
    application.add_handler(CommandHandler("getreferrals", get_referrals))
    application.add_handler(CommandHandler("mark_paid", mark_paid))
    application.add_handler(CommandHandler("pending_summary", pending_summary))
    application.add_handler(CommandHandler("check_referral", check_referral))
    application.add_handler(CommandHandler("export_users", send_excel))
    
    # Add channel member update handler
    application.add_handler(ChatMemberHandler(channel_member_updated, ChatMemberHandler.CHAT_MEMBER))
    
    job_queue = application.job_queue
    job = job_queue.run_daily(
    send_payout_notification,
    time=time(hour=15, minute=0, tzinfo=dubai_time)
)
    # job = job_queue.run_repeating(
    #     send_payout_notification, interval=300, first=0 
    # )
    logger.info("Scheduled cleanup task to run every 5 minutes.")
    # Start the bot
    application.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
    logger.info("Bot started")