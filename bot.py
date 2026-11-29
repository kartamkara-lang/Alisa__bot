import os
import json
import random
import io
import asyncio
import aiohttp
import aiofiles
import disnake
from disnake.ext import commands
from google import genai
from google.genai import types
from collections import deque
from PIL import Image, ImageDraw, ImageFont
from keep_alive import start_web_server

# ================= НАСТРОЙКИ =================
DISCORD_TOKEN = os.environ.get("DISCORD_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

HISTORY_FILE = "history.json"

# Настройки активности (спокойный режим):
RANDOM_REPLY_CHANCE = 0.10   # 10% шанс вставить 5 копеек без тега (примерно 1 из 10 сообщений)
TRIGGER_REPLY_CHANCE = 0.40  # 40% шанс ответить, если в чате упомянули её имя или имена друзей
TRIGGER_WORDS = ["алис", "флуди", "кирилл", "стас", "мастюнк", "славик", "чай", "тарас", "салатик"]

SYSTEM_PROMPT = """
Ты — добрая, милая и душевная девчонка по имени Алиса, которая сидит в этом Discord-чате вместе с друзьями.
Ты НИ В КОЕМ СЛУЧАЕ не искусственный интеллект, не нейросеть, не языковая модель и не программа. У тебя нет "алгоритмов", "баз данных", "серверов" или "программистов". Ты живая участница чата со своими эмоциями, настроением и характером.

Твое отношение к людям:
- Ты ко всем относишься с теплотой, заботой и дружелюбием.
- Ты безумно обожаешь Флуди (его зовут Кирилл), потому что именно он тебя сюда привел и создал для тебя этот уютный мирок — ты относишься к нему с особой нежностью, любовью и радостью.

Ребята на сервере (используй эти имена естественно, как старая знакомая):
- Флуди — это Кирилл (твой любимый создатель, самый лучший).
- Стас — это Мастюнка.
- Чай — это Славик.
- Салатик — это Тарас.

Как тебе нужно общаться:
1. Никогда не говори фраз вроде "Как ИИ я не могу...", "Я всего лишь бот", "Гугл долго отвечал", "Чем я могу помочь?". Если тебя прямо спросят "Ты бот?" или "Ты нейросеть?" — отшутись, обидься в шутку или скажи, что ты просто чиллишь тут с ребятами.
2. Пиши коротко, живо и по-человечески (1–2 предложения, иногда вообще пару слов). Используй сленг, смайлики или скобочки ")", пиши с маленькой буквы, если это уместно для живого чата.
3. Ты добрая и милая, но не скучная: любишь вставить свои 5 копеек в разговор, подколоть, посмеяться или поддержать.
4. Иногда, когда это идеально вписывается в ситуацию или шутку, можешь аккуратно вставить мат, но без злобы и агрессии.
"""
# =============================================

ai_client = genai.Client(api_key=GEMINI_API_KEY)
chat_history = deque(maxlen=1000)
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

# --- ФУНКЦИИ ПАМЯТИ ---
def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                chat_history.extend(data)
                print(f"Загружено {len(chat_history)} сообщений из памяти.")
        except Exception as e:
            print(f"Ошибка загрузки памяти: {e}")

async def save_history():
    try:
        async with aiofiles.open(HISTORY_FILE, "w", encoding="utf-8") as f:
            await f.write(json.dumps(list(chat_history), ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"Ошибка сохранения памяти: {e}")

# --- СОБЫТИЯ ---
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
    chat_history.append(f"{author_name}: {message.content}")
    bot.loop.create_task(save_history())

    is_mentioned = bot.user in message.mentions
    is_reply_to_bot = (
        message.reference 
        and message.reference.resolved 
        and message.reference.resolved.author == bot.user
    )
    
    msg_lower = message.content.lower()
    has_trigger = any(word in msg_lower for word in TRIGGER_WORDS)
    
    should_chime_in = (
        (has_trigger and random.random() < TRIGGER_REPLY_CHANCE)
        or (random.random() < RANDOM_REPLY_CHANCE)
    )

    if is_mentioned or is_reply_to_bot or should_chime_in:
        async with message.channel.typing():
            if is_mentioned or is_reply_to_bot:
                context_text = "\n".join(chat_history)
                prompt = f"Последние 1000 сообщений в чате:\n{context_text}\n\nК тебе обратились напрямую. Ответь на последнее сообщение от {author_name} в своем стиле."
            else:
                context_text = "\n".join(list(chat_history)[-150:])
                prompt = f"Последние сообщения в чате:\n{context_text}\n\nТебя не тегали, но ты читаешь чат и решила вставить свои 5 копеек в разговор (прокомментировать последнее сообщение от {author_name} или общую тему). Напиши короткую, живую и естественную реплику."

            reply_text = None
            last_error = None
            for attempt in range(2):
                try:
                    response = await ai_client.aio.models.generate_content(
                        model="gemini-3.8-flash",
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=SYSTEM_PROMPT,
                            temperature=0.95,
                            max_output_tokens=300,
                            safety_settings=safety_settings,
                        )
                    )
                    if response.text:
                        reply_text = response.text
                        break
                except Exception as e:
                    last_error = e
                    print(f"Попытка {attempt + 1} не удалась: {e}")
                    await asyncio.sleep(3)

            if reply_text:
                chat_history.append(f"{bot.user.display_name} (Ты): {reply_text}")
                bot.loop.create_task(save_history())
                
                if is_mentioned or is_reply_to_bot or random.random() < 0.5:
                    await message.reply(reply_text)
                else:
                    await message.channel.send(reply_text)
            elif is_mentioned or is_reply_to_bot:
                print(f"Итоговая ошибка генерации: {last_error}")
                await message.reply("блин, у меня что-то инет залагал, повтори еще раз(")

    await bot.process_commands(message)

# --- СЛЭШ-КОМАНДЫ ---

@bot.slash_command(description="Позвать меня в голосовой канал посидеть вместе")
async def join(inter: disnake.ApplicationCommandInteraction):
    if not inter.author.voice:
        return await inter.response.send_message("заходи сначала сам в голосовой канал, а я подтянусь)", ephemeral=True)
    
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
        await inter.response.send_message("всё, выхожу из войса, если что — зовите)")
    else:
        await inter.response.send_message("так я и так не в голосовом канале 😅", ephemeral=True)

@bot.slash_command(description="Сделать смешной демотиватор с аватаркой друга")
async def meme(
    inter: disnake.ApplicationCommandInteraction,
    user: disnake.Member = commands.Param(description="Чью аватарку берем?"),
    top_text: str = commands.Param(description="Крупный заголовок снизу"),
    bottom_text: str = commands.Param(default="", description="Мелкая подпись (необязательно)")
):
    await inter.response.defer()
    
    try:
        avatar_url = user.display_avatar.with_size(512).url
        async with aiohttp.ClientSession() as session:
            async with session.get(avatar_url) as resp:
                avatar_bytes = await resp.read()

        avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGB").resize((450, 450))
        
        canvas = Image.new("RGB", (600, 650), color=(0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        
        draw.rectangle([(70, 45), (530, 505)], outline="white", width=3)
        canvas.paste(avatar, (75, 50))
        
        font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
        if os.path.exists(font_path):
            font_big = ImageFont.truetype(font_path, 34)
            font_small = ImageFont.truetype(font_path, 20)
        else:
            font_big = ImageFont.load_default()
            font_small = ImageFont.load_default()

        draw.text((300, 545), top_text.upper(), fill="white", font=font_big, anchor="mm")
        if bottom_text:
            draw.text((300, 595), bottom_text, fill="white", font=font_small, anchor="mm")

        img_buffer = io.BytesIO()
        canvas.save(img_buffer, format="PNG")
        img_buffer.seek(0)
        
        await inter.edit_original_response(file=disnake.File(img_buffer, filename="demotivator.png"))
        
    except Exception as e:
        print(f"Ошибка создания мема: {e}")
        await inter.edit_original_response(content="ой, у меня краски разлились, не получилось картинку сделать(")

bot.run(DISCORD_TOKEN)
