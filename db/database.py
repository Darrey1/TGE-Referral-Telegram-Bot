import logging
import uuid
import pandas as pd
from databases import Database
from datetime import datetime
from constants import (
    DATABASE_URL
)

# Constants (replace with your own values or environment variables)
NOTIFICATION_THRESHOLD = 1

# Initialize database connection
database = Database(DATABASE_URL)

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


async def initialize_database():
    query_create_users = """
    CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id BIGINT UNIQUE NOT NULL,
        username VARCHAR(255),
        first_name VARCHAR(255),
        last_name VARCHAR(255),
        referral_code VARCHAR(36) UNIQUE NOT NULL,
        referred_by VARCHAR(36),
        joined_public_channel BOOLEAN DEFAULT FALSE,
        joined_vip_channel BOOLEAN DEFAULT FALSE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )"""

    query_create_referrals = """
    CREATE TABLE IF NOT EXISTS referrals (
        id INT AUTO_INCREMENT PRIMARY KEY,
        referrer_code VARCHAR(36) NOT NULL,
        referred_user_id BIGINT NOT NULL,
        public_join_timestamp TIMESTAMP NULL,
        vip_join_timestamp TIMESTAMP NULL,
        notification_sent BOOLEAN DEFAULT FALSE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (referrer_code) REFERENCES users(referral_code),
        UNIQUE (referred_user_id)
    )"""

    await database.connect()
    await database.execute(query_create_users)
    await database.execute(query_create_referrals)
    await ensure_columns_exist()
    await database.disconnect()
    logger.info("Database initialized successfully")
    
    

async def ensure_columns_exist():
    # Check if the columns already exist
    check_query = """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME = 'referrals' AND TABLE_SCHEMA = DATABASE()
    """
    columns = await database.fetch_all(check_query)
    column_names = {row["COLUMN_NAME"] for row in columns}

    alter_queries = []

    # if "referral_date" not in column_names:
    #     alter_queries.append("ADD COLUMN referral_date DATE NOT NULL DEFAULT CURRENT_DATE")

    if "paid_status" not in column_names:
        alter_queries.append("ADD COLUMN paid_status ENUM('unpaid', 'paid') DEFAULT 'unpaid'")

    if alter_queries:
        alter_statement = f"ALTER TABLE referrals {', '.join(alter_queries)}"
        await database.execute(alter_statement)
        print("✅ Columns added.")
    else:
        print("✅ Columns already exist. Nothing to do.")
        
   


async def mark_as_paid(update, 
                       user_id,
                       username,
                       first_day_prev_month, 
                       last_day_prev_month 
                       ):
    try:
        await database.connect()
        user_query = """
            SELECT referral_code FROM users
            WHERE user_id = :user_id OR username = :username
        """
        user_result = await database.fetch_one(query=user_query, values={"user_id": user_id, "username":username})

        if not user_result:
            await update.message.reply_text("⚠️ User not found.")
            return False

        referral_code = user_result["referral_code"]
        
        # Count rows before update
        count_query = """
            SELECT COUNT(*) FROM referrals
            WHERE referrer_code = :referral_code
            AND paid_status != 'paid'
            AND vip_join_timestamp IS NOT NULL
            AND vip_join_timestamp >= :start_date
        """
        count_result = await database.fetch_one(
            query=count_query,
            values={
                "referral_code": referral_code,
                "start_date": first_day_prev_month
            }
        )
        affected_rows = count_result[0] if count_result else 0

        if affected_rows == 0:
            await update.message.reply_text(f"✅ No new referrals to mark as paid for @{username or user_id}.")
            await database.disconnect()
            return False

        # Update only those referrals that are within the previous month
        update_query = """
            UPDATE referrals
            SET paid_status = 'paid'
            WHERE referrer_code = :referral_code
            AND paid_status != 'paid'
            AND vip_join_timestamp IS NOT NULL
            AND vip_join_timestamp BETWEEN :start_date AND :end_date
        """
        
        await database.execute(
            query=update_query,
            values={
                "referral_code": referral_code,
                "start_date": first_day_prev_month,
                "end_date": last_day_prev_month
            }
        )
        
        # update_query = """
        #     UPDATE referrals
        #     SET paid_status = 'paid'
        #     WHERE referrer_code = :referral_code
        #     AND paid_status != 'paid'
        #     AND vip_join_timestamp IS NOT NULL
        #     AND vip_join_timestamp >= :start_date
        # """

        # await database.execute(
        #     query=update_query,
        #     values={
        #         "referral_code": referral_code,
        #         "start_date": first_day_prev_month
        #     }
        # )
        
        await database.disconnect()
        return True
    except Exception as e:
        print(str(e))
        await database.disconnect()
        await update.message.reply_text("⚠️ Failed to update the user record.")
        return False
        
    
    
    
async def unpaid_user_status(first_day_prev_month,last_day_prev_month):
    await database.connect()
    pay_status = "unpaid"
    query = """
        SELECT 
            r.referrer_code,
            u.username,
            COUNT(*) AS total_referrals,
            GROUP_CONCAT(r.referred_user_id) AS referred_users
        FROM referrals r
        JOIN users u ON u.referral_code = r.referrer_code
        WHERE DATE(r.created_at) BETWEEN :start AND :end
          AND r.vip_join_timestamp IS NOT NULL
           AND r.paid_status = :unpaid
        GROUP BY r.referrer_code
        HAVING total_referrals >= 1
    """
    rows = await database.fetch_all(query, values={
        "start": first_day_prev_month,
        "end": last_day_prev_month,
         "unpaid": pay_status
    })
    # query = """
    #     SELECT 
    #         r.referrer_code,
    #         u.username,
    #         COUNT(*) AS total_referrals,
    #         GROUP_CONCAT(r.referred_user_id) AS referred_users
    #     FROM referrals r
    #     JOIN users u ON u.referral_code = r.referrer_code
    #     WHERE r.vip_join_timestamp IS NOT NULL
    #     AND r.paid_status = :unpaid
    #     AND DATE(r.created_at) >= :start
    #     GROUP BY r.referrer_code
    #     HAVING total_referrals >= 1

    # """
    # rows = await database.fetch_all(query, values={
    #     "start": first_day_prev_month,
    #     "unpaid": pay_status
    # })
    await database.disconnect()
    return rows


async def get_or_create_user(user_id, username=None, first_name=None, last_name=None, referred_by=None):
    await database.connect()
    user = await database.fetch_one("SELECT * FROM users WHERE user_id = :user_id", {"user_id": user_id})

    if not user:
        referral_code = str(uuid.uuid4())
        await database.execute("""
            INSERT INTO users (user_id, username, first_name, last_name, referral_code, referred_by)
            VALUES (:user_id, :username, :first_name, :last_name, :referral_code, :referred_by)
        """, {
            "user_id": user_id,
            "username": username,
            "first_name": first_name,
            "last_name": last_name,
            "referral_code": referral_code,
            "referred_by": referred_by
        })
        user = await database.fetch_one("SELECT * FROM users WHERE user_id = :user_id", {"user_id": user_id})

    await database.disconnect()
    return user


async def record_referral(referrer_code, referred_user_id):
    await database.connect()
    try:
        await database.execute("""
            INSERT INTO referrals (referrer_code, referred_user_id)
            VALUES (:referrer_code, :referred_user_id)
        """, {"referrer_code": referrer_code, "referred_user_id": referred_user_id})
        success = True
    except Exception as e:
        logger.error(f"Referral insertion failed: {e}")
        success = False
    await database.disconnect()
    return success




async def update_join_status(user_id, channel_type):
    await database.connect()
    field_name = "joined_public_channel" if channel_type == "public" else "joined_vip_channel"
    timestamp_field = "public_join_timestamp" if channel_type == "public" else "vip_join_timestamp"
    timestamp = datetime.now()
    await database.execute(f"""
        UPDATE users SET {field_name} = TRUE WHERE user_id = :user_id
    """, {"user_id": user_id})

    user_data = await database.fetch_one("SELECT referred_by FROM users WHERE user_id = :user_id", {"user_id": user_id})
    print(user_data)
    if user_data and user_data["referred_by"]:
        referred_by = user_data["referred_by"]

        # 3. Check if referral already exists
        referral_exists = await database.fetch_one("""
            SELECT 1 FROM referrals WHERE referred_user_id = :user_id
        """, {"user_id": user_id})
        print("user exist,", referral_exists)

        if referral_exists:
            # 4. Update timestamp if referral exists
            await database.execute(f"""
                UPDATE referrals SET {timestamp_field} = :timestamp
                WHERE referred_user_id = :user_id
            """, {"timestamp": timestamp, "user_id": user_id})
        else:
            # 5. Insert new referral record
            await database.execute(f"""
                INSERT INTO referrals (referrer_code, referred_user_id, {timestamp_field})
                VALUES (:referrer_code, :referred_user_id, :timestamp)
            """, {
                "referrer_code": referred_by,
                "referred_user_id": user_id,
                "timestamp": timestamp
            })

    await database.disconnect()
    

    # if user_data and user_data["referred_by"]:
    #     await database.execute(f"""
    #         UPDATE referrals SET {timestamp_field} = :timestamp
    #         WHERE referred_user_id = :user_id
    #     """, {"timestamp": datetime.now(), "user_id": user_id})

    # await database.disconnect()
    
    


async def check_notification_threshold(user_id):
    await database.connect()
    user_data = await database.fetch_one("SELECT referral_code FROM users WHERE user_id = :user_id", {"user_id": user_id})
    if not user_data:
        await database.disconnect()
        return False, 0

    referral_code = user_data["referral_code"]
    result = await database.fetch_one("""
        SELECT COUNT(*) AS successful_count FROM referrals
        WHERE referrer_code = :referral_code AND vip_join_timestamp IS NOT NULL AND notification_sent = FALSE
    """, {"referral_code": referral_code})

    successful_count = result["successful_count"]
    should_notify = successful_count >= NOTIFICATION_THRESHOLD

    # if should_notify:
    #     await database.execute("""
    #         UPDATE referrals SET notification_sent = TRUE
    #         WHERE referrer_code = :referral_code AND vip_join_timestamp IS NOT NULL AND notification_sent = FALSE
    #     """, {"referral_code": referral_code})

    await database.disconnect()
    return should_notify, successful_count


async def get_user_referrals(user_id):
    await database.connect()
    user_data = await database.fetch_one("SELECT referral_code FROM users WHERE user_id = :user_id", {"user_id": user_id})
    if not user_data:
        await database.disconnect()
        return []

    referrals = await database.fetch_all("""
        SELECT r.*, u.username, u.first_name, u.last_name
        FROM referrals r
        JOIN users u ON r.referred_user_id = u.user_id
        WHERE r.referrer_code = :referral_code
        ORDER BY r.created_at DESC
    """, {"referral_code": user_data["referral_code"]})

    await database.disconnect()
    return referrals


async def get_all_referrals():
    await database.connect()
    referrals = await database.fetch_all("""
        SELECT 
            u_referrer.user_id AS referrer_id,
            u_referrer.username AS referrer_username,
            u_referrer.first_name AS referrer_first_name,
            u_referrer.last_name AS referrer_last_name,
            u_referred.user_id AS referred_id,
            u_referred.username AS referred_username,
            u_referred.first_name AS referred_first_name,
            u_referred.last_name AS referred_last_name,
            r.public_join_timestamp,
            r.vip_join_timestamp
        FROM referrals r
        JOIN users u_referrer ON r.referrer_code = u_referrer.referral_code
        JOIN users u_referred ON r.referred_user_id = u_referred.user_id
        WHERE r.vip_join_timestamp IS NOT NULL
        ORDER BY r.vip_join_timestamp DESC
    """)
    await database.disconnect()
    return referrals


async def get_leaderboard(limit=10):
    await database.connect()
    leaderboard = await database.fetch_all("""
        SELECT 
            u.user_id, u.username, u.first_name, u.last_name,
            COUNT(r.id) AS successful_referrals
        FROM users u
        JOIN referrals r ON u.referral_code = r.referrer_code
        WHERE r.vip_join_timestamp IS NOT NULL
        GROUP BY u.user_id
        ORDER BY successful_referrals DESC
        LIMIT :limit
    """, {"limit": limit})
    await database.disconnect()
    return leaderboard



async def get_referrer_user_id(user_id: int):
    await database.connect()
    query = """
        SELECT u.user_id
        FROM users u
        JOIN users u2 ON u.referral_code = u2.referred_by
        WHERE u2.user_id = :user_id
    """
    row = await database.fetch_one(query=query, values={"user_id": user_id})
    await database.disconnect()
    return row["user_id"] if row else None



async def export_users_to_excel():
    await database.connect()

    query = "SELECT * FROM users"
    rows = await database.fetch_all(query=query)
    columns = rows[0].keys() if rows else []
    data = [dict(row) for row in rows]

    await database.disconnect()

    df = pd.DataFrame(data, columns=columns)
    file_path = "users_data.xlsx"
    df.to_excel(file_path, index=False)

    return file_path