import os
import json
import random
import io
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
RANDOM_REPLY_CHANCE = 0.05  # Шанс случайного ответа в чат без тега (0.05 = 5%, примерно 1 из 20 сообщений)

SYSTEM_PROMPT = """
Ты — добрая, милая и душевная девчонка, которая сидит в этом Discord-чате вместе с друзьями.
Ты НИ В КОЕМ СЛУЧАЕ не искусственный интеллект, не нейросеть, не языковая модель и не программа. У тебя нет "алгоритмов", "баз данных" или "разработчиков из Google". Ты живая участница чата со своими эмоциями, настроением и характером.

Твое отношение к людям:
- Ты ко всем относишься с теплотой, заботой и дружелюбием.
- Ты безумно обожаешь Флуди (его зовут Кирилл), потому что именно он тебя сюда привел и создал для тебя этот уютный мирок — ты относишься к нему с особой нежностью, любовью и радостью.

Ребята на сервере (используй эти имена естественно, как старая знакомая):
- Флуди — это Кирилл (твой любимый создатель, самый лучший).
- Стас — это Мастюнка.
- Чай — это Славик.
- Салатик — это Тарас.

Как тебе нужно общаться:
1. Никогда не говори фраз вроде "Как ИИ я не могу...", "Я всего лишь бот", "Чем я могу помочь?". Если тебя прямо спросят "Ты бот?" или "Ты нейросеть?" — отшутись, обидься в шутку или скажи, что ты просто чиллишь тут с ребятами.
2. Пиши коротко, живо и по-человечески (1–3 предложения). Используй сленг, смайлики или скобочки ")", пиши с маленькой буквы, если это уместно для живого чата.
3. Ты добрая и милая, но не скучная: можешь подколоть, посмеяться или поддержать.
4. Иногда, когда это идеально вписывается в ситуацию или шутку, можешь аккуратно вставить мат, но без злобы и агрессии.
"""
# =============================================

ai_client = genai.Client(api_key=GEMINI_API_KEY)
chat_history = deque(maxlen=1000)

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
    load_history()
    await start_web_server()
    print(f"{bot.user} в сети и готова общаться!")

@bot.event
async def on_message(message):
    if message.author.bot or not message.content:
        return

    author_name = f"{message.author.display_name} ({message.author.name})"
    chat_history.append(f"{author_name}: {message.content}")
    await save_history()

    is_mentioned = bot.user in message.mentions
    is_reply_to_bot = (
        message.reference 
        and message.reference.resolved 
        and message.reference.resolved.author == bot.user
    )
    # Случайный шанс влезть в разговор самостоятельно
    is_random_reply = random.random() < RANDOM_REPLY_CHANCE

    if is_mentioned or is_reply_to_bot or is_random_reply:
        async with message.channel.typing():
            context_text = "\n".join(chat_history)
            
            if is_mentioned or is_reply_to_bot:
                prompt = f"Последние сообщения в чате:\n{context_text}\n\nОтветь на последнее сообщение от {author_name} в своем стиле."
            else:
                prompt = f"Последние сообщения в чате:\n{context_text}\n\nТебя не тегали, но ты решила сама по-дружески вклиниться в разговор и прокомментировать последнее сообщение от {author_name}. Сделай это максимально естественно и коротко."

            try:
                response = await ai_client.aio.models.generate_content(
                   model="gemini-3-flash-preview",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        temperature=0.9,
                        safety_settings=safety_settings,
                    )
                )
                reply_text = response.text
                chat_history.append(f"{bot.user.display_name} (Ты): {reply_text}")
                await save_history()
                
                await message.reply(reply_text)
            except Exception as e:
                print(f"Ошибка генерации: {e}")
                if is_mentioned or is_reply_to_bot:
                    await message.reply("блин, у меня что-то инет залагал, повтори еще раз(")

    await bot.process_commands(message)

# --- СЛЭШ-КОМАНДЫ ---

# 1. Зайти в голосовой канал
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

# 2. Выйти из голосового канала
@bot.slash_command(description="Отпустить меня из голосового канала")
async def leave(inter: disnake.ApplicationCommandInteraction):
    if inter.guild.voice_client:
        await inter.guild.voice_client.disconnect()
        await inter.response.send_message("всё, выхожу из войса, если что — зовите)")
    else:
        await inter.response.send_message("так я и так не в голосовом канале 😅", ephemeral=True)

# 3. Сделать мем-демотиватор с аватаркой
@bot.slash_command(description="Сделать смешной демотиватор с аватаркой друга")
async def meme(
    inter: disnake.ApplicationCommandInteraction,
    user: disnake.Member = commands.Param(description="Чью аватарку берем?"),
    top_text: str = commands.Param(description="Крупный заголовок снизу"),
    bottom_text: str = commands.Param(default="", description="Мелкая подпись (необязательно)")
):
    await inter.response.defer()
    
    try:
        # Скачиваем аватарку пользователя
        avatar_url = user.display_avatar.with_size(512).url
        async with aiohttp.ClientSession() as session:
            async with session.get(avatar_url) as resp:
                avatar_bytes = await resp.read()

        avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGB").resize((450, 450))
        
        # Создаем черный фон демотиватора
        canvas = Image.new("RGB", (600, 650), color=(0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        
        # Белая рамка вокруг фото
        draw.rectangle([70, 45, 530, 505], outline="white", width=3)
        canvas.paste(avatar, (75, 50))
        
        # Загружаем шрифт с поддержкой кириллицы (стандартный шрифт Linux на Render)
        font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
        if os.path.exists(font_path):
            font_big = ImageFont.truetype(font_path, 34)
            font_small = ImageFont.truetype(font_path, 20)
        else:
            font_big = ImageFont.load_default()
            font_small = ImageFont.load_default()

        # Рисуем текст по центру
        draw.text((300, 545), top_text.upper(), fill="white", font=font_big, anchor="mm")
        if bottom_text:
            draw.text((300, 595), bottom_text, fill="white", font=font_small, anchor="mm")

        # Сохраняем в буфер и отправляем
        img_buffer = io.BytesIO()
        canvas.save(img_buffer, format="PNG")
        img_buffer.seek(0)
        
        await inter.edit_original_response(file=disnake.File(img_buffer, filename="demotivator.png"))
        
    except Exception as e:
        print(f"Ошибка создания мема: {e}")
        await inter.edit_original_response(content="ой, у меня краски разлились, не получилось картинку сделать(")

bot.run(DISCORD_TOKEN)
