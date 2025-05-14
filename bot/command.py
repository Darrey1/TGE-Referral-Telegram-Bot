import logging
import os
import uuid
import csv
from datetime import datetime
from io import StringIO
import re
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application, 
    CommandHandler, 
    ContextTypes, 
    CallbackQueryHandler,
    ChatMemberHandler
)
from db.database import (
    get_or_create_user,
    get_user_referrals,
    record_referral,
    get_leaderboard,
    get_all_referrals,
    check_notification_threshold,
    update_join_status,
    get_referrer_user_id
)

from constants import (
    PUBLIC_CHANNEL_ID,
    VIP_CHANNEL_ID,
    ADMIN_USER_ID,
    PUBLIC_CHANNEL_USERNAME
)


# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

NOTIFICATION_THRESHOLD = 150

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    
    # Check for referral parameter
    args = context.args
    referred_by = args[0] if args else None
    
    # Get or create user
    user_data = await get_or_create_user(
        user.id, 
        user.username, 
        user.first_name, 
        user.last_name,
        referred_by
    )
    print("code ", user_data['referral_code'])
    # Record referral if applicable
    if referred_by:
        record_success = await record_referral(referred_by, user.id)
        if record_success:
            logger.info(f"User {user.id} was referred by code {referred_by}")
    
    # Create referral link
    referral_link = f"https://t.me/{context.bot.username}?start={user_data['referral_code']}"
    
    # Create inline keyboard for channel links
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("💵JOIN THE GREAT ESCAPE HERE💵", url=f"https://t.me/{PUBLIC_CHANNEL_USERNAME}")],
    ])
    
    # referral_link = f"https://t.me/{PUBLIC_CHANNEL_USERNAME}?start={user_data['referral_code']}"
    
    await update.message.reply_text(
        f"Welcome {user.username or user.first_name} to our Referral Program!\n\n"
        f"<b>Use your unique link and earn rewards for helping your network learn how to copy trade for FREE!</b>\n\n"
        f"Your unique referral link is:\n<code>{referral_link}</code>\n\n"
        f"Share this link with friends. When they join our VIP channel, "
        f"you'll earn rewards!\n\n"
        f"Use /myreferrals to see your referral statistics.\n\n"
        f"<b>Press the button below to join The Great Escape for free!</b>",
        parse_mode = "HTML",
        reply_markup = keyboard
    )
    
    

async def my_referrals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    referrals = await get_user_referrals(user.id)
    
    # Count successful referrals (joined VIP)
    successful_referrals = sum(1 for r in referrals if r['vip_join_timestamp'])
    pending_referrals = len(referrals) - successful_referrals
    
    if not referrals:
        await update.message.reply_text(
            "You haven't referred anyone yet. Use /start to get your referral link!"
        )
        return

    response = f"🎯 Your Referral Stats:\n\n"
    response += f"Total Referrals: {len(referrals)}\n"
    response += f"Successful Referrals: {successful_referrals}\n"
    response += f"Pending Referrals: {pending_referrals}\n\n"
    
    if successful_referrals > 0:
        response += "🏆 Successful Referrals:\n"
        for r in referrals:
            if r['vip_join_timestamp']:
                username = r['username'] or f"{r['first_name']} {r['last_name'] or ''}"
                join_date = r['vip_join_timestamp'].strftime("%Y-%m-%d")
                response += f"- {username} (joined VIP on {join_date})\n"
    
    if pending_referrals > 0:
        response += "\n⏳ Pending Referrals:\n"
        for r in referrals:
            if not r['vip_join_timestamp'] and not r['public_join_timestamp']:
                username = r['username'] or f"{r['first_name']} {r['last_name'] or ''}"
                response += f"- {username} (did not join public and VIP yet)\n"
                
            elif not r['vip_join_timestamp']:
                username = r['username'] or f"{r['first_name']} {r['last_name'] or ''}"
                response += f"- {username} (joined public but not VIP yet)\n"
    
    # Show referral link again
    user_data = await get_or_create_user(user.id)
    referral_link = f"https://t.me/{context.bot.username}?start={user_data['referral_code']}"
    response += f"\nYour referral link:\n<code>{referral_link}</code>"
    
    await update.message.reply_text(response, parse_mode="HTML")
    
    
    

async def leaderboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    leaders = await get_leaderboard(10)
    
    if not leaders:
        await update.message.reply_text("No referrals have been made yet!")
        return
    
    response = "🏆 Top Referrers:\n\n"
    
    for idx, leader in enumerate(leaders):
        username = leader['username'] or f"{leader['first_name']} {leader['last_name'] or ''}"
        response += f"{idx+1}. {username}: {leader['successful_referrals']} successful referrals\n"
    
    await update.message.reply_text(response)
    
    
    
    

async def get_referrals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    
    if user.id != ADMIN_USER_ID:
        await update.message.reply_text("Sorry, this command is for admins only.")
        return
    
    # Get all referrals
    referrals = await get_all_referrals()
    
    if not referrals:
        await update.message.reply_text("No successful referrals found.")
        return
    
    # Prepare CSV file
    csv_file = StringIO()
    writer = csv.writer(csv_file)
    writer.writerow([
        'Referrer ID', 'Referrer Username', 'Referrer Name',
        'Referred ID', 'Referred Username', 'Referred Name',
        'Public Join Date', 'VIP Join Date'
    ])
    
    for r in referrals:
        referrer_name = f"{r['referrer_first_name'] or ''} {r['referrer_last_name'] or ''}".strip()
        referred_name = f"{r['referred_first_name'] or ''} {r['referred_last_name'] or ''}".strip()
        
        writer.writerow([
            r['referrer_id'],
            r['referrer_username'] or '',
            referrer_name,
            r['referred_id'],
            r['referred_username'] or '',
            referred_name,
            r['public_join_timestamp'].strftime("%Y-%m-%d %H:%M:%S") if r['public_join_timestamp'] else '',
            r['vip_join_timestamp'].strftime("%Y-%m-%d %H:%M:%S") if r['vip_join_timestamp'] else ''
        ])
    
    # Prepare summary text
    summary = f"📊 Referral Summary:\n\n"
    summary += f"Total Successful Referrals: {len(referrals)}\n\n"
    
    # Group by referrer
    referrer_counts = {}
    for r in referrals:
        referrer_id = r['referrer_id']
        referrer_name = r['referrer_username'] or f"{r['referrer_first_name']} {r['referrer_last_name'] or ''}"
        
        if referrer_id not in referrer_counts:
            referrer_counts[referrer_id] = {'name': referrer_name, 'count': 0}
        
        referrer_counts[referrer_id]['count'] += 1
    
    # Add top referrers to summary
    top_referrers = sorted(referrer_counts.items(), key=lambda x: x[1]['count'], reverse=True)[:5]
    summary += "Top Referrers:\n"
    for referrer_id, data in top_referrers:
        summary += f"- {data['name']}: {data['count']} referrals\n"
    
    # Reset the CSV file pointer to the beginning
    csv_file.seek(0)
    
    # Send CSV file
    await update.message.reply_document(
        document=csv_file,
        filename=f"referrals_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        caption=summary
    )
    
    csv_file.close()
    
    
    
    

# Handle channel member updates
async def channel_member_updated(update: Update, context: ContextTypes.DEFAULT_TYPE):
    print("let check if this will be printed")
    chat = update.chat_member.chat
    user = update.chat_member.new_chat_member.user
    # Skip updates for the bot itself
    if user.is_bot:
        return
    
    channel_type = None
    print(chat.id)
    print(user.id)
    # Determine which channel was joined
    if str(chat.id) == str(PUBLIC_CHANNEL_ID) or chat.username == PUBLIC_CHANNEL_ID:
        channel_type = "public"
    elif str(chat.id) == str(VIP_CHANNEL_ID) or chat.username == VIP_CHANNEL_ID:
        channel_type = "vip"
    else:
        # Not our target channels
        return
    
    # Check if the user joined the channel
    if update.chat_member.new_chat_member.status in ["member", "administrator", "creator"]:
        # Get or create user
        await get_or_create_user(
            user.id, 
            user.username, 
            user.first_name, 
            user.last_name
        )

        
        # Update join status
        await update_join_status(user.id, channel_type)
        
        logger.info(f"User {user.id} joined {channel_type} channel")
        
        # If joined VIP channel, check notification threshold for the referrer
        if channel_type == "vip":
            _id = await get_referrer_user_id(user.id)
            
            if _id:
                referrer_id = _id
                should_notify, count = await check_notification_threshold(referrer_id)
                
                if should_notify:
                    try:
                        await context.bot.send_message(
                            chat_id=referrer_id,
                            text=f"🎉 Congratulations! You've reached {count} successful referrals "
                                 f"and earned ${NOTIFICATION_THRESHOLD}! Contact the admin for your reward."
                        )
                        try:
                            reward_user = await context.bot.get_chat_member(VIP_CHANNEL_ID, referrer_id)

                            await context.bot.send_message(
                                chat_id=ADMIN_USER_ID,
                                text=(
                                    f"🎉 <b>Referral Milestone Reached!</b>\n\n"
                                    f"👤 User <b>@{reward_user.user.username}</b> has successfully referred <b>{count}</b> users! 🥳\n"
                                    f"🎁 It's time to reward them!"
                                ),
                                parse_mode="HTML"
                            )
                        except Exception as e:
                            raise e

                        logger.info(f"Sent threshold notification to user {referrer_id}")
                    except Exception as e:
                        logger.error(f"Failed to send threshold notification: {e}")
                        
                        
    
    
