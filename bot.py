import os
import disnake
from disnake.ext import commands
from google import genai
from google.genai import types
from collections import deque
from keep_alive import start_web_server

# Берем ключи из переменных окружения Render
DISCORD_TOKEN = os.environ.get("DISCORD_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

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

ai_client = genai.Client(api_key=GEMINI_API_KEY)
chat_history = deque(maxlen=1000)

intents = disnake.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

safety_settings = [
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HARASSMENT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
]

@bot.event
async def on_ready():
    # Запускаем фоновый веб-сервер для Render
    await start_web_server()
    print(f"{bot.user} в сети и готова общаться!")

@bot.event
async def on_message(message):
    if message.author.bot:
        return

    author_name = f"{message.author.display_name} ({message.author.name})"
    chat_history.append(f"{author_name}: {message.content}")

    is_mentioned = bot.user in message.mentions
    is_reply_to_bot = (
        message.reference 
        and message.reference.resolved 
        and message.reference.resolved.author == bot.user
    )

    if is_mentioned or is_reply_to_bot:
        async with message.channel.typing():
            context_text = "\n".join(chat_history)
            prompt = f"Последние сообщения в чате:\n{context_text}\n\nОтветь на последнее сообщение от {author_name} в своем стиле."

            try:
                response = await ai_client.aio.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        temperature=0.9,
                        safety_settings=safety_settings,
                    )
                )
                reply_text = response.text
                chat_history.append(f"{bot.user.display_name} (Ты): {reply_text}")
                await message.reply(reply_text)
            except Exception as e:
                print(f"Ошибка: {e}")
                await message.reply("блин, у меня что-то инет залагал, повтори еще раз(")

    await bot.process_commands(message)

bot.run(DISCORD_TOKEN)
