from telegram import Bot
import asyncio

# bot = Bot(token="7956036798:AAFJ2O0U7wp6yxMqcO65Qq5SLmleJEV9_3c")
# async def testing():
        
#     chat = await bot.get_chat("@hietedkfines")
#     print(chat.id)  # This will print the channel ID
    
# asyncio.run(testing())


from telegram import Update
from telegram.ext import Application, MessageHandler, filters, ContextTypes

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    print(f"Chat ID: {chat.id}, Title: {chat.title}")

app = Application.builder().token("8099863277:AAEHdI1uezRwSmxZFAB5cS-yxhFwNLWNq-c").build()
app.add_handler(MessageHandler(filters.ALL, handle_message))
app.run_polling()


# https://github.com/ricotherep/TGEbot.git




