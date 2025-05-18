import logging
import os
import uuid
import csv
from datetime import datetime, timedelta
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
    get_referrer_user_id,
    mark_as_paid,
    database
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
REFERRAL_REWARD = 150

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
    
    

# async def my_referrals(update: Update, context: ContextTypes.DEFAULT_TYPE):
#     user = update.effective_user
#     referrals = await get_user_referrals(user.id)
    
#     # Count successful referrals (joined VIP)
#     successful_referrals = sum(1 for r in referrals if r['vip_join_timestamp'])
#     pending_referrals = len(referrals) - successful_referrals
    
#     if not referrals:
#         await update.message.reply_text(
#             "You haven't referred anyone yet. Use /start to get your referral link!"
#         )
#         return

#     response = f"🎯 Your Referral Stats:\n\n"
#     response += f"Total Referrals: {len(referrals)}\n"
#     response += f"Successful Referrals: {successful_referrals}\n"
#     response += f"Pending Referrals: {pending_referrals}\n\n"
    
#     if successful_referrals > 0:
#         response += "🏆 Successful Referrals:\n"
#         for r in referrals:
#             if r['vip_join_timestamp']:
#                 username = r['username'] or f"{r['first_name']} {r['last_name'] or ''}"
#                 join_date = r['vip_join_timestamp'].strftime("%Y-%m-%d")
#                 response += f"- {username} (joined VIP on {join_date})\n"
    
#     if pending_referrals > 0:
#         response += "\n⏳ Pending Referrals:\n"
#         for r in referrals:
#             if not r['vip_join_timestamp'] and not r['public_join_timestamp']:
#                 username = r['username'] or f"{r['first_name']} {r['last_name'] or ''}"
#                 response += f"- {username} (did not join public and VIP yet)\n"
                
#             elif not r['vip_join_timestamp']:
#                 username = r['username'] or f"{r['first_name']} {r['last_name'] or ''}"
#                 response += f"- {username} (joined public but not VIP yet)\n"
    
#     # Show referral link again
#     user_data = await get_or_create_user(user.id)
#     referral_link = f"https://t.me/{context.bot.username}?start={user_data['referral_code']}"
#     response += f"\nYour referral link:\n<code>{referral_link}</code>"
    
#     await update.message.reply_text(response, parse_mode="HTML")
    


async def my_referrals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    referrals = await get_user_referrals(user.id)

    if not referrals:
        await update.message.reply_text("You haven't referred anyone yet. Use /start to get your referral link!")
        return

    # Separate into unpaid and paid VIP referrals
    unpaid = []
    paid = []
    pending = []

    for r in referrals:
        if r['vip_join_timestamp']:
            if r['paid_status'] == 'unpaid':
                unpaid.append(r)
            elif r['paid_status'] == 'paid':
                paid.append(r)
        else:
            pending.append(r)

    response = f"🎯 <b>Your Referral Stats:</b>\n\n"
    response += f"Total Referrals: {len(referrals)}\n"
    response += f"Successful Referrals: {len(unpaid) + len(paid)}\n"
    response += f"Pending Referrals: {len(pending)}\n\n"

    # Earnings Summary
    unpaid_total = len(unpaid) * REFERRAL_REWARD
    paid_total = len(paid) * REFERRAL_REWARD

    if unpaid:
        response += f"💰 <b>You have {len(unpaid)} x {REFERRAL_REWARD} = {unpaid_total} in unpaid balance</b>\n"
    if paid:
        response += f"✅ <b>You have been paid {len(paid)} x {REFERRAL_REWARD} = {paid_total} so far - Great Job!</b>\n\n"

    # Show unpaid referrals
    if unpaid:
        response += "\n⏳ <b>Unpaid Referrals:</b>\n"
        for r in unpaid:
            username = r['username'] or f"{r['first_name']} {r['last_name'] or ''}"
            join_date = r['vip_join_timestamp'].strftime("%Y-%m-%d")
            response += f"- {username} (VIP joined: {join_date})\n"

    # Show paid referrals
    if paid:
        response += "\n💸 <b>Paid Referrals:</b>\n"
        for r in paid:
            username = r['username'] or f"{r['first_name']} {r['last_name'] or ''}"
            join_date = r['vip_join_timestamp'].strftime("%Y-%m-%d")
            response += f"- {username} (VIP joined: {join_date})\n"

    # Show pending referrals
    if pending:
        response += "\n⏳ <b>Pending Referrals:</b>\n"
        for r in pending:
            username = r['username'] or f"{r['first_name']} {r['last_name'] or ''}"
            if not r['public_join_timestamp']:
                response += f"- {username} (has not joined public and VIP yet)\n"
            else:
                response += f"- {username} (joined public but not VIP)\n"

    # Referral link
    user_data = await get_or_create_user(user.id)
    referral_link = f"https://t.me/{context.bot.username}?start={user_data['referral_code']}"
    response += f"\n🔗 <b>Your referral link:</b>\n<code>{referral_link}</code>"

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
    


async def mark_paid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id != ADMIN_USER_ID:
        await update.message.reply_text("❌ This command is for admins only.")
        return
    
    # Determine date range for the *previous month*
    today = datetime.now()
    first_day_prev_month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    last_day_prev_month = today.replace(day=1) - timedelta(days=1)

    if len(context.args) != 1:
        await update.message.reply_text("Usage: /mark_paid <user_id | @username>")
        return

    arg = context.args[0].strip().replace("@", "")

    try:
        user_id = int(arg)
        username = None
    except ValueError:
        user_id = None
        username = arg
        
    status = await mark_as_paid(update,
                                user_id,
                                username,
                                first_day_prev_month,
                                last_day_prev_month
                                
        
    )
    if not status:
        return


    await update.message.reply_text(f"✅ Marked referrals from {first_day_prev_month.strftime('%b %d')} to {last_day_prev_month.strftime('%b %d')} as paid for user ID {user_id or username}.")



async def pending_summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id != ADMIN_USER_ID:
        await update.message.reply_text("❌ This command is for admins only.")
        return

    today = datetime.now()
    first_day_this_month = today.replace(day=1)
    last_day_last_month = first_day_this_month - timedelta(days=1)
    first_day_last_month = last_day_last_month.replace(day=1)

    await database.connect()

    # Get all users
    users = await database.fetch_all("SELECT user_id, username, first_name, last_name, referral_code FROM users")

    summary_lines = ["📊 <b>Referral Payout Summary</b>\n"]

    for user in users:
        referral_code = user['referral_code']

        # Paid last month
        last_month_paid_count = await database.fetch_val(
            """
            SELECT COUNT(*) FROM referrals
            WHERE referrer_code = :referral_code
            AND paid_status = 'paid'
            AND vip_join_timestamp BETWEEN :start_date AND :end_date
            """,
            {
                "referral_code": referral_code,
                "start_date": first_day_last_month,
                "end_date": last_day_last_month,
            }
        )

        # Unpaid this month
        this_month_unpaid_count = await database.fetch_val(
            """
            SELECT COUNT(*) FROM referrals
            WHERE referrer_code = :referral_code
            AND paid_status = 'unpaid'
            AND vip_join_timestamp >= :start_date
            """,
            {
                "referral_code": referral_code,
                "start_date": first_day_this_month,
            }
        )

        if last_month_paid_count or this_month_unpaid_count:
            full_name = user['username'] or f"{user['first_name']} {user['last_name'] or ''}"
            last_month_paid_total = last_month_paid_count * REFERRAL_REWARD
            this_month_unpaid_total = this_month_unpaid_count * REFERRAL_REWARD

            summary_lines.append(
                f"👤 <b>@{full_name}</b>\n"
                f"🔁 Paid Last Month: {last_month_paid_count} x {REFERRAL_REWARD} = {last_month_paid_total}\n"
                f"💰 Pending This Month: {this_month_unpaid_count} x {REFERRAL_REWARD} = {this_month_unpaid_total}\n"
            )

    await database.disconnect()

    if len(summary_lines) == 1:
        await update.message.reply_text("No referral activity found for this month or last month.", parse_mode="HTML")
    else:
        response = "\n".join(summary_lines)
        await update.message.reply_text(response, parse_mode="HTML")
 
 


async def check_referral(update: Update, context: ContextTypes.DEFAULT_TYPE):
    
    user = update.effective_user
    if user.id != ADMIN_USER_ID:
        await update.message.reply_text("❌ This command is for admins only.")
        return
    
    
    if not context.args:
        await update.message.reply_text("❗ Usage: /check_referral <user_id | username>")
        return

    arg = context.args[0].strip().replace("@", "")
    identifier = None
    try:
        identifier = int(arg)
    except ValueError:
        identifier = arg

    try:
        await database.connect()

        # Get the referral code of the user
        user_query = """
            SELECT referral_code FROM users
            WHERE user_id = :identifier OR username = :identifier
        """
        user_result = await database.fetch_one(
            query=user_query,
            values={"identifier": identifier}
        )

        if not user_result:
            await update.message.reply_text("❌ User not found.")
            await database.disconnect()
            return

        referral_code = user_result["referral_code"]

        # Get all referrals for this referral_code
        referral_query = """
            SELECT u.username, u.first_name, u.last_name, r.vip_join_timestamp, r.public_join_timestamp
            FROM referrals r
            JOIN users u ON r.referred_user_id = u.user_id
            WHERE r.referrer_code = :referral_code
            ORDER BY r.created_at DESC
        """
        referrals = await database.fetch_all(
            query=referral_query,
            values={"referral_code": referral_code}
        )

        await database.disconnect()

        if not referrals:
            await update.message.reply_text("👥 This user has not referred anyone yet.")
            return

        response = f"📋 Referrals by @{identifier}:\n\n"
        for ref in referrals:
            name = ref["username"] or f"{ref['first_name']} {ref['last_name'] or ''}"
            if ref["vip_join_timestamp"]:
                status = f"VIP (Joined on {ref['vip_join_timestamp'].strftime('%Y-%m-%d')})"
            elif ref["public_join_timestamp"]:
                status = "Public (not VIP)"
            else:
                status = "Unjoined"
            response += f"• @{name} — {status}\n"

        await update.message.reply_text(response, parse_mode="HTML")

    except Exception as e:
        print(str(e))
        await update.message.reply_text("⚠️ An error occurred while fetching referrals.")

    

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
                            text=f"🎉 Congratulations! You've successfully refer {count} user to the VIP channel "
                                 f"and earned ${NOTIFICATION_THRESHOLD}! Contact the admin for your reward."
                        )
                        # try:
                        #     reward_user = await context.bot.get_chat_member(VIP_CHANNEL_ID, referrer_id)

                        #     await context.bot.send_message(
                        #         chat_id=ADMIN_USER_ID,
                        #         text=(
                        #             f"🎉 <b>Referral Milestone Reached!</b>\n\n"
                        #             f"👤 User <b>@{reward_user.user.username}</b> has successfully referred <b>{count}</b> users! 🥳\n"
                        #             f"🎁 It's time to reward them!"
                        #         ),
                        #         parse_mode="HTML"
                        #     )
                        # except Exception as e:
                        #     raise e

                        logger.info(f"Sent threshold notification to user {referrer_id}")
                    except Exception as e:
                        logger.error(f"Failed to send threshold notification: {e}")
                        
                        
    
    
