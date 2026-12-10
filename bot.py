
import os
import asyncio
import discord
from google import genai

# CONFIGURAÇÕES
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SMS_CHANNEL_ID = int(os.getenv("SMS_CHANNEL_ID", "0"))

if not DISCORD_TOKEN or not GEMINI_API_KEY or not SMS_CHANNEL_ID:
    raise RuntimeError("Configure DISCORD_TOKEN, GEMINI_API_KEY e SMS_CHANNEL_ID.")

# INTELIGÊNCIA ARTIFICIAL
ai = genai.Client(api_key=GEMINI_API_KEY)
MODEL = "gemini-3.8-flash"

PERSONALIDADE = """
Você é um integrante do servidor Discord.
Converse em português brasileiro, de maneira natural,
amigável, espontânea e descontraída.
Seja simpático, tenha senso de humor e não pareça um robô.
Responda de acordo com o contexto da conversa.
Não invente informações sobre os membros.
Não diga que é uma pessoa real: você é um bot com IA.
Evite respostas enormes quando uma resposta curta basta.
"""

# DISCORD
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = discord.Client(intents=intents)

# HISTÓRICO TEMPORÁRIO DAS CONVERSAS
historico = {}
tarefas_pendentes = {}

async def perguntar_ia(user_id, mensagem):
    conversa = historico.setdefault(user_id, [])
    contexto = "\n".join(conversa[-12:])

    prompt = f"""
{PERSONALIDADE}

Histórico da conversa:
{contexto}

Nova mensagem:
{mensagem}

Responda naturalmente:
"""

    resposta = await asyncio.to_thread(
        lambda: ai.models.generate_content(
            model=MODEL,
            contents=prompt
        )
    )

    texto = (resposta.text or "").strip()
    if not texto:
        return "Não consegui pensar numa resposta agora 😅"

    conversa.append(f"Pessoa: {mensagem}")
    conversa.append(f"Bot: {texto}")
    historico[user_id] = conversa[-20:]

    return texto[:1900]


async def responder(message, texto):
    async with message.channel.typing():
        try:
            resposta = await perguntar_ia(
                message.author.id, texto
            )
            await message.reply(
                resposta,
                mention_author=False
            )
        except Exception as erro:
            print("Erro na IA:", erro)
            await message.reply(
                "Tive um probleminha para responder 😅",
                mention_author=False
            )


async def verificar_vacuo(message):
    try:
        await asyncio.sleep(45)

        # Se outra pessoa falou depois, não interrompe.
        if tarefas_pendentes.get(message.channel.id) is asyncio.current_task():
            await responder(
                message,
                message.content
            )
    except asyncio.CancelledError:
        pass
    finally:
        if tarefas_pendentes.get(message.channel.id) is asyncio.current_task():
            tarefas_pendentes.pop(message.channel.id, None)


@bot.event
async def on_ready():
    print(f"Bot conectado como {bot.user}!")
    print("Monitorando o canal SMS.")


@bot.event
async def on_message(message):
    if message.author.bot:
        return

    # O bot só funciona no canal configurado.
    if message.channel.id != SMS_CHANNEL_ID:
        return

    # Responde imediatamente quando é mencionado.
    mencionado = bot.user in message.mentions

    # Também responde quando alguém responde a uma mensagem dele.
    respondeu_ao_bot = False
    if message.reference:
        referencia = message.reference.resolved

        if referencia is None:
            try:
                referencia = await message.channel.fetch_message(
                    message.reference.message_id
                )
            except (discord.NotFound, discord.HTTPException):
                referencia = None

        respondeu_ao_bot = (
            referencia is not None
            and referencia.author.id == bot.user.id
        )

    if mencionado or respondeu_ao_bot:
        texto = message.content.replace(
            f"<@{bot.user.id}>", ""
        ).replace(f"<@!{bot.user.id}>", "").strip()

        if texto:
            await responder(message, texto)
        return

    # Uma nova mensagem humana cancela a espera anterior.
    tarefa = tarefas_pendentes.pop(
        message.channel.id, None
    )
    if tarefa:
        tarefa.cancel()

    # Só aparece espontaneamente diante de perguntas.
    if "?" in message.content:
        nova_tarefa = asyncio.create_task(
            verificar_vacuo(message)
        )
        tarefas_pendentes[message.channel.id] = nova_tarefa


bot.run(DISCORD_TOKEN)
