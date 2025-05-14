import logging
import uuid
from databases import Database
from datetime import datetime
from constants import (
    DATABASE_URL
)

# Constants (replace with your own values or environment variables)
NOTIFICATION_THRESHOLD = 5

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
    await database.disconnect()
    logger.info("Database initialized successfully")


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

    if should_notify:
        await database.execute("""
            UPDATE referrals SET notification_sent = TRUE
            WHERE referrer_code = :referral_code AND vip_join_timestamp IS NOT NULL AND notification_sent = FALSE
        """, {"referral_code": referral_code})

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
