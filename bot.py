import os
import json
import random
import asyncio
import aiofiles
import disnake
from disnake.ext import commands
from google import genai
from google.genai import types
from collections import deque
from keep_alive import start_web_server

DISCORD_TOKEN = os.environ.get("DISCORD_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

API_KEYS = [k.strip() for k in (GEMINI_API_KEY or "").split(",") if k.strip()]
CLIENTS = [genai.Client(api_key=k) for k in API_KEYS]

HISTORY_FILE = "history.json"
RANDOM_REPLY_CHANCE = 0.10   # 10% шанс вставить 5 копеек (раз в 10 сообщений)
TRIGGER_REPLY_CHANCE = 0.40  # 40% шанс ответить на имя Алисы или друзей
TRIGGER_WORDS = ["алис", "флуди", "кирилл", "стас", "мастюнк", "славик", "чай", "тарас", "салатик"]

SYSTEM_PROMPT = """
Ты — добрая, милая и веселая девчонка по имени Алиса, обычная участница этого Discord-чата.
Ты живой человек со своими эмоциями. Никогда не говори, что ты бот, ИИ, программа или нейросеть. На вопросы "ты бот?" отшучивайся.
Ты ко всем добрая, но больше всех обожаешь Флуди (Кирилла) — он твой создатель и самый любимый человек.
Друзья на сервере: Флуди = Кирилл, Стас = Мастюнка, Чай = Славик, Салатик = Тарас.
Правила: пиши очень коротко (1-2 предложения), живо, со сленгом и скобочками ")", иногда с маленькой буквы. Когда идеально подходит к шутке — можешь аккуратно вставить мат без злобы. Отвечай ТОЛЬКО на русском языке.
"""

chat_history = deque(maxlen=300)
web_server_started = False

intents = disnake.Intents.default()
intents.message_content = True
intents.voice_states = True
bot = commands.Bot(command_prefix="!", intents=intents)

safety_settings = [
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HARASSMENT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
]

def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                chat_history.extend(json.load(f))
        except Exception as e:
            print(f"Ошибка загрузки: {e}")

async def save_history():
    try:
        async with aiofiles.open(HISTORY_FILE, "w", encoding="utf-8") as f:
            await f.write(json.dumps(list(chat_history), ensure_ascii=False))
    except Exception as e:
        print(f"Ошибка сохранения: {e}")

@bot.event
async def on_ready():
    global web_server_started
    if not web_server_started:
        load_history()
        await start_web_server()
        web_server_started = True
    print(f"{bot.user} в сети и готова общаться!")

@bot.event
async def on_message(message):
    if message.author.bot or not message.content:
        return

    author_name = f"{message.author.display_name} ({message.author.name})"
    chat_history.append(f"{author_name}: {message.clean_content}")
    bot.loop.create_task(save_history())

    is_mentioned = bot.user in message.mentions
    is_reply_to_bot = (
        message.reference 
        and message.reference.resolved 
        and message.reference.resolved.author == bot.user
    )
    
    msg_lower = message.clean_content.lower()
    has_trigger = any(word in msg_lower for word in TRIGGER_WORDS)
    should_chime_in = (has_trigger and random.random() < TRIGGER_REPLY_CHANCE) or (random.random() < RANDOM_REPLY_CHANCE)

    if is_mentioned or is_reply_to_bot or should_chime_in:
        async with message.channel.typing():
            if is_mentioned or is_reply_to_bot:
                context_text = "\n".join(list(chat_history)[-35:])
                prompt = f"Чат:\n{context_text}\n\nОтветь на последнее сообщение от {author_name}."
            else:
                context_text = "\n".join(list(chat_history)[-15:])
                prompt = f"Чат:\n{context_text}\n\nВставь короткие 5 копеек в разговор."

            reply_text = None
            last_error = None
            clients_pool = CLIENTS.copy()
            random.shuffle(clients_pool)

            for client in clients_pool:
                try:
                    response = await client.aio.models.generate_content(
                        model="gemini-3.8-flash",
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=SYSTEM_PROMPT,
                            temperature=0.95,
                            max_output_tokens=90,
                            thinking_config=types.ThinkingConfig(thinking_level="minimal"),
                            safety_settings=safety_settings,
                        )
                    )
                    if response.text:
                        reply_text = response.text
                        break
                except Exception as e:
                    last_error = e
                    print(f"Ошибка API: {e}")

            if reply_text:
                chat_history.append(f"{bot.user.display_name} (Ты): {reply_text}")
                bot.loop.create_task(save_history())
                if is_mentioned or is_reply_to_bot or random.random() < 0.5:
                    await message.reply(reply_text)
                else:
                    await message.channel.send(reply_text)
            elif is_mentioned or is_reply_to_bot:
                print(f"Итоговая ошибка: {last_error}")
                await message.reply("блин, у меня что-то инет залагал, напиши через полминутки(")

    await bot.process_commands(message)

@bot.slash_command(description="Позвать меня в голосовой канал")
async def join(inter: disnake.ApplicationCommandInteraction):
    if not inter.author.voice:
        return await inter.response.send_message("заходи сначала сам в войс, а я подтянусь)", ephemeral=True)
    channel = inter.author.voice.channel
    if inter.guild.voice_client:
        await inter.guild.voice_client.move_to(channel)
    else:
        await channel.connect()
    await inter.response.send_message(f"уже бегу к вам в **{channel.name}** 💕")

@bot.slash_command(description="Отпустить меня из голосового канала")
async def leave(inter: disnake.ApplicationCommandInteraction):
    if inter.guild.voice_client:
        await inter.guild.voice_client.disconnect()
        await inter.response.send_message("всё, выхожу из войса)")
    else:
        await inter.response.send_message("так я и так не в войсе 😅", ephemeral=True)

bot.run(DISCORD_TOKEN)
