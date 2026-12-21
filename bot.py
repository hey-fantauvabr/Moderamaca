import ast
import asyncio
import datetime
import json
import math
import operator
import os
import platform
import random
import re
import time
import traceback
import unicodedata

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

# ============ CONFIGURAÇÃO ============
load_dotenv()  # lê o arquivo .env (se existir); variáveis do painel da hospedagem também valem

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = int(os.getenv("GUILD_ID") or 0)  # ID do seu servidor (0 = sync global, pode demorar)
ARQUIVO_UVAS = "uvas.json"
ARQUIVO_DADOS = "dados.json"
VERSAO = "2.0.0"
CRIADOR = "Fanta Uva"  # aparece no /sobre e no /creditos

# Edite as regras do seu servidor aqui (usadas no /regras)
REGRAS = [
    "Respeite todos os membros.",
    "Nada de spam ou flood.",
    "Sem conteúdo ofensivo, preconceituoso ou pesado.",
    "Use cada canal para o seu assunto.",
    "Siga as orientações da moderação (e da Moderamaça 🍎).",
]

if not TOKEN:
    raise SystemExit("Token não encontrado! Defina DISCORD_TOKEN no arquivo .env ou nas variáveis do painel.")
# ======================================

INICIO = datetime.datetime.now(datetime.timezone.utc)

intents = discord.Intents.default()
intents.message_content = True
intents.members = True  # ative "Server Members Intent" no Developer Portal

FUSO = datetime.timezone(datetime.timedelta(hours=-3))  # horário de Brasília
COMANDOS_LIVRES = {"manutencao", "versao", "ping"}  # funcionam mesmo em manutenção


class ArvoreModeradora(app_commands.CommandTree):
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if dados.get("manutencao") and interaction.command and interaction.command.name not in COMANDOS_LIVRES:
            perms = getattr(interaction.user, "guild_permissions", None)
            if not (perms and perms.administrator):
                await interaction.response.send_message(
                    "🛠️ A Moderamaça está em manutenção. Volto já, já!", ephemeral=True
                )
                return False
        return True


bot = commands.Bot(command_prefix="!", intents=intents, tree_cls=ArvoreModeradora)


# =====================================================
#                  DADOS (uvas e frutas)
# =====================================================
UVA_RE = r"\buvas?\b"

FRUTAS = {
    "🍎 maçã": r"\bmaç[ãa]s?\b",
    "🍌 banana": r"\bbananas?\b",
    "🍊 laranja": r"\blaranjas?\b",
    "🍓 morango": r"\bmorangos?\b",
    "🍉 melancia": r"\bmelancias?\b",
    "🍍 abacaxi": r"\babacaxis?\b",
    "🥭 manga": r"\bmangas?\b",
    "🍋 limão": r"\b(?:limão|limões|limao|limoes)\b",
    "🍐 pera": r"\bperas?\b",
    "🍑 pêssego": r"\b(?:pêssegos?|pessegos?)\b",
    "🥝 kiwi": r"\bkiwis?\b",
    "🍒 cereja": r"\bcerejas?\b",
    "🍈 melão": r"\b(?:melão|melões|melao|meloes)\b",
    "🥥 coco": r"\bcocos?\b",
    "🥑 abacate": r"\babacates?\b",
    "🫐 mirtilo": r"\bmirtilos?\b",
}


def carregar_uvas():
    dados = {}
    if os.path.exists(ARQUIVO_UVAS):
        try:
            with open(ARQUIVO_UVAS, "r", encoding="utf-8") as f:
                dados = json.load(f)
        except (json.JSONDecodeError, OSError):
            dados = {}
    # garante todas as chaves (compatível com o uvas.json antigo)
    dados.setdefault("total", 0)
    dados.setdefault("usuarios", {})
    dados.setdefault("recorde", {"qtd": 0, "usuario": None, "data": None})
    dados.setdefault("melhores", {})   # maior número de uvas numa mensagem, por usuário
    dados.setdefault("primeira", {})   # data da primeira uva de cada usuário
    dados.setdefault("frutas", {})     # contagem das outras frutas
    return dados


def salvar_uvas(dados):
    with open(ARQUIVO_UVAS, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)


uvas = carregar_uvas()


# ---------- Dados gerais (avisos, lembretes, configurações...) ----------
UVA_NOME = "🍇 uva"
MACA = "🍎 maçã"
ESTADO = {"pronto": False}
TAREFAS = set()  # guarda as tarefas dos lembretes para não serem coletadas pelo Python

CATALOGO = {
    "🍇 uva": "Pequena, roxa e dona do servidor.",
    "🍎 maçã": "A rainha. Afasta o médico e os spammers.",
    "🍌 banana": "Vem em cacho, escorrega no chão e na conversa.",
    "🍊 laranja": "Cítrica, sociável e sempre dividida em gomos (mas nunca em opiniões).",
    "🍓 morango": "Delicada, vermelha e cheia de sementes por fora. Literalmente.",
    "🍉 melancia": "Gigante, doce e quase só água.",
    "🍍 abacaxi": "Usa coroa e divide opiniões na pizza.",
    "🥭 manga": "Suculenta e sem noção de limite de guardanapo.",
    "🍋 limão": "Azedo, mas confiável. O tempero da vida.",
    "🍐 pera": "Sempre pede para esperar: 'pera aí'.",
    "🍑 pêssego": "Macio, veludinho e cheio de personalidade.",
    "🥝 kiwi": "Peludinho por fora, verde brilhante por dentro.",
    "🍒 cereja": "Sempre aparece de enfeite e rouba a cena.",
    "🍈 melão": "Discreto, redondo e especialista em acompanhar presunto.",
    "🥥 coco": "Casca dura, coração mole e muita água.",
    "🥑 abacate": "Cremoso, misterioso e só fica bom por 5 minutos.",
    "🫐 mirtilo": "Minúsculo, azulado e cheio de pose.",
}
FRUTA_CHOICES = [app_commands.Choice(name=n, value=n) for n in CATALOGO]


def carregar_dados():
    d = {}
    if os.path.exists(ARQUIVO_DADOS):
        try:
            with open(ARQUIVO_DADOS, "r", encoding="utf-8") as f:
                d = json.load(f)
        except (json.JSONDecodeError, OSError):
            d = {}
    d.setdefault("config", {})           # servidor -> canais configurados
    d.setdefault("avisos", {})           # servidor -> usuário -> lista de avisos
    d.setdefault("historico", {})        # servidor -> usuário -> lista de punições
    d.setdefault("contadores", {})       # servidor -> nome -> valor
    d.setdefault("lembretes", [])        # lembretes pendentes
    d.setdefault("frutafav", {})         # usuário -> fruta favorita
    d.setdefault("safra", {})            # dia -> fruta -> quantidade
    d.setdefault("frutas_usuarios", {})  # fruta -> usuário -> quantidade
    d.setdefault("usos", {})             # comando -> vezes usado
    d.setdefault("raidmode", {})         # servidor -> {"ativo", "dias"}
    d.setdefault("manutencao", False)
    d.setdefault("prox_id", {"aviso": 1, "lembrete": 1})
    return d


def salvar_dados():
    with open(ARQUIVO_DADOS, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)


dados = carregar_dados()


def hoje_str():
    return datetime.datetime.now(FUSO).date().isoformat()


def registrar_fruta(nome, qtd, uid):
    dia = dados["safra"].setdefault(hoje_str(), {})
    dia[nome] = dia.get(nome, 0) + qtd
    if len(dados["safra"]) > 60:
        for antigo in sorted(dados["safra"])[:-60]:
            del dados["safra"][antigo]
    if nome != UVA_NOME:
        por_usuario = dados["frutas_usuarios"].setdefault(nome, {})
        por_usuario[uid] = por_usuario.get(uid, 0) + qtd


def config_do_servidor(guild_id):
    return dados["config"].setdefault(str(guild_id), {})


async def log_mod(guild, texto):
    canal_id = config_do_servidor(guild.id).get("logs")
    canal = guild.get_channel(canal_id) if canal_id else None
    if canal:
        try:
            await canal.send(texto, allowed_mentions=discord.AllowedMentions.none())
        except (discord.Forbidden, discord.HTTPException):
            pass


async def registrar_punicao(guild, user_id, tipo, moderador, motivo):
    lista = dados["historico"].setdefault(str(guild.id), {}).setdefault(str(user_id), [])
    lista.append({"tipo": tipo, "motivo": motivo, "mod": moderador.id, "data": agora_iso()})
    salvar_dados()
    await log_mod(guild, f"📋 **{tipo.capitalize()}** — <@{user_id}> (por {moderador.mention}).\nMotivo: {motivo}")


def lista_cmds(nomes):
    return " ".join(f"`/{n}`" for n in nomes)


# =====================================================
#                    FUNÇÕES AUXILIARES
# =====================================================
def agora_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def data_fmt(iso, estilo="D"):
    if not iso:
        return "—"
    return discord.utils.format_dt(datetime.datetime.fromisoformat(iso), estilo)


def formatar_duracao(segundos):
    d, resto = divmod(int(segundos), 86400)
    h, resto = divmod(resto, 3600)
    m, s = divmod(resto, 60)
    partes = []
    if d:
        partes.append(f"{d}d")
    if h:
        partes.append(f"{h}h")
    if m:
        partes.append(f"{m}min")
    partes.append(f"{s}s")
    return " ".join(partes)


def separar_opcoes(texto):
    """Separa opções por | (se houver) ou por vírgula."""
    sep = "|" if "|" in texto else ","
    return [o.strip() for o in texto.split(sep) if o.strip()]


def emojificar(texto):
    sem_acento = unicodedata.normalize("NFD", texto.lower())
    sem_acento = "".join(c for c in sem_acento if unicodedata.category(c) != "Mn")
    numeros = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
               "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine"}
    partes = []
    for c in sem_acento:
        if "a" <= c <= "z":
            partes.append(f":regional_indicator_{c}:")
        elif c in numeros:
            partes.append(f":{numeros[c]}:")
        elif c == "!":
            partes.append(":exclamation:")
        elif c == "?":
            partes.append(":question:")
        elif c == " ":
            partes.append("   ")
    return " ".join(partes)


def porcentagem_ship(a, b):
    ids = sorted([a.id, b.id])
    return random.Random(f"{ids[0]}-{ids[1]}").randint(0, 100)



# =====================================================
#                  EVENTOS E ERROS
# =====================================================
@bot.event
async def on_ready():
    if GUILD_ID:
        guild = discord.Object(id=GUILD_ID)
        bot.tree.copy_global_to(guild=guild)
        synced = await bot.tree.sync(guild=guild)

        # limpa os comandos globais antigos (evita comandos duplicados)
        bot.tree.clear_commands(guild=None)
        await bot.tree.sync()
    else:
        synced = await bot.tree.sync()
    print(f"Bot online como {bot.user} | {len(synced)} comandos sincronizados")

    # reagenda os lembretes que estavam pendentes quando o bot foi desligado
    if not ESTADO["pronto"]:
        ESTADO["pronto"] = True
        for item in list(dados["lembretes"]):
            agendar_lembrete(item)


@bot.event
async def on_message(message):
    if message.author.bot:
        return

    # foi marcada diretamente? (@everyone e @here não contam)
    if bot.user in message.mentions:
        await message.reply(f"Oi, {message.author.mention}! Me chamou? 👀 Use `/` para ver meus comandos.")

    texto = message.content.lower()
    uid = str(message.author.id)
    mudou = False

    # ---- uvas ----
    qtd = len(re.findall(UVA_RE, texto))
    if qtd > 0:
        uvas["total"] += qtd
        uvas["usuarios"][uid] = uvas["usuarios"].get(uid, 0) + qtd
        uvas["primeira"].setdefault(uid, agora_iso())
        if qtd > uvas["melhores"].get(uid, 0):
            uvas["melhores"][uid] = qtd
        if qtd > uvas["recorde"]["qtd"]:
            uvas["recorde"] = {"qtd": qtd, "usuario": uid, "data": agora_iso()}
        registrar_fruta(UVA_NOME, qtd, uid)
        mudou = True

    # ---- outras frutas ----
    for nome, padrao in FRUTAS.items():
        n = len(re.findall(padrao, texto))
        if n:
            uvas["frutas"][nome] = uvas["frutas"].get(nome, 0) + n
            registrar_fruta(nome, n, uid)
            mudou = True

    if mudou:
        salvar_uvas(uvas)
        salvar_dados()
    if qtd > 0:
        await message.channel.send("🍇 Alguém falou de uva?")

    await bot.process_commands(message)


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingPermissions):
        msg = "❌ Você não tem permissão para usar esse comando."
    elif isinstance(error, app_commands.CheckFailure):
        return  # o próprio check já respondeu (ex.: modo manutenção)
    else:
        traceback.print_exception(type(error), error, error.__traceback__)
        msg = f"❌ Erro: `{type(error).__name__}: {error}`"
    if interaction.response.is_done():
        await interaction.followup.send(msg, ephemeral=True)
    else:
        await interaction.response.send_message(msg, ephemeral=True)


@bot.command()
async def ola(ctx):
    await ctx.send(f"Olá, {ctx.author.mention}! 👋")


# =====================================================
#                     COMANDOS BÁSICOS
# =====================================================
@bot.tree.command(name="ping", description="Mostra se o bot está vivo")
async def ping(interaction: discord.Interaction):
    await interaction.response.send_message(f"Pong! 🏓 ({round(bot.latency * 1000)} ms)")


@bot.tree.command(name="dizer", description="O bot repete o que você escrever")
@app_commands.describe(texto="O que o bot deve dizer")
async def dizer(interaction: discord.Interaction, texto: str):
    await interaction.response.send_message(texto, allowed_mentions=discord.AllowedMentions.none())


@bot.tree.command(name="ajuda", description="Mostra todos os comandos por categoria")
async def ajuda(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🍎 Comandos da Moderamaça",
        description="Digite `/` para ver os detalhes de cada um.",
        color=discord.Color.red(),
    )
    embed.add_field(name="🍎 Úteis", inline=False, value=lista_cmds([
        "ajuda", "regras", "sorteio", "lembrete", "lembretes", "enquete", "pollresultado", "membro", "cargo",
        "canal", "avatar", "userinfo", "serverinfo", "sugestao", "denunciar", "contador", "calcular", "convite",
        "ping", "dizer"]))
    embed.add_field(name="🎮 Diversão", inline=False, value=lista_cmds([
        "ship", "crime", "roleta", "escolher", "frase", "invertido", "emoji", "fato", "dado", "moeda", "8ball",
        "rosto", "meme", "fofoca", "previsao", "personalidade", "superpoder", "vilao", "profissao", "desafio",
        "apelidomal", "duelo", "ranking"]))
    embed.add_field(name="🍇 Exclusivos da Moderamaça", inline=False, value=lista_cmds([
        "maça", "humor", "uva", "uvausuario", "recorde", "frutometro", "idade", "easteregg", "manifesto",
        "macometro", "frutafavorita", "frutadia", "safra", "uvadodia", "arvoregenealogica", "frutaria",
        "uvaaleatoria", "maçadodia", "frutalendaria", "rivalidade", "frutaversus"]))
    embed.add_field(name="🔨 Moderação", inline=False, value=lista_cmds([
        "limpar", "kick", "ban", "unban", "silenciar", "dessilenciar", "aviso", "avisos", "removeraviso",
        "trancar", "destrancar", "slowmode", "apelido", "historico", "raidmode", "desbanirlista", "configurar"]))
    embed.add_field(name="⭐ Especiais", inline=False, value=lista_cmds([
        "sobre", "creditos", "changelog", "versao", "manutencao", "estatisticas", "comandoaleatorio",
        "sorteiododia"]))
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="regras", description="Mostra as regras do servidor")
async def regras(interaction: discord.Interaction):
    texto = "\n".join(f"**{i}.** {r}" for i, r in enumerate(REGRAS, start=1))
    embed = discord.Embed(title="📜 Regras do servidor", description=texto, color=discord.Color.gold())
    await interaction.response.send_message(embed=embed)


# =====================================================
#                       ÚTEIS
# =====================================================
@bot.tree.command(name="sorteio", description="Sorteia um membro do servidor")
@app_commands.describe(premio="O que está sendo sorteado (opcional)")
@app_commands.guild_only()
async def sorteio(interaction: discord.Interaction, premio: str = None):
    candidatos = [m for m in interaction.guild.members if not m.bot]
    if not candidatos:
        return await interaction.response.send_message("❌ Não achei ninguém para sortear.", ephemeral=True)
    ganhador = random.choice(candidatos)
    extra = f" e ganhou **{premio}**" if premio else ""
    await interaction.response.send_message(
        f"🎉 O sorteado foi {ganhador.mention}{extra}! Parabéns!",
        allowed_mentions=discord.AllowedMentions(users=[ganhador]),
    )


NUMEROS_EMOJI = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣"]


@bot.tree.command(name="enquete", description="Cria uma votação com opções")
@app_commands.describe(
    pergunta="A pergunta da enquete",
    opcoes="De 2 a 9 opções separadas por | (ex.: pizza | hambúrguer | sushi)",
)
@app_commands.guild_only()
async def enquete(interaction: discord.Interaction, pergunta: app_commands.Range[str, 1, 200], opcoes: str):
    lista = separar_opcoes(opcoes)
    if not 2 <= len(lista) <= 9:
        return await interaction.response.send_message(
            "❌ Coloque de **2 a 9 opções**, separadas por `|` (ex.: `pizza | sushi`).", ephemeral=True
        )
    linhas = "\n".join(f"{NUMEROS_EMOJI[i]} {op}" for i, op in enumerate(lista))
    embed = discord.Embed(title=f"📊 {pergunta}", description=linhas, color=discord.Color.blurple())
    embed.set_footer(text=f"Enquete criada por {interaction.user.display_name}")
    await interaction.response.send_message(embed=embed)
    msg = await interaction.original_response()
    for emoji in NUMEROS_EMOJI[: len(lista)]:
        await msg.add_reaction(emoji)


@bot.tree.command(name="membro", description="Mostra há quanto tempo alguém está no servidor")
@app_commands.describe(membro="Quem? (vazio = você)")
@app_commands.guild_only()
async def membro_cmd(interaction: discord.Interaction, membro: discord.Member = None):
    membro = membro or interaction.user
    entrou = membro.joined_at
    if not entrou:
        return await interaction.response.send_message("❌ Não consegui descobrir quando essa pessoa entrou.", ephemeral=True)
    dias = (datetime.datetime.now(datetime.timezone.utc) - entrou).days
    await interaction.response.send_message(
        f"📅 **{membro.display_name}** entrou em {discord.utils.format_dt(entrou, 'D')} "
        f"({discord.utils.format_dt(entrou, 'R')}) — são **{dias} dias** no servidor!",
        allowed_mentions=discord.AllowedMentions.none(),
    )


@bot.tree.command(name="cargo", description="Mostra informações de um cargo")
@app_commands.describe(cargo="Qual cargo?")
@app_commands.guild_only()
async def cargo_cmd(interaction: discord.Interaction, cargo: discord.Role):
    embed = discord.Embed(title=f"Cargo: {cargo.name}", color=cargo.color)
    embed.add_field(name="ID", value=cargo.id, inline=True)
    embed.add_field(name="Cor", value=str(cargo.color), inline=True)
    embed.add_field(name="Membros", value=len(cargo.members), inline=True)
    embed.add_field(name="Posição", value=cargo.position, inline=True)
    embed.add_field(name="Mencionável", value="Sim" if cargo.mentionable else "Não", inline=True)
    embed.add_field(name="Separado na lista", value="Sim" if cargo.hoist else "Não", inline=True)
    embed.add_field(name="Criado em", value=discord.utils.format_dt(cargo.created_at, "D"), inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="canal", description="Mostra informações do canal atual")
@app_commands.guild_only()
async def canal(interaction: discord.Interaction):
    c = interaction.channel
    embed = discord.Embed(title=f"Canal: {getattr(c, 'name', 'desconhecido')}", color=discord.Color.green())
    embed.add_field(name="ID", value=c.id, inline=True)
    embed.add_field(name="Tipo", value=str(c.type).replace("_", " ").title(), inline=True)
    categoria = getattr(c, "category", None)
    embed.add_field(name="Categoria", value=categoria.name if categoria else "Nenhuma", inline=True)
    embed.add_field(name="Criado em", value=discord.utils.format_dt(c.created_at, "D"), inline=True)
    slow = getattr(c, "slowmode_delay", 0)
    embed.add_field(name="Modo lento", value=f"{slow}s" if slow else "Desligado", inline=True)
    embed.add_field(name="NSFW", value="Sim" if getattr(c, "nsfw", False) else "Não", inline=True)
    topico = getattr(c, "topic", None)
    if topico:
        embed.add_field(name="Tópico", value=topico[:1000], inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="avatar", description="Mostra o avatar de alguém")
@app_commands.describe(usuario="De quem? (vazio = o seu)")
async def avatar(interaction: discord.Interaction, usuario: discord.User = None):
    usuario = usuario or interaction.user
    embed = discord.Embed(title=f"Avatar de {usuario.display_name}", color=discord.Color.purple())
    embed.set_image(url=usuario.display_avatar.url)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="userinfo", description="Mostra informações de um membro")
@app_commands.describe(membro="Quem? (vazio = você)")
@app_commands.guild_only()
async def userinfo(interaction: discord.Interaction, membro: discord.Member = None):
    membro = membro or interaction.user
    cargos = [c.mention for c in reversed(membro.roles) if c != interaction.guild.default_role]

    embed = discord.Embed(title=str(membro), color=membro.color)
    embed.set_thumbnail(url=membro.display_avatar.url)
    embed.add_field(name="ID", value=membro.id, inline=False)
    embed.add_field(name="Conta criada", value=discord.utils.format_dt(membro.created_at, "D"), inline=True)
    embed.add_field(name="Entrou no servidor", value=discord.utils.format_dt(membro.joined_at, "D"), inline=True)
    embed.add_field(name=f"Cargos ({len(cargos)})", value=" ".join(cargos[:15]) or "Nenhum", inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="serverinfo", description="Mostra informações do servidor")
@app_commands.guild_only()
async def serverinfo(interaction: discord.Interaction):
    g = interaction.guild
    embed = discord.Embed(title=g.name, color=discord.Color.blurple())
    if g.icon:
        embed.set_thumbnail(url=g.icon.url)
    embed.add_field(name="Dono", value=f"<@{g.owner_id}>", inline=True)
    embed.add_field(name="Membros", value=g.member_count, inline=True)
    embed.add_field(name="Canais", value=len(g.channels), inline=True)
    embed.add_field(name="Cargos", value=len(g.roles), inline=True)
    embed.add_field(name="Criado em", value=discord.utils.format_dt(g.created_at, "D"), inline=True)
    await interaction.response.send_message(embed=embed)


# =====================================================
#                       DIVERSÃO
# =====================================================
@bot.tree.command(name="dado", description="Rola um ou mais dados")
@app_commands.describe(lados="Quantos lados tem o dado (2 a 1000)", quantidade="Quantos dados rolar (1 a 10)")
async def dado(
    interaction: discord.Interaction,
    lados: app_commands.Range[int, 2, 1000] = 6,
    quantidade: app_commands.Range[int, 1, 10] = 1,
):
    resultados = [random.randint(1, lados) for _ in range(quantidade)]
    if quantidade == 1:
        texto = f"🎲 Você rolou um d{lados} e tirou **{resultados[0]}**!"
    else:
        texto = f"🎲 {quantidade}d{lados}: {', '.join(map(str, resultados))} — total **{sum(resultados)}**"
    await interaction.response.send_message(texto)


@bot.tree.command(name="moeda", description="Cara ou coroa")
async def moeda(interaction: discord.Interaction):
    await interaction.response.send_message(f"🪙 Deu **{random.choice(['cara', 'coroa'])}**!")


RESPOSTAS_8BALL = [
    "Sim, com certeza! ✅", "Tudo indica que sim.", "Provavelmente sim.", "Sem dúvida!",
    "Pergunta de novo mais tarde... 🔮", "Não posso prever agora.", "Concentre-se e pergunte de novo.",
    "Eu não contaria com isso. 💀", "Minha resposta é não. ❌", "Muito duvidoso.", "As uvas dizem que não. 🍇",
]


@bot.tree.command(name="8ball", description="Faça uma pergunta para a bola mágica")
@app_commands.describe(pergunta="O que você quer saber?")
async def oito_ball(interaction: discord.Interaction, pergunta: str):
    await interaction.response.send_message(
        f"🎱 **{pergunta}**\n{random.choice(RESPOSTAS_8BALL)}",
        allowed_mentions=discord.AllowedMentions.none(),
    )


@bot.tree.command(name="ship", description="Calcula a porcentagem (fictícia!) de combinação entre duas pessoas")
@app_commands.describe(pessoa1="Primeira pessoa", pessoa2="Segunda pessoa (vazio = você)")
@app_commands.guild_only()
async def ship(interaction: discord.Interaction, pessoa1: discord.Member, pessoa2: discord.Member = None):
    pessoa2 = pessoa2 or interaction.user
    if pessoa1.id == pessoa2.id:
        pct = 100
        comentario = "Ame a si mesmo! 💖"
    else:
        pct = porcentagem_ship(pessoa1, pessoa2)
        if pct < 20:
            comentario = "Nem uma uva salva esse casal... 💀"
        elif pct < 40:
            comentario = "Melhor ficar só na amizade. 👀"
        elif pct < 60:
            comentario = "Tem potencial, mas precisa de esforço."
        elif pct < 80:
            comentario = "Olha só, está rolando algo aqui! 😏"
        elif pct < 100:
            comentario = "Combinação perfeita! Já pode marcar o casamento. 💍"
        else:
            comentario = "100%! O universo conspirou. 🍎💘"

    a, b = pessoa1.display_name, pessoa2.display_name
    nome_ship = a[: max(1, len(a) // 2)] + b[len(b) // 2:]
    cheio = pct // 10
    barra = "█" * cheio + "░" * (10 - cheio)
    await interaction.response.send_message(
        f"💘 **{a}** + **{b}** = **{nome_ship}**\n`{barra}` **{pct}%**\n{comentario}",
        allowed_mentions=discord.AllowedMentions.none(),
    )


CRIME_SUJEITOS = [
    "Um pato de chapéu", "O vizinho do andar de cima", "Uma capivara sem documento",
    "Um pombo com capa de super-herói", "Uma uva muito suspeita", "O gato do Wi-Fi",
    "Um tio do pavê", "Um pão de queijo fugitivo",
]
CRIME_ACOES = [
    "roubou 47 uvas da feira", "invadiu o servidor só para dar bom dia", "contrabandeou pão de queijo na fronteira",
    "trocou todas as senhas por 'senha123'", "desviou o controle remoto da sala", "falsificou um atestado de preguiça",
    "sequestrou o último pedaço de pizza", "deu spoiler do final do filme", "clonou o cafezinho do escritório",
]
CRIME_LOCAIS = [
    "no meio da madrugada", "durante o rodízio de pizza", "na fila do banco", "em plena segunda-feira",
    "no canal de memes", "durante a reunião que podia ser um e-mail", "num domingo de chuva",
]
CRIME_FUGAS = [
    "e fugiu de patinete", "e deixou um bilhete pedindo desculpa", "e foi visto comendo pipoca na cena do crime",
    "e escapou numa carroça de melancia", "e ainda deixou uma avaliação de 5 estrelas", "e até hoje nega tudo",
]
CRIME_PENAS = [
    "3 meses limpando o canal de memes", "ouvir a mesma música por 8 horas", "ser banido do rodízio de pizza",
    "pagar um suco de uva para todos", "escrever 100 vezes 'não vou mais roubar uvas'", "1 ano sem poder usar emojis",
]


@bot.tree.command(name="crime", description="Gera um crime completamente fictício e aleatório")
@app_commands.describe(suspeito="Quem é o suspeito? (vazio = aleatório)")
async def crime(interaction: discord.Interaction, suspeito: discord.Member = None):
    nome = suspeito.display_name if suspeito else random.choice(CRIME_SUJEITOS)
    texto = (
        f"🚨 **BOLETIM DE OCORRÊNCIA (100% FICTÍCIO)** 🚨\n"
        f"**{nome}** {random.choice(CRIME_ACOES)} {random.choice(CRIME_LOCAIS)} {random.choice(CRIME_FUGAS)}.\n"
        f"⚖️ **Sentença:** {random.choice(CRIME_PENAS)}."
    )
    await interaction.response.send_message(texto, allowed_mentions=discord.AllowedMentions.none())


@bot.tree.command(name="escolher", description="Escolhe uma opção de uma lista")
@app_commands.describe(opcoes="Opções separadas por | ou vírgula (ex.: pizza, sushi, lanche)")
async def escolher(interaction: discord.Interaction, opcoes: str):
    lista = separar_opcoes(opcoes)
    if len(lista) < 2:
        return await interaction.response.send_message("❌ Me dê pelo menos **2 opções**.", ephemeral=True)
    await interaction.response.send_message(
        f"🤔 Eu escolho... **{random.choice(lista)}**!",
        allowed_mentions=discord.AllowedMentions.none(),
    )


@bot.tree.command(name="roleta", description="Gira a roleta e sorteia uma opção")
@app_commands.describe(opcoes="Opções separadas por | ou vírgula")
async def roleta(interaction: discord.Interaction, opcoes: str):
    lista = separar_opcoes(opcoes)
    if len(lista) < 2:
        return await interaction.response.send_message("❌ Me dê pelo menos **2 opções**.", ephemeral=True)
    sem_mencoes = discord.AllowedMentions.none()
    await interaction.response.send_message("🎡 Girando a roleta...", allowed_mentions=sem_mencoes)
    await asyncio.sleep(2)
    await interaction.edit_original_response(
        content=f"🎡 A roleta parou em... **{random.choice(lista)}**!",
        allowed_mentions=sem_mencoes,
    )


FRASES = [
    "Uma uva por dia mantém o tédio longe. 🍇",
    "Nem toda maçã é inocente. 🍎",
    "Quem ri por último provavelmente não entendeu a piada.",
    "Hoje é um ótimo dia para não fazer nada com muita dedicação.",
    "Se a vida te der limões, pergunte onde estão as uvas. 🍋",
    "Eu moderar, tu moderas, ele só faz bagunça.",
    "Calma, respira. Depois reclama.",
    "O segredo do sucesso é ter uma fruta no bolso e fé no coração.",
    "Todo mundo tem um lado bom. O meu é doce. 🍎",
    "Cada spam apagado é uma uva salva. 🍇",
]


@bot.tree.command(name="frase", description="Gera uma frase aleatória")
async def frase(interaction: discord.Interaction):
    await interaction.response.send_message(f"💬 {random.choice(FRASES)}")


@bot.tree.command(name="invertido", description="Escreve seu texto ao contrário")
@app_commands.describe(texto="O texto para inverter")
async def invertido(interaction: discord.Interaction, texto: app_commands.Range[str, 1, 1000]):
    await interaction.response.send_message(texto[::-1], allowed_mentions=discord.AllowedMentions.none())


@bot.tree.command(name="emoji", description="Transforma um texto em letras de emoji")
@app_commands.describe(texto="O texto (letras, números, ! e ?)")
async def emoji(interaction: discord.Interaction, texto: app_commands.Range[str, 1, 60]):
    resultado = emojificar(texto)
    if not resultado.strip():
        return await interaction.response.send_message("❌ Use letras, números, `!` ou `?`.", ephemeral=True)
    await interaction.response.send_message(resultado)


FATOS = [
    "Os polvos têm três corações. 🐙",
    "Vênus gira tão devagar que um dia lá dura mais que um ano lá.",
    "As maçãs boiam na água porque cerca de 25% do seu volume é ar. 🍎",
    "Do ponto de vista da botânica, a uva é classificada como uma baga (berry). 🍇",
    "Os tubarões já existiam antes de existirem árvores no planeta. 🦈",
    "A capivara é o maior roedor do mundo. 🦫",
    "As fezes dos wombats têm formato de cubo.",
    "A Torre Eiffel pode crescer alguns centímetros no verão por causa da dilatação do metal.",
    "O mel pode durar milhares de anos sem estragar.",
    "Botanicamente, a banana é considerada uma baga, mas o morango não. 🍌",
]


@bot.tree.command(name="fato", description="Conta uma curiosidade aleatória")
async def fato(interaction: discord.Interaction):
    await interaction.response.send_message(f"📚 **Você sabia?** {random.choice(FATOS)}")


# =====================================================
#               EXCLUSIVOS DA MODERAMAÇA
# =====================================================
HUMORES = [
    "Feliz 🍎",
    "Desconfiada 👀",
    "Irritada 😤",
    "Pensando em uvas 🍇",
    "Não contaria com isso. 💀",
    "Com sono, mas moderando 😴",
    "Dramática 🎭",
    "Misteriosa 🔮",
    "Com fome de fruta 🍌",
    "Pronta para banir (mentira... ou não) 🔨",
]


@bot.tree.command(name="humor", description="Mostra o humor aleatório da Moderamaça")
async def humor(interaction: discord.Interaction):
    await interaction.response.send_message(f"**Humor:** {random.choice(HUMORES)}")


@bot.tree.command(name="maça", description="Mostra informações sobre a própria Moderamaça")
async def maca(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🍎 Moderamaça",
        description="A moderadora mais frutífera do Discord.",
        color=discord.Color.red(),
    )
    embed.set_thumbnail(url=bot.user.display_avatar.url)
    embed.add_field(name="Servidores", value=len(bot.guilds), inline=True)
    embed.add_field(name="Latência", value=f"{round(bot.latency * 1000)} ms", inline=True)
    embed.add_field(name="Comandos", value=len(bot.tree.get_commands()), inline=True)
    embed.add_field(name="Uvas vistas", value=f"{uvas['total']} 🍇", inline=True)
    embed.add_field(name="Nasceu em", value=discord.utils.format_dt(bot.user.created_at, "D"), inline=True)
    embed.add_field(name="Feita com", value=f"Python {platform.python_version()} + discord.py {discord.__version__}", inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="uva", description="Mostra quantas vezes a palavra uva foi falada")
async def uva(interaction: discord.Interaction):
    total = uvas["total"]
    meus = uvas["usuarios"].get(str(interaction.user.id), 0)

    ranking = sorted(uvas["usuarios"].items(), key=lambda x: x[1], reverse=True)[:3]
    texto_rank = "\n".join(
        f"{i}. <@{uid}> — {qtd} 🍇" for i, (uid, qtd) in enumerate(ranking, start=1)
    ) or "Ninguém falou de uva ainda..."

    await interaction.response.send_message(
        f"🍇 A palavra **uva** já foi falada **{total}** vezes!\n"
        f"Você falou **{meus}** vezes.\n\n"
        f"**Top uveiros:**\n{texto_rank}",
        allowed_mentions=discord.AllowedMentions.none(),
    )


@bot.tree.command(name="uvausuario", description="Mostra o histórico de uvas de um usuário")
@app_commands.describe(usuario="De quem? (vazio = você)")
async def uvausuario(interaction: discord.Interaction, usuario: discord.User = None):
    usuario = usuario or interaction.user
    uid = str(usuario.id)
    total = uvas["usuarios"].get(uid, 0)

    if total == 0:
        return await interaction.response.send_message(
            f"🍇 **{usuario.display_name}** ainda não falou nenhuma uva. Suspeito... 👀"
        )

    ranking = sorted(uvas["usuarios"].items(), key=lambda x: x[1], reverse=True)
    posicao = [u for u, _ in ranking].index(uid) + 1

    embed = discord.Embed(title=f"🍇 Histórico de uvas de {usuario.display_name}", color=discord.Color.purple())
    embed.set_thumbnail(url=usuario.display_avatar.url)
    embed.add_field(name="Total de uvas", value=total, inline=True)
    embed.add_field(name="Posição no ranking", value=f"{posicao}º de {len(ranking)}", inline=True)
    embed.add_field(name="Melhor mensagem", value=f"{uvas['melhores'].get(uid, 0)} uvas de uma vez", inline=True)
    embed.add_field(name="Primeira uva", value=data_fmt(uvas["primeira"].get(uid)), inline=True)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="recorde", description="Mostra quem já mandou mais uvas em uma única mensagem")
async def recorde(interaction: discord.Interaction):
    rec = uvas["recorde"]
    if not rec["qtd"]:
        return await interaction.response.send_message("🍇 Ainda não tem recorde. Alguém manda uma uva aí!")
    await interaction.response.send_message(
        f"🏆 **Recorde de uvas numa mensagem:** {rec['qtd']} 🍇\n"
        f"Quem fez: <@{rec['usuario']}>\n"
        f"Quando: {data_fmt(rec['data'], 'f')}",
        allowed_mentions=discord.AllowedMentions.none(),
    )


@bot.tree.command(name="frutometro", description="Mostra as estatísticas de frutas registradas")
async def frutometro(interaction: discord.Interaction):
    contagem = {"🍇 uva": uvas["total"]}
    contagem.update(uvas["frutas"])
    ordenado = sorted(contagem.items(), key=lambda x: x[1], reverse=True)

    if not any(qtd for _, qtd in ordenado):
        return await interaction.response.send_message("🍽️ Nenhuma fruta registrada ainda...")

    linhas = "\n".join(f"**{nome}** — {qtd}" for nome, qtd in ordenado if qtd > 0)
    lider, qtd_lider = ordenado[0]
    embed = discord.Embed(title="🍉 Frutômetro", description=linhas, color=discord.Color.green())
    embed.set_footer(text=f"Fruta mais falada: {lider} ({qtd_lider}x)")
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="idade", description="Mostra há quanto tempo a Moderamaça está online")
async def idade(interaction: discord.Interaction):
    segundos = (datetime.datetime.now(datetime.timezone.utc) - INICIO).total_seconds()
    await interaction.response.send_message(f"⏳ Estou online há **{formatar_duracao(segundos)}** (desde a última inicialização).")


EASTER_EGGS = [
    "🍇 Você achou um ovo de páscoa... de uva. Parabéns?",
    "🍎 Dizem que uma maçã por dia afasta o médico. Eu afasto os spammers.",
    "👀 Eu sei o que você digitou às 3 da manhã.",
    "🔮 Mensagem secreta: a próxima uva é por conta da casa.",
    "🥚 Esse não era o ovo que você procurava. Tente de novo!",
    "📢 Aviso: o bot é só um aplicativo. A moderação é... uma moda passageira.",
    "🤫 Psiu... a senha do cofre é 'uva'. Não conta pra ninguém.",
]


@bot.tree.command(name="easteregg", description="Revela surpresas escondidas")
async def easteregg(interaction: discord.Interaction):
    if random.random() < 0.05:
        return await interaction.response.send_message(
            "✨🥇 **OVO DOURADO!** 🥇✨\nSó 5% das pessoas encontram esse. Você é lendário(a)! 🍇🍎🍌"
        )
    await interaction.response.send_message(random.choice(EASTER_EGGS))


MANIFESTO = [
    "Todas as uvas nascem iguais e merecem ser contadas.",
    "Nenhum spam passará despercebido.",
    "A maçã é a rainha das frutas (e a moderadora das conversas).",
    "O ban é um último recurso. O primeiro é o bom senso.",
    "Quem fala de uva é amigo; quem fala de chuva... também é, só não conta.",
    "Em caso de dúvida, pergunte ao `/8ball`.",
    "Sempre existirá espaço para mais uma fruta no Frutômetro.",
]


@bot.tree.command(name="manifesto", description="Mostra o manifesto oficial da Moderamaça")
async def manifesto(interaction: discord.Interaction):
    texto = "\n".join(f"**{i}.** {item}" for i, item in enumerate(MANIFESTO, start=1))
    embed = discord.Embed(title="📜 O Manifesto Oficial da Moderamaça", description=texto, color=discord.Color.red())
    embed.set_footer(text="Assinado: 🍎 Moderamaça, a diva")
    await interaction.response.send_message(embed=embed)


# =====================================================
#                       MODERAÇÃO
# =====================================================
def checar_hierarquia(interaction: discord.Interaction, alvo: discord.Member):
    """Retorna uma mensagem de erro se não puder punir o alvo, ou None se estiver tudo certo."""
    guild = interaction.guild
    if alvo.id == interaction.user.id:
        return "Você não pode fazer isso com você mesmo 😅"
    if alvo.id == bot.user.id:
        return "Eu não vou fazer isso comigo 😅"
    if alvo.id == guild.owner_id:
        return "Não dá para punir o dono do servidor."
    if interaction.user.id != guild.owner_id and alvo.top_role >= interaction.user.top_role:
        return "Esse membro tem um cargo igual ou maior que o seu."
    if alvo.top_role >= guild.me.top_role:
        return (
            f"O cargo do bot (**{guild.me.top_role.name}**) precisa estar acima do cargo de "
            f"{alvo.display_name} (**{alvo.top_role.name}**)."
        )
    return None


@bot.tree.command(name="limpar", description="Apaga uma quantidade de mensagens do canal")
@app_commands.describe(quantidade="Quantas mensagens apagar (1 a 100)")
@app_commands.default_permissions(manage_messages=True)
@app_commands.checks.has_permissions(manage_messages=True)
@app_commands.guild_only()
async def limpar(interaction: discord.Interaction, quantidade: app_commands.Range[int, 1, 100]):
    await interaction.response.defer(ephemeral=True)
    apagadas = await interaction.channel.purge(limit=quantidade)
    await interaction.followup.send(f"🧹 {len(apagadas)} mensagens apagadas!", ephemeral=True)


@bot.tree.command(name="kick", description="Expulsa um membro do servidor")
@app_commands.describe(membro="Quem será expulso", motivo="Motivo da expulsão (opcional)")
@app_commands.default_permissions(kick_members=True)
@app_commands.checks.has_permissions(kick_members=True)
@app_commands.guild_only()
async def kick(interaction: discord.Interaction, membro: discord.Member, motivo: str = "Sem motivo informado"):
    erro = checar_hierarquia(interaction, membro)
    if erro:
        return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

    await interaction.response.defer()

    try:
        await membro.send(f"👢 Você foi expulso de **{interaction.guild.name}**.\nMotivo: {motivo}")
    except (discord.Forbidden, discord.HTTPException):
        pass

    try:
        await membro.kick(reason=f"{interaction.user} — {motivo}")
    except discord.Forbidden:
        return await interaction.followup.send("❌ Não tenho permissão para expulsar esse membro.", ephemeral=True)

    await registrar_punicao(interaction.guild, membro.id, "expulsão", interaction.user, motivo)
    await interaction.followup.send(f"👢 **{membro}** foi expulso.\nMotivo: {motivo}")


@bot.tree.command(name="ban", description="Bane alguém (mesmo que já tenha saído do servidor)")
@app_commands.describe(
    usuario="Quem será banido (pode ser alguém que já saiu)",
    motivo="Motivo do banimento (opcional)",
    apagar_dias="Apagar mensagens dos últimos X dias (0 a 7)",
)
@app_commands.default_permissions(ban_members=True)
@app_commands.checks.has_permissions(ban_members=True)
@app_commands.guild_only()
async def ban(
    interaction: discord.Interaction,
    usuario: discord.User,
    motivo: str = "Sem motivo informado",
    apagar_dias: app_commands.Range[int, 0, 7] = 0,
):
    if usuario.id in (interaction.user.id, bot.user.id):
        return await interaction.response.send_message("❌ Não dá para banir esse usuário 😅", ephemeral=True)

    membro = interaction.guild.get_member(usuario.id)
    if membro:
        erro = checar_hierarquia(interaction, membro)
        if erro:
            return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

    await interaction.response.defer()

    try:
        await usuario.send(f"🔨 Você foi banido de **{interaction.guild.name}**.\nMotivo: {motivo}")
    except (discord.Forbidden, discord.HTTPException):
        pass

    try:
        await interaction.guild.ban(
            usuario,
            reason=f"{interaction.user} — {motivo}",
            delete_message_seconds=apagar_dias * 86400,
        )
    except discord.Forbidden:
        return await interaction.followup.send("❌ Não tenho permissão para banir esse usuário.", ephemeral=True)

    await registrar_punicao(interaction.guild, usuario.id, "banimento", interaction.user, motivo)
    await interaction.followup.send(f"🔨 **{usuario}** foi banido.\nMotivo: {motivo}")


@bot.tree.command(name="unban", description="Remove o banimento de alguém pelo ID")
@app_commands.describe(user_id="ID do usuário banido")
@app_commands.default_permissions(ban_members=True)
@app_commands.checks.has_permissions(ban_members=True)
@app_commands.guild_only()
async def unban(interaction: discord.Interaction, user_id: str):
    try:
        usuario = await bot.fetch_user(int(user_id))
        await interaction.guild.unban(usuario)
    except ValueError:
        return await interaction.response.send_message("❌ Isso não parece um ID válido.", ephemeral=True)
    except discord.NotFound:
        return await interaction.response.send_message("❌ Esse usuário não está banido (ou o ID está errado).", ephemeral=True)
    except discord.Forbidden:
        return await interaction.response.send_message("❌ Não tenho permissão para desbanir.", ephemeral=True)

    await registrar_punicao(interaction.guild, usuario.id, "desbanimento", interaction.user, "—")
    await interaction.response.send_message(f"✅ **{usuario}** foi desbanido.")


@bot.tree.command(name="silenciar", description="Deixa um membro em silêncio por um tempo (timeout)")
@app_commands.describe(
    membro="Quem será silenciado",
    minutos="Por quantos minutos (1 a 40320 = 28 dias)",
    motivo="Motivo (opcional)",
)
@app_commands.default_permissions(moderate_members=True)
@app_commands.checks.has_permissions(moderate_members=True)
@app_commands.guild_only()
async def silenciar(
    interaction: discord.Interaction,
    membro: discord.Member,
    minutos: app_commands.Range[int, 1, 40320],
    motivo: str = "Sem motivo informado",
):
    erro = checar_hierarquia(interaction, membro)
    if erro:
        return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)

    await interaction.response.defer()

    try:
        await membro.timeout(datetime.timedelta(minutes=minutos), reason=f"{interaction.user} — {motivo}")
    except discord.Forbidden:
        return await interaction.followup.send("❌ Não tenho permissão para silenciar esse membro.", ephemeral=True)

    await registrar_punicao(interaction.guild, membro.id, f"silêncio ({minutos} min)", interaction.user, motivo)
    await interaction.followup.send(f"🔇 **{membro}** foi silenciado por **{minutos} min**.\nMotivo: {motivo}")


@bot.tree.command(name="dessilenciar", description="Tira o silêncio (timeout) de um membro")
@app_commands.describe(membro="Quem terá o silêncio removido")
@app_commands.default_permissions(moderate_members=True)
@app_commands.checks.has_permissions(moderate_members=True)
@app_commands.guild_only()
async def dessilenciar(interaction: discord.Interaction, membro: discord.Member):
    await interaction.response.defer()
    try:
        await membro.timeout(None, reason=f"Removido por {interaction.user}")
    except discord.Forbidden:
        return await interaction.followup.send("❌ Não tenho permissão para fazer isso.", ephemeral=True)

    await interaction.followup.send(f"🔊 **{membro}** pode falar de novo!")

# =====================================================
#          EVENTOS EXTRAS (uso de comandos, raid mode)
# =====================================================
@bot.event
async def on_app_command_completion(interaction: discord.Interaction, command):
    nome = command.qualified_name
    dados["usos"][nome] = dados["usos"].get(nome, 0) + 1
    salvar_dados()


@bot.event
async def on_member_join(member: discord.Member):
    cfg = dados["raidmode"].get(str(member.guild.id))
    if not cfg or not cfg.get("ativo") or member.bot:
        return
    idade_conta = (datetime.datetime.now(datetime.timezone.utc) - member.created_at).days
    if idade_conta < cfg.get("dias", 7):
        try:
            await member.send(
                f"🚨 O servidor **{member.guild.name}** está com a proteção anti-raid ligada e só aceita contas "
                f"com mais de {cfg.get('dias', 7)} dias. Tente entrar de novo mais tarde!"
            )
        except (discord.Forbidden, discord.HTTPException):
            pass
        try:
            await member.kick(reason=f"Raid mode: conta com {idade_conta} dia(s)")
        except discord.Forbidden:
            await log_mod(member.guild, f"🚨 Raid mode: não consegui expulsar {member.mention} (conta com {idade_conta} dia(s)).")
            return
        await registrar_punicao(member.guild, member.id, "expulsão (raid mode)", bot.user, f"Conta com {idade_conta} dia(s)")
    else:
        await log_mod(member.guild, f"👀 Raid mode ativo: {member.mention} entrou (conta com {idade_conta} dias).")


# =====================================================
#                     LEMBRETES
# =====================================================
async def executar_lembrete(item):
    await asyncio.sleep(max(0, item["quando"] - time.time()))
    if item not in dados["lembretes"]:
        return  # foi cancelado
    dados["lembretes"].remove(item)
    salvar_dados()

    permitido = discord.AllowedMentions(users=[discord.Object(id=item["user"])])
    canal = bot.get_channel(item["canal"])
    try:
        if canal is None:
            raise AttributeError
        await canal.send(f"⏰ <@{item['user']}>, lembrete: {item['texto']}", allowed_mentions=permitido)
    except (discord.Forbidden, discord.HTTPException, AttributeError):
        try:
            usuario = await bot.fetch_user(item["user"])
            await usuario.send(f"⏰ Lembrete: {item['texto']}")
        except (discord.Forbidden, discord.HTTPException):
            pass


def agendar_lembrete(item):
    tarefa = asyncio.create_task(executar_lembrete(item))
    TAREFAS.add(tarefa)
    tarefa.add_done_callback(TAREFAS.discard)


def quando_fmt(ts, estilo="R"):
    return discord.utils.format_dt(datetime.datetime.fromtimestamp(ts, datetime.timezone.utc), estilo)


@bot.tree.command(name="lembrete", description="Cria um lembrete para você")
@app_commands.describe(minutos="Daqui a quantos minutos (1 a 10080 = 7 dias)", texto="Do que devo te lembrar?")
@app_commands.guild_only()
async def lembrete(
    interaction: discord.Interaction,
    minutos: app_commands.Range[int, 1, 10080],
    texto: app_commands.Range[str, 1, 500],
):
    meus = [l for l in dados["lembretes"] if l["user"] == interaction.user.id]
    if len(meus) >= 10:
        return await interaction.response.send_message(
            "❌ Você já tem 10 lembretes ativos. Cancele algum com `/lembretes`.", ephemeral=True
        )
    item = {
        "id": dados["prox_id"]["lembrete"],
        "user": interaction.user.id,
        "canal": interaction.channel_id,
        "quando": time.time() + minutos * 60,
        "texto": texto,
    }
    dados["prox_id"]["lembrete"] += 1
    dados["lembretes"].append(item)
    salvar_dados()
    agendar_lembrete(item)
    await interaction.response.send_message(
        f"⏰ Fechado! Lembrete **#{item['id']}** {quando_fmt(item['quando'])}: {texto}",
        ephemeral=True,
        allowed_mentions=discord.AllowedMentions.none(),
    )


@bot.tree.command(name="lembretes", description="Lista (ou cancela) seus lembretes ativos")
@app_commands.describe(cancelar="Número de um lembrete para cancelar (opcional)")
async def lembretes(interaction: discord.Interaction, cancelar: int = None):
    meus = sorted([l for l in dados["lembretes"] if l["user"] == interaction.user.id], key=lambda l: l["quando"])
    sem_mencoes = discord.AllowedMentions.none()

    if cancelar is not None:
        alvo = next((l for l in meus if l["id"] == cancelar), None)
        if not alvo:
            return await interaction.response.send_message("❌ Não achei esse lembrete na sua lista.", ephemeral=True)
        dados["lembretes"].remove(alvo)
        salvar_dados()
        return await interaction.response.send_message(f"🗑️ Lembrete **#{cancelar}** cancelado.", ephemeral=True)

    if not meus:
        return await interaction.response.send_message(
            "⏰ Você não tem lembretes ativos. Crie um com `/lembrete`.", ephemeral=True
        )
    linhas = [f"**#{l['id']}** — {quando_fmt(l['quando'])} — {l['texto'][:80]}" for l in meus]
    await interaction.response.send_message(
        "⏰ **Seus lembretes:**\n" + "\n".join(linhas), ephemeral=True, allowed_mentions=sem_mencoes
    )


# =====================================================
#                  CONFIGURAÇÃO DOS CANAIS
# =====================================================
@bot.tree.command(name="configurar", description="Define os canais de sugestões, denúncias e logs")
@app_commands.describe(tipo="O que configurar", canal="Qual canal usar")
@app_commands.choices(tipo=[
    app_commands.Choice(name="Sugestões", value="sugestoes"),
    app_commands.Choice(name="Denúncias (deixe privado para a moderação)", value="denuncias"),
    app_commands.Choice(name="Logs da moderação", value="logs"),
])
@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
@app_commands.guild_only()
async def configurar(interaction: discord.Interaction, tipo: str, canal: discord.TextChannel):
    config_do_servidor(interaction.guild_id)[tipo] = canal.id
    salvar_dados()
    await interaction.response.send_message(f"✅ Canal de **{tipo}** definido para {canal.mention}.", ephemeral=True)


# =====================================================
#                      ÚTEIS (novos)
# =====================================================
@bot.tree.command(name="sugestao", description="Envia uma sugestão para o canal de sugestões")
@app_commands.describe(texto="Qual a sua sugestão?")
@app_commands.guild_only()
async def sugestao(interaction: discord.Interaction, texto: app_commands.Range[str, 1, 1000]):
    await interaction.response.defer(ephemeral=True)
    canal_id = config_do_servidor(interaction.guild_id).get("sugestoes")
    canal = interaction.guild.get_channel(canal_id) if canal_id else interaction.channel

    embed = discord.Embed(title="💡 Nova sugestão", description=texto, color=discord.Color.gold())
    embed.set_author(name=interaction.user.display_name, icon_url=interaction.user.display_avatar.url)
    embed.timestamp = datetime.datetime.now(datetime.timezone.utc)
    try:
        msg = await canal.send(embed=embed)
        await msg.add_reaction("✅")
        await msg.add_reaction("❌")
    except (discord.Forbidden, discord.HTTPException):
        return await interaction.followup.send("❌ Não consegui enviar a sugestão nesse canal.", ephemeral=True)
    await interaction.followup.send(f"✅ Sugestão enviada em {canal.mention}!", ephemeral=True)


@bot.tree.command(name="denunciar", description="Envia uma denúncia privada para a moderação")
@app_commands.describe(membro="Quem você quer denunciar", motivo="O que aconteceu?", anonima="Esconder o seu nome?")
@app_commands.guild_only()
async def denunciar(
    interaction: discord.Interaction,
    membro: discord.Member,
    motivo: app_commands.Range[str, 1, 1000],
    anonima: bool = False,
):
    canal_id = config_do_servidor(interaction.guild_id).get("denuncias")
    canal = interaction.guild.get_channel(canal_id) if canal_id else None
    if not canal:
        return await interaction.response.send_message(
            "❌ O canal de denúncias ainda não foi configurado. Avise um administrador (`/configurar`).",
            ephemeral=True,
        )
    await interaction.response.defer(ephemeral=True)

    embed = discord.Embed(title="🚨 Nova denúncia", color=discord.Color.red())
    embed.add_field(name="Denunciado", value=f"{membro.mention} (`{membro.id}`)", inline=False)
    embed.add_field(name="Motivo", value=motivo, inline=False)
    embed.add_field(name="Enviada por", value="Anônimo" if anonima else interaction.user.mention, inline=True)
    embed.add_field(name="Canal de origem", value=interaction.channel.mention, inline=True)
    embed.timestamp = datetime.datetime.now(datetime.timezone.utc)
    try:
        await canal.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    except (discord.Forbidden, discord.HTTPException):
        return await interaction.followup.send("❌ Não consegui enviar a denúncia para a moderação.", ephemeral=True)
    await interaction.followup.send("✅ Denúncia enviada para a moderação. Obrigada por avisar!", ephemeral=True)


@bot.tree.command(name="contador", description="Cria e gerencia contadores personalizados")
@app_commands.describe(
    acao="O que fazer",
    nome="Nome do contador (não precisa para listar)",
    valor="Quanto somar ou subtrair (padrão 1)",
)
@app_commands.choices(acao=[
    app_commands.Choice(name="Criar", value="criar"),
    app_commands.Choice(name="Somar", value="somar"),
    app_commands.Choice(name="Subtrair", value="subtrair"),
    app_commands.Choice(name="Ver", value="ver"),
    app_commands.Choice(name="Zerar", value="zerar"),
    app_commands.Choice(name="Apagar", value="apagar"),
    app_commands.Choice(name="Listar todos", value="listar"),
])
@app_commands.guild_only()
async def contador(
    interaction: discord.Interaction,
    acao: str,
    nome: app_commands.Range[str, 1, 30] = None,
    valor: app_commands.Range[int, 1, 1000000] = 1,
):
    contadores = dados["contadores"].setdefault(str(interaction.guild_id), {})
    sem_mencoes = discord.AllowedMentions.none()

    if acao == "listar":
        if not contadores:
            return await interaction.response.send_message("🔢 Nenhum contador criado ainda. Use a ação **Criar**.")
        linhas = "\n".join(f"**{n}** — {v}" for n, v in sorted(contadores.items()))
        return await interaction.response.send_message(f"🔢 **Contadores do servidor:**\n{linhas}", allowed_mentions=sem_mencoes)

    if not nome:
        return await interaction.response.send_message("❌ Diga o **nome** do contador.", ephemeral=True)
    chave = nome.strip().lower()

    if acao == "criar":
        if chave in contadores:
            return await interaction.response.send_message("❌ Já existe um contador com esse nome.", ephemeral=True)
        if len(contadores) >= 25:
            return await interaction.response.send_message("❌ Limite de 25 contadores atingido.", ephemeral=True)
        contadores[chave] = 0
        msg = f"🔢 Contador **{chave}** criado com valor **0**."
    elif acao in ("somar", "subtrair"):
        if chave not in contadores and len(contadores) >= 25:
            return await interaction.response.send_message("❌ Limite de 25 contadores atingido.", ephemeral=True)
        contadores[chave] = contadores.get(chave, 0) + (valor if acao == "somar" else -valor)
        msg = f"🔢 **{chave}**: agora é **{contadores[chave]}**."
    elif chave not in contadores:
        return await interaction.response.send_message("❌ Não existe contador com esse nome.", ephemeral=True)
    elif acao == "ver":
        msg = f"🔢 **{chave}**: **{contadores[chave]}**."
    elif acao == "zerar":
        contadores[chave] = 0
        msg = f"🔢 **{chave}** foi zerado."
    else:  # apagar
        del contadores[chave]
        msg = f"🗑️ Contador **{chave}** apagado."

    salvar_dados()
    await interaction.response.send_message(msg, allowed_mentions=sem_mencoes)


OPERADORES = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
}
FUNCOES_MATEMATICAS = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan, "log": math.log,
    "log10": math.log10, "abs": abs, "round": round, "floor": math.floor, "ceil": math.ceil,
}
CONSTANTES_MATEMATICAS = {"pi": math.pi, "e": math.e}


def avaliar(no):
    if isinstance(no, ast.Expression):
        return avaliar(no.body)
    if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)) and not isinstance(no.value, bool):
        return no.value
    if isinstance(no, ast.BinOp) and type(no.op) in OPERADORES:
        esq, dire = avaliar(no.left), avaliar(no.right)
        if isinstance(no.op, ast.Pow) and abs(dire) > 1000:
            raise ValueError("expoente muito grande")
        res = OPERADORES[type(no.op)](esq, dire)
        if isinstance(res, int) and res.bit_length() > 20000:
            raise ValueError("número grande demais")
        return res
    if isinstance(no, ast.UnaryOp) and isinstance(no.op, (ast.UAdd, ast.USub)):
        v = avaliar(no.operand)
        return v if isinstance(no.op, ast.UAdd) else -v
    if isinstance(no, ast.Name) and no.id in CONSTANTES_MATEMATICAS:
        return CONSTANTES_MATEMATICAS[no.id]
    if isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and no.func.id in FUNCOES_MATEMATICAS and not no.keywords:
        return FUNCOES_MATEMATICAS[no.func.id](*[avaliar(a) for a in no.args])
    raise ValueError("expressão não permitida")


def formatar_numero(v):
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            raise ValueError("resultado inválido")
        if v.is_integer() and abs(v) < 1e15:
            return str(int(v))
        return f"{v:.10g}"
    return str(v)


@bot.tree.command(name="calcular", description="Faz operações matemáticas")
@app_commands.describe(expressao="Ex.: 2+2*5, (10-3)^2, sqrt(144), 15/4")
async def calcular(interaction: discord.Interaction, expressao: app_commands.Range[str, 1, 200]):
    limpa = expressao.replace("^", "**").replace("×", "*").replace("÷", "/")
    limpa = re.sub(r"(?<=\d),(?=\d)", ".", limpa)  # vírgula decimal: 3,5 vira 3.5
    texto_exibido = expressao.replace("`", "'")
    try:
        resultado = formatar_numero(avaliar(ast.parse(limpa.strip(), mode="eval")))
    except ZeroDivisionError:
        return await interaction.response.send_message("❌ Não dá para dividir por zero 💀", ephemeral=True)
    except (ValueError, SyntaxError, TypeError, OverflowError, RecursionError) as erro:
        return await interaction.response.send_message(f"❌ Não consegui calcular isso ({erro}).", ephemeral=True)
    await interaction.response.send_message(f"🧮 `{texto_exibido}` = **{resultado}**")


@bot.tree.command(name="convite", description="Mostra informações de um convite do Discord")
@app_commands.describe(link="Link ou código do convite")
async def convite(interaction: discord.Interaction, link: str):
    codigo = link.strip().split("?")[0].rstrip("/").split("/")[-1]
    if not re.fullmatch(r"[A-Za-z0-9-]{2,32}", codigo):
        return await interaction.response.send_message("❌ Isso não parece um convite válido.", ephemeral=True)
    await interaction.response.defer()
    try:
        inv = await bot.fetch_invite(codigo, with_counts=True)
    except (discord.NotFound, discord.HTTPException):
        return await interaction.followup.send("❌ Convite inválido ou expirado.", ephemeral=True)

    embed = discord.Embed(title=f"Convite: {inv.guild.name if inv.guild else 'servidor desconhecido'}", color=discord.Color.blurple())
    if inv.channel:
        embed.add_field(name="Canal", value=f"#{inv.channel.name}", inline=True)
    if inv.approximate_member_count is not None:
        embed.add_field(name="Membros", value=inv.approximate_member_count, inline=True)
    if inv.approximate_presence_count is not None:
        embed.add_field(name="Online", value=inv.approximate_presence_count, inline=True)
    if inv.inviter:
        embed.add_field(name="Criado por", value=str(inv.inviter), inline=True)
    embed.add_field(name="Expira", value=discord.utils.format_dt(inv.expires_at, "R") if inv.expires_at else "Nunca", inline=True)
    await interaction.followup.send(embed=embed)


@bot.tree.command(name="pollresultado", description="Mostra o resultado de uma enquete criada pelo bot")
@app_commands.describe(mensagem_id="ID da mensagem da enquete (botão direito → Copiar ID)")
@app_commands.guild_only()
async def pollresultado(interaction: discord.Interaction, mensagem_id: str):
    try:
        msg = await interaction.channel.fetch_message(int(mensagem_id))
    except (ValueError, discord.NotFound):
        return await interaction.response.send_message("❌ Não achei essa mensagem neste canal.", ephemeral=True)
    except discord.Forbidden:
        return await interaction.response.send_message("❌ Não tenho permissão para ler essa mensagem.", ephemeral=True)

    if msg.author.id != bot.user.id or not msg.embeds or not (msg.embeds[0].title or "").startswith("📊"):
        return await interaction.response.send_message("❌ Essa mensagem não é uma enquete criada por mim.", ephemeral=True)

    embed_original = msg.embeds[0]
    pergunta = embed_original.title[1:].strip()
    linhas = [l for l in (embed_original.description or "").split("\n") if l.strip()]
    contagem = {str(r.emoji): max(0, r.count - (1 if r.me else 0)) for r in msg.reactions}

    resultados = []
    for i, linha in enumerate(linhas[: len(NUMEROS_EMOJI)]):
        emoji = NUMEROS_EMOJI[i]
        nome = linha[len(emoji):].strip() if linha.startswith(emoji) else linha
        resultados.append((nome, contagem.get(emoji, 0)))

    total = sum(v for _, v in resultados)
    maior = max((v for _, v in resultados), default=0)
    texto = []
    for nome, votos in resultados:
        pct = round(votos / total * 100) if total else 0
        barra = "█" * (pct // 10) + "░" * (10 - pct // 10)
        coroa = " 👑" if votos == maior and total else ""
        texto.append(f"**{nome}**{coroa}\n`{barra}` {votos} voto(s) — {pct}%")

    embed = discord.Embed(title=f"📊 Resultado: {pergunta}", description="\n\n".join(texto) or "Sem opções.", color=discord.Color.green())
    embed.set_footer(text=f"Total de votos: {total}")
    await interaction.response.send_message(embed=embed, allowed_mentions=discord.AllowedMentions.none())


# =====================================================
#                  MODERAÇÃO (novos)
# =====================================================
@bot.tree.command(name="aviso", description="Envia uma advertência a um membro")
@app_commands.describe(membro="Quem recebe o aviso", motivo="Motivo do aviso")
@app_commands.default_permissions(moderate_members=True)
@app_commands.checks.has_permissions(moderate_members=True)
@app_commands.guild_only()
async def aviso(interaction: discord.Interaction, membro: discord.Member, motivo: app_commands.Range[str, 1, 500]):
    if membro.bot or membro.id == interaction.user.id:
        return await interaction.response.send_message("❌ Não dá para avisar esse membro.", ephemeral=True)
    if interaction.user.id != interaction.guild.owner_id and membro.top_role >= interaction.user.top_role:
        return await interaction.response.send_message("❌ Esse membro tem um cargo igual ou maior que o seu.", ephemeral=True)

    await interaction.response.defer()
    lista = dados["avisos"].setdefault(str(interaction.guild_id), {}).setdefault(str(membro.id), [])
    aviso_id = dados["prox_id"]["aviso"]
    dados["prox_id"]["aviso"] += 1
    lista.append({"id": aviso_id, "motivo": motivo, "mod": interaction.user.id, "data": agora_iso()})
    salvar_dados()

    try:
        await membro.send(f"⚠️ Você recebeu um **aviso** em **{interaction.guild.name}**.\nMotivo: {motivo}")
    except (discord.Forbidden, discord.HTTPException):
        pass
    await registrar_punicao(interaction.guild, membro.id, "aviso", interaction.user, motivo)
    await interaction.followup.send(
        f"⚠️ **{membro}** recebeu o aviso **#{aviso_id}** (total: {len(lista)}).\nMotivo: {motivo}"
    )


@bot.tree.command(name="avisos", description="Consulta as advertências de alguém")
@app_commands.describe(membro="De quem?")
@app_commands.default_permissions(moderate_members=True)
@app_commands.checks.has_permissions(moderate_members=True)
@app_commands.guild_only()
async def avisos(interaction: discord.Interaction, membro: discord.Member):
    lista = dados["avisos"].get(str(interaction.guild_id), {}).get(str(membro.id), [])
    if not lista:
        return await interaction.response.send_message(f"✅ **{membro.display_name}** não tem nenhum aviso.", ephemeral=True)
    linhas = [
        f"**#{a['id']}** — {data_fmt(a['data'])} — {a['motivo']} (por <@{a['mod']}>)" for a in lista[-15:]
    ]
    embed = discord.Embed(title=f"⚠️ Avisos de {membro.display_name} ({len(lista)})", description="\n".join(linhas), color=discord.Color.orange())
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.command(name="removeraviso", description="Remove uma advertência pelo número")
@app_commands.describe(aviso_id="O número do aviso (aparece no /avisos)")
@app_commands.default_permissions(moderate_members=True)
@app_commands.checks.has_permissions(moderate_members=True)
@app_commands.guild_only()
async def removeraviso(interaction: discord.Interaction, aviso_id: int):
    por_usuario = dados["avisos"].get(str(interaction.guild_id), {})
    for uid, lista in por_usuario.items():
        for a in lista:
            if a["id"] == aviso_id:
                lista.remove(a)
                salvar_dados()
                await log_mod(interaction.guild, f"🗑️ Aviso **#{aviso_id}** de <@{uid}> removido por {interaction.user.mention}.")
                return await interaction.response.send_message(f"🗑️ Aviso **#{aviso_id}** removido.", ephemeral=True)
    await interaction.response.send_message("❌ Não achei um aviso com esse número.", ephemeral=True)


@bot.tree.command(name="historico", description="Mostra o histórico de punições de um membro")
@app_commands.describe(usuario="De quem?")
@app_commands.default_permissions(moderate_members=True)
@app_commands.checks.has_permissions(moderate_members=True)
@app_commands.guild_only()
async def historico(interaction: discord.Interaction, usuario: discord.User):
    lista = dados["historico"].get(str(interaction.guild_id), {}).get(str(usuario.id), [])
    if not lista:
        return await interaction.response.send_message(f"✅ **{usuario}** tem a ficha limpa.", ephemeral=True)
    linhas = [
        f"{data_fmt(h['data'])} — **{h['tipo']}** — {h['motivo']} (por <@{h['mod']}>)" for h in lista[-15:]
    ]
    embed = discord.Embed(title=f"📋 Histórico de {usuario} ({len(lista)})", description="\n".join(linhas), color=discord.Color.dark_grey())
    await interaction.response.send_message(embed=embed, ephemeral=True)


async def mudar_envio(interaction: discord.Interaction, canal, permitir):
    canal = canal or interaction.channel
    regra = canal.overwrites_for(interaction.guild.default_role)
    regra.send_messages = permitir  # False tranca, None volta ao padrão
    try:
        await canal.set_permissions(interaction.guild.default_role, overwrite=regra, reason=f"Por {interaction.user}")
    except discord.Forbidden:
        await interaction.response.send_message("❌ Não tenho permissão para editar esse canal.", ephemeral=True)
        return None
    return canal


@bot.tree.command(name="trancar", description="Impede que membros enviem mensagens no canal")
@app_commands.describe(canal="Qual canal? (vazio = o atual)")
@app_commands.default_permissions(manage_channels=True)
@app_commands.checks.has_permissions(manage_channels=True)
@app_commands.guild_only()
async def trancar(interaction: discord.Interaction, canal: discord.TextChannel = None):
    alvo = await mudar_envio(interaction, canal, False)
    if alvo:
        await interaction.response.send_message(f"🔒 {alvo.mention} foi **trancado**. Ninguém (sem cargo especial) pode falar aqui.")
        await log_mod(interaction.guild, f"🔒 {alvo.mention} trancado por {interaction.user.mention}.")


@bot.tree.command(name="destrancar", description="Libera novamente o canal")
@app_commands.describe(canal="Qual canal? (vazio = o atual)")
@app_commands.default_permissions(manage_channels=True)
@app_commands.checks.has_permissions(manage_channels=True)
@app_commands.guild_only()
async def destrancar(interaction: discord.Interaction, canal: discord.TextChannel = None):
    alvo = await mudar_envio(interaction, canal, None)
    if alvo:
        await interaction.response.send_message(f"🔓 {alvo.mention} foi **destrancado**.")
        await log_mod(interaction.guild, f"🔓 {alvo.mention} destrancado por {interaction.user.mention}.")


@bot.tree.command(name="slowmode", description="Configura o modo lento do canal")
@app_commands.describe(segundos="Segundos entre mensagens (0 desliga, máximo 21600)", canal="Qual canal? (vazio = o atual)")
@app_commands.default_permissions(manage_channels=True)
@app_commands.checks.has_permissions(manage_channels=True)
@app_commands.guild_only()
async def slowmode(interaction: discord.Interaction, segundos: app_commands.Range[int, 0, 21600], canal: discord.TextChannel = None):
    canal = canal or interaction.channel
    try:
        await canal.edit(slowmode_delay=segundos, reason=f"Por {interaction.user}")
    except discord.Forbidden:
        return await interaction.response.send_message("❌ Não tenho permissão para editar esse canal.", ephemeral=True)
    texto = f"🐌 Modo lento de {canal.mention}: **{segundos}s**." if segundos else f"🐇 Modo lento de {canal.mention} **desligado**."
    await interaction.response.send_message(texto)


@bot.tree.command(name="apelido", description="Altera o apelido de um membro")
@app_commands.describe(membro="De quem?", novo_apelido="O novo apelido (vazio = remover)")
@app_commands.default_permissions(manage_nicknames=True)
@app_commands.checks.has_permissions(manage_nicknames=True)
@app_commands.guild_only()
async def apelido(interaction: discord.Interaction, membro: discord.Member, novo_apelido: app_commands.Range[str, 1, 32] = None):
    erro = checar_hierarquia(interaction, membro)
    if erro:
        return await interaction.response.send_message(f"❌ {erro}", ephemeral=True)
    antigo = membro.display_name
    try:
        await membro.edit(nick=novo_apelido, reason=f"Por {interaction.user}")
    except discord.Forbidden:
        return await interaction.response.send_message("❌ Não tenho permissão para mudar o apelido dessa pessoa.", ephemeral=True)
    texto = f"✏️ O apelido de **{antigo}** agora é **{novo_apelido}**." if novo_apelido else f"✏️ O apelido de **{antigo}** foi removido."
    await interaction.response.send_message(texto, allowed_mentions=discord.AllowedMentions.none())


@bot.tree.command(name="raidmode", description="Protege contra entradas suspeitas em massa")
@app_commands.describe(ativar="Ligar ou desligar", dias_minimos="Idade mínima da conta em dias (padrão 7)")
@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
@app_commands.guild_only()
async def raidmode(interaction: discord.Interaction, ativar: bool, dias_minimos: app_commands.Range[int, 1, 365] = 7):
    dados["raidmode"][str(interaction.guild_id)] = {"ativo": ativar, "dias": dias_minimos}
    salvar_dados()
    if ativar:
        msg = (
            f"🚨 Raid mode **ligado**! Contas criadas há menos de **{dias_minimos} dias** serão expulsas ao entrar "
            f"(a pessoa recebe uma DM explicando). Eu preciso da permissão **Expulsar Membros**."
        )
    else:
        msg = "✅ Raid mode **desligado**."
    await interaction.response.send_message(msg)
    await log_mod(interaction.guild, f"🚨 Raid mode {'ligado' if ativar else 'desligado'} por {interaction.user.mention}.")


@bot.tree.command(name="desbanirlista", description="Lista os usuários banidos do servidor")
@app_commands.default_permissions(ban_members=True)
@app_commands.checks.has_permissions(ban_members=True)
@app_commands.guild_only()
async def desbanirlista(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    linhas = []
    try:
        async for entrada in interaction.guild.bans(limit=50):
            motivo = (entrada.reason or "sem motivo")[:60]
            linhas.append(f"`{entrada.user.id}` — {entrada.user} — {motivo}")
    except discord.Forbidden:
        return await interaction.followup.send("❌ Não tenho permissão para ver os banimentos.", ephemeral=True)
    if not linhas:
        return await interaction.followup.send("✅ Ninguém está banido.", ephemeral=True)
    embed = discord.Embed(
        title=f"🔨 Banidos ({len(linhas)}{'+' if len(linhas) == 50 else ''})",
        description="\n".join(linhas)[:4000],
        color=discord.Color.dark_red(),
    )
    embed.set_footer(text="Para desbanir, use /unban com o ID")
    await interaction.followup.send(embed=embed, ephemeral=True)


# =====================================================
#                    DIVERSÃO (novos)
# =====================================================
def nomes_aleatorios(guild, quantidade):
    candidatos = [m.display_name for m in guild.members if not m.bot]
    random.shuffle(candidatos)
    return candidatos[:quantidade]


ROSTO_BORDAS = [("(", ")"), ("ʕ", "ʔ"), ("[", "]"), ("<", ">"), ("{", "}")]
ROSTO_OLHOS = [("^", "^"), ("•", "•"), ("ಠ", "ಠ"), ("T", "T"), ("◉", "◉"), ("°", "°"), ("¬", "¬"), ("x", "x"), ("@", "@"), ("♥", "♥"), ("o", "O"), ("-", "-")]
ROSTO_BOCAS = ["_", "ω", "▽", "益", "д", "ᴗ", "︿", "‿", "o", "﹏", "Д", "〜"]
ROSTO_EXTRAS = ["", "", "", "!", "💦", "✨", "🍇", "?", "~"]


@bot.tree.command(name="rosto", description="Cria uma carinha aleatória com caracteres")
async def rosto(interaction: discord.Interaction):
    b1, b2 = random.choice(ROSTO_BORDAS)
    o1, o2 = random.choice(ROSTO_OLHOS)
    carinha = f"{b1}{o1}{random.choice(ROSTO_BOCAS)}{o2}{b2}{random.choice(ROSTO_EXTRAS)}"
    await interaction.response.send_message(f"`{carinha}`")


MEME_RUIM = ["Acordar cedo", "Responder e-mail na hora", "Fazer dieta na segunda", "Bateria em 100%", "Ver o final sem spoiler"]
MEME_BOM = ["Dormir até a hora do almoço", "Responder só amanhã", "Dieta só na segunda que vem", "Bateria em 1% e sem carregador", "Procurar o spoiler antes de assistir"]
MEME_EU = ["vou dormir cedo hoje", "só mais um episódio", "vou economizar dinheiro esse mês", "não vou mais mexer no celular"]
MEME_CEREBRO = ["Lembra daquela vez que você falou 'de nada' pro garçom que disse 'bom apetite'?", "E se as uvas tiverem sentimentos?", "Hora de reavaliar todas as suas escolhas de vida", "Será que eu fechei o portão?"]
MEME_EXPECTATIVA = ["Vou ser a pessoa mais produtiva do ano", "Esse bolo vai ficar igual ao da foto", "Hoje eu organizo o quarto inteiro", "Vou entender o código na primeira leitura"]
MEME_REALIDADE = ["Passei o dia olhando o teto", "O bolo desmoronou, mas tem gosto de esforço", "Arrumei só uma gaveta e descansei", "Li o código 7 vezes e adicionei um comentário 'não mexe'"]
MEME_ALGUEM = ["Meu cérebro", "A geladeira vazia", "O Wi-Fi", "O despertador"]
MEME_FALA = ["Vamos lembrar de coisas constrangedoras?", "Não tem nada para comer. Ah, tem uma uva. 🍇", "Hoje eu resolvi não colaborar.", "Toca tudo de novo, às 6 da manhã!"]


@bot.tree.command(name="meme", description="Gera um meme de texto com frases aleatórias")
async def meme(interaction: discord.Interaction):
    modelo = random.randint(1, 4)
    if modelo == 1:
        texto = f"🚫 {random.choice(MEME_RUIM)}\n✅ {random.choice(MEME_BOM)}"
    elif modelo == 2:
        texto = f"**Eu:** {random.choice(MEME_EU)}\n**Meu cérebro às 3 da manhã:** {random.choice(MEME_CEREBRO)}"
    elif modelo == 3:
        texto = f"**Expectativa:** {random.choice(MEME_EXPECTATIVA)}\n**Realidade:** {random.choice(MEME_REALIDADE)}"
    else:
        texto = f"**Ninguém:**\n**Absolutamente ninguém:**\n**{random.choice(MEME_ALGUEM)}:** {random.choice(MEME_FALA)}"
    await interaction.response.send_message("\n".join("> " + linha for linha in texto.split("\n")))


FOFOCA_FATOS = [
    "foi visto escondendo uvas atrás do sofá",
    "anda ensaiando discursos para o espelho",
    "tem um plano secreto para dominar o canal de memes",
    "jura que sabe cozinhar, mas só sabe fazer miojo",
    "responde 'já vou' e demora 40 minutos",
    "guarda um estoque de pão de queijo no armário",
    "treinou uma dança só para o dia em que o bot cair",
    "tem 14 abas abertas e não sabe por quê",
]
FOFOCA_FINAIS = ["Mas eu não falei nada, hein! 🤫", "Fontes confiáveis (eu mesma) confirmam.", "Isso foi uma exclusiva da Moderamaça. 🍎", "Ninguém acredita, mas é verdade (mentira)."]


@bot.tree.command(name="fofoca", description="Inventa uma fofoca fictícia sobre o servidor")
@app_commands.guild_only()
async def fofoca(interaction: discord.Interaction):
    nomes = nomes_aleatorios(interaction.guild, 2) or ["Alguém"]
    a = nomes[0]
    b = nomes[1] if len(nomes) > 1 else "o resto do servidor"
    texto = (
        f"🗣️ **Fofoca fresquinha (100% inventada):**\nFiquei sabendo que **{a}** {random.choice(FOFOCA_FATOS)}, "
        f"e **{b}** sabe de tudo. {random.choice(FOFOCA_FINAIS)}"
    )
    await interaction.response.send_message(texto, allowed_mentions=discord.AllowedMentions.none())


PREVISAO_QUANDO = ["Amanhã", "Na próxima semana", "Daqui a 3 meses", "Em um dia de chuva", "Na próxima lua cheia", "Quando você menos esperar"]
PREVISAO_EVENTO = [
    "vai encontrar uma nota de R$ 2 num bolso esquecido",
    "vai ganhar um debate contra um pombo",
    "vai descobrir que a senha do Wi-Fi era 'senha123' o tempo todo",
    "vai ser reconhecido(a) por uma capivara na rua",
    "vai achar o controle remoto perdido dentro da geladeira",
    "vai ser eleito(a) o(a) melhor comedor(a) de uvas do bairro",
]
PREVISAO_EXTRA = ["Use isso com sabedoria.", "Não conte pra ninguém.", "O horóscopo das frutas confirma. 🍇", "A bola de cristal pediu um tempo depois dessa."]


@bot.tree.command(name="previsao", description="Inventa uma previsão absurda para o seu futuro")
@app_commands.describe(pessoa="Para quem? (vazio = você)")
async def previsao(interaction: discord.Interaction, pessoa: discord.Member = None):
    pessoa = pessoa or interaction.user
    texto = (
        f"🔮 **Previsão para {pessoa.display_name}:**\n{random.choice(PREVISAO_QUANDO)}, você {random.choice(PREVISAO_EVENTO)}. "
        f"({random.randint(1, 99)}% de certeza.) {random.choice(PREVISAO_EXTRA)}"
    )
    await interaction.response.send_message(texto, allowed_mentions=discord.AllowedMentions.none())


PERS_ADJ = ["curioso(a)", "dramático(a)", "misterioso(a)", "pontual (só às vezes)", "sonolento(a)", "muito competitivo(a)", "gentil", "caótico(a)", "criativo(a)", "teimoso(a)", "engraçado(a)", "estratégico(a)"]
PERS_ANIMAL = ["capivara", "coruja", "pato", "gato de telhado", "preguiça", "polvo", "pinguim", "cachorro caramelo"]
PERS_LEMA = ["Quem não arrisca não petisca.", "Amanhã eu faço.", "Uma uva por vez.", "Calma que dá tempo.", "Se está funcionando, não mexe.", "Tudo é possível com um lanchinho."]


@bot.tree.command(name="personalidade", description="Gera uma personalidade aleatória")
@app_commands.describe(pessoa="De quem? (vazio = você)")
async def personalidade(interaction: discord.Interaction, pessoa: discord.Member = None):
    pessoa = pessoa or interaction.user
    tracos = ", ".join(random.sample(PERS_ADJ, 3))
    fruta = random.choice(list(CATALOGO))
    embed = discord.Embed(title=f"🧬 Personalidade de {pessoa.display_name}", color=discord.Color.teal())
    embed.add_field(name="Traços", value=tracos, inline=False)
    embed.add_field(name="Animal espiritual", value=random.choice(PERS_ANIMAL), inline=True)
    embed.add_field(name="Fruta equivalente", value=fruta, inline=True)
    embed.add_field(name="Lema", value=random.choice(PERS_LEMA), inline=False)
    embed.set_footer(text="Resultado 100% aleatório, sem valor científico")
    await interaction.response.send_message(embed=embed)


PODERES = [
    "Transformar qualquer som em música de elevador",
    "Sempre achar o carregador certo na hora certa",
    "Fazer pão de queijo aparecer do nada",
    "Falar com pombos (mas só sobre fofoca)",
    "Pausar a vida por 5 segundos para pensar na resposta",
    "Deixar o Wi-Fi sempre no máximo",
    "Nunca errar o ponto do arroz",
    "Voar, mas só a 10 cm do chão",
]
FRAQUEZAS = ["Sono depois do almoço", "Fica sem bateria muito rápido", "Não resiste a promoção", "Esquece onde guardou o poder", "Só funciona às terças-feiras"]


@bot.tree.command(name="superpoder", description="Dá um superpoder aleatório a alguém")
@app_commands.describe(pessoa="Para quem? (vazio = você)")
async def superpoder(interaction: discord.Interaction, pessoa: discord.Member = None):
    pessoa = pessoa or interaction.user
    await interaction.response.send_message(
        f"🦸 **{pessoa.display_name}** acordou com um superpoder: **{random.choice(PODERES)}**.\n⚠️ Fraqueza: {random.choice(FRAQUEZAS)}.",
        allowed_mentions=discord.AllowedMentions.none(),
    )


VILAO_TITULOS = ["Dr.", "Lorde", "Barão", "Madame", "Imperador(a)", "Capitão", "General", "Mestre"]
VILAO_EPITETOS = ["o Devorador de Uvas", "o Senhor das Abas Abertas", "a Rainha do Spoiler", "o Terror dos Grupos de Família", "a Sombra do Último Biscoito", "o Mestre do Wi-Fi Lento"]
VILAO_PLANOS = ["trocar todas as músicas por versões instrumentais de elevador", "esconder todos os controles remotos do planeta", "tornar as segundas-feiras obrigatórias duas vezes por semana", "espalhar spoilers por todo o universo", "convencer todo mundo que abacaxi combina com tudo"]
VILAO_FRAQUEZAS = ["cócegas", "um filhote de cachorro fofo", "música animada", "um bom café", "ser chamado(a) pelo apelido de infância"]


@bot.tree.command(name="vilao", description="Transforma alguém em um vilão fictício")
@app_commands.describe(pessoa="Quem? (vazio = você)")
async def vilao(interaction: discord.Interaction, pessoa: discord.Member = None):
    pessoa = pessoa or interaction.user
    embed = discord.Embed(
        title=f"😈 {random.choice(VILAO_TITULOS)} {pessoa.display_name}, {random.choice(VILAO_EPITETOS)}",
        color=discord.Color.dark_purple(),
    )
    embed.add_field(name="Plano maligno", value=random.choice(VILAO_PLANOS), inline=False)
    embed.add_field(name="Ponto fraco", value=random.choice(VILAO_FRAQUEZAS), inline=False)
    embed.add_field(name="Risada", value=random.choice(["MUAHAHA!", "Hehehe...", "HAHAHAHA (tossiu)", "Kkkkkk"]), inline=False)
    embed.set_footer(text="Vilania 100% fictícia e inofensiva")
    await interaction.response.send_message(embed=embed)


PROFISSOES = [
    "Domador(a) de pombos", "Testador(a) oficial de abraços", "Cheirador(a) de livros novos",
    "Narrador(a) de partidas de dominó", "Provador(a) de pão de queijo", "Adestrador(a) de capivaras",
    "Consultor(a) de desculpas", "Afinador(a) de buzinas", "Piloto(a) de carrinho de supermercado",
    "Contador(a) de uvas profissional",
]


@bot.tree.command(name="profissao", description="Sorteia uma profissão maluca")
@app_commands.describe(pessoa="Para quem? (vazio = você)")
async def profissao(interaction: discord.Interaction, pessoa: discord.Member = None):
    pessoa = pessoa or interaction.user
    await interaction.response.send_message(
        f"💼 A nova profissão de **{pessoa.display_name}** é: **{random.choice(PROFISSOES)}**! Salário: {random.randint(1, 50)} uvas por mês.",
        allowed_mentions=discord.AllowedMentions.none(),
    )


DESAFIOS = [
    "Fale só com emojis pelos próximos 10 minutos.",
    "Elogie sinceramente 3 pessoas do servidor.",
    "Beba um copo d'água agora mesmo. 💧",
    "Mande uma foto (ou desenho) do seu lanche favorito.",
    "Escreva uma frase sem usar a letra 'e'.",
    "Conte uma curiosidade que quase ninguém sabe.",
    "Mude seu status do Discord para algo criativo por 1 hora.",
    "Faça 10 polichinelos e conte aqui como foi.",
    "Escolha uma música para todo mundo ouvir hoje.",
]


@bot.tree.command(name="desafio", description="Propõe um desafio divertido e seguro")
async def desafio(interaction: discord.Interaction):
    await interaction.response.send_message(f"🎯 **Desafio aceito?**\n{random.choice(DESAFIOS)}")


APELIDO_ADJ = ["Turbinado", "Misterioso", "Quântico", "Sonolento", "Supremo", "Maluquinho", "Estratégico", "Lendário", "Aveludado", "Explosivo"]
APELIDO_SUBS = ["Pão de Queijo", "Pombo Diplomata", "Cacho de Uva", "Capivara", "Chinelo", "Abacaxi", "Ninja de Chinelo", "Cuscuz", "Panda", "Micro-ondas"]


@bot.tree.command(name="apelidomal", description="Cria um apelido engraçado (só de brincadeira)")
@app_commands.describe(pessoa="Para quem? (vazio = você)")
async def apelidomal(interaction: discord.Interaction, pessoa: discord.Member = None):
    pessoa = pessoa or interaction.user
    novo = f"{random.choice(APELIDO_SUBS)} {random.choice(APELIDO_ADJ)}"
    await interaction.response.send_message(
        f"🏷️ O novo apelido de **{pessoa.display_name}** é... **{novo}**!\n*(só de brincadeira, o apelido real não muda — para isso existe o `/apelido`)*",
        allowed_mentions=discord.AllowedMentions.none(),
    )


DUELO_GOLPES = [
    "arremessou uma uva em alta velocidade", "aplicou o temido Spoiler Final", "invocou um meme muito antigo",
    "lançou um pão de queijo teleguiado", "soltou uma piada de tiozão", "ativou o modo Wi-Fi lento",
    "mandou um áudio de 7 minutos", "usou o golpe secreto: 'quem viu, viu'",
]


@bot.tree.command(name="duelo", description="Coloca dois membros numa batalha fictícia")
@app_commands.describe(pessoa1="Primeiro lutador", pessoa2="Segundo lutador (vazio = você)")
@app_commands.guild_only()
async def duelo(interaction: discord.Interaction, pessoa1: discord.Member, pessoa2: discord.Member = None):
    pessoa2 = pessoa2 or interaction.user
    if pessoa1.id == pessoa2.id:
        return await interaction.response.send_message("❌ Ninguém duela consigo mesmo (só no espelho).", ephemeral=True)

    lutadores = [pessoa1.display_name, pessoa2.display_name]
    vida = [100, 100]
    linhas = [f"⚔️ **DUELO FICTÍCIO:** {lutadores[0]} vs {lutadores[1]}"]
    for rodada in range(1, 4):
        for atq in random.sample([0, 1], 2):
            dfs = 1 - atq
            dano = random.randint(5, 40)
            vida[dfs] = max(0, vida[dfs] - dano)
            linhas.append(f"`{rodada}ª` **{lutadores[atq]}** {random.choice(DUELO_GOLPES)}! (-{dano} HP)")
            if vida[dfs] == 0:
                break
        if 0 in vida:
            break
    linhas.append(f"❤️ {lutadores[0]}: {vida[0]} HP — {lutadores[1]}: {vida[1]} HP")
    if vida[0] == vida[1]:
        linhas.append("🤝 **Empate!** Os dois saíram com dor de barriga de tanto rir.")
    else:
        linhas.append(f"🏆 **{lutadores[0] if vida[0] > vida[1] else lutadores[1]}** venceu o duelo!")
    await interaction.response.send_message("\n".join(linhas), allowed_mentions=discord.AllowedMentions.none())


@bot.tree.command(name="ranking", description="Cria um ranking aleatório de participantes")
@app_commands.describe(titulo="Do quê? (ex.: mais animados)", quantidade="Quantos participantes (3 a 10)")
@app_commands.guild_only()
async def ranking(interaction: discord.Interaction, titulo: app_commands.Range[str, 1, 100], quantidade: app_commands.Range[int, 3, 10] = 5):
    nomes = nomes_aleatorios(interaction.guild, quantidade)
    if len(nomes) < 3:
        return await interaction.response.send_message("❌ Preciso de pelo menos 3 membros para montar o ranking.", ephemeral=True)
    medalhas = ["🥇", "🥈", "🥉"]
    linhas = [f"{medalhas[i] if i < 3 else f'**{i + 1}º**'} {nome}" for i, nome in enumerate(nomes)]
    await interaction.response.send_message(
        f"🏆 **Ranking de {titulo}**\n" + "\n".join(linhas) + "\n*(totalmente aleatório e sem valor científico)*",
        allowed_mentions=discord.AllowedMentions.none(),
    )


# =====================================================
#              EXCLUSIVOS DA MODERAMAÇA (novos)
# =====================================================
@bot.tree.command(name="macometro", description="Mede quantas vezes a palavra maçã foi mencionada")
async def macometro(interaction: discord.Interaction):
    total = uvas["frutas"].get(MACA, 0)
    por_usuario = dados["frutas_usuarios"].get(MACA, {})
    meus = por_usuario.get(str(interaction.user.id), 0)
    top = sorted(por_usuario.items(), key=lambda x: x[1], reverse=True)[:3]
    texto_top = "\n".join(f"{i}. <@{uid}> — {qtd} 🍎" for i, (uid, qtd) in enumerate(top, start=1)) or "Ninguém falou de maçã ainda... 👀"
    await interaction.response.send_message(
        f"🍎 A palavra **maçã** já foi falada **{total}** vezes!\nVocê falou **{meus}**.\n\n**Top maceiros:**\n{texto_top}",
        allowed_mentions=discord.AllowedMentions.none(),
    )


@bot.tree.command(name="frutafavorita", description="Registra (ou mostra) a sua fruta favorita")
@app_commands.describe(fruta="Sua fruta favorita (vazio = ver o ranking)")
@app_commands.choices(fruta=FRUTA_CHOICES)
async def frutafavorita(interaction: discord.Interaction, fruta: str = None):
    uid = str(interaction.user.id)
    if fruta:
        dados["frutafav"][uid] = fruta
        salvar_dados()
        return await interaction.response.send_message(f"💖 Anotado! Sua fruta favorita agora é **{fruta}**.")

    contagem = {}
    for f in dados["frutafav"].values():
        contagem[f] = contagem.get(f, 0) + 1
    if not contagem:
        return await interaction.response.send_message("🍽️ Ninguém escolheu uma fruta favorita ainda. Use `/frutafavorita` com uma fruta!")
    ranking_fav = sorted(contagem.items(), key=lambda x: x[1], reverse=True)[:5]
    texto = "\n".join(f"{i}. {f} — {n} voto(s)" for i, (f, n) in enumerate(ranking_fav, start=1))
    minha = dados["frutafav"].get(uid)
    await interaction.response.send_message(
        f"💖 **Frutas favoritas do servidor:**\n{texto}\n\nSua fruta favorita: {minha or 'ainda não escolheu'}"
    )


BONUS_DIA = [
    "+10 de carisma para quem comer uma hoje",
    "garante um dia sem spoilers",
    "atrai boas notícias (ou pelo menos bons memes)",
    "deixa o Wi-Fi 3% mais rápido",
    "protege contra segundas-feiras inesperadas",
    "dá direito a uma sesta extra",
]


@bot.tree.command(name="frutadia", description="Escolhe a fruta do dia")
async def frutadia(interaction: discord.Interaction):
    r = random.Random(f"{hoje_str()}-fruta")
    fruta = r.choice(list(CATALOGO))
    embed = discord.Embed(title=f"{fruta} — a fruta do dia!", description=CATALOGO[fruta], color=discord.Color.orange())
    embed.add_field(name="Bônus de hoje", value=f"Ela {r.choice(BONUS_DIA)}.", inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="safra", description="Mostra as estatísticas de frutas dos últimos dias")
async def safra(interaction: discord.Interaction):
    dias = sorted(dados["safra"].keys(), reverse=True)[:7]
    if not dias:
        return await interaction.response.send_message("🌱 A safra ainda não começou. Falem de frutas!")
    linhas = []
    for dia in dias:
        frutas_dia = dados["safra"][dia]
        total = sum(frutas_dia.values())
        melhor, qtd = max(frutas_dia.items(), key=lambda x: x[1])
        data = datetime.date.fromisoformat(dia).strftime("%d/%m")
        marca = " ← hoje" if dia == hoje_str() else ""
        linhas.append(f"**{data}**{marca}: {total} frutas (destaque: {melhor} com {qtd})")
    await interaction.response.send_message(embed=discord.Embed(title="🌾 Safra dos últimos dias", description="\n".join(linhas), color=discord.Color.green()))


@bot.tree.command(name="uvadodia", description="Escolhe um membro que já falou uva como o(a) Uveiro(a) do dia")
@app_commands.guild_only()
async def uvadodia(interaction: discord.Interaction):
    candidatos = [int(uid) for uid in uvas["usuarios"] if interaction.guild.get_member(int(uid))]
    if not candidatos:
        return await interaction.response.send_message("🍇 Ninguém no servidor falou uva ainda... Escolhi ninguém.")
    escolhido_id = random.Random(f"{hoje_str()}-uva").choice(sorted(candidatos))
    membro = interaction.guild.get_member(escolhido_id)
    total = uvas["usuarios"].get(str(escolhido_id), 0)
    await interaction.response.send_message(
        f"🍇👑 O(A) **Uveiro(a) do dia** é {membro.mention}, com {total} uvas no histórico!",
        allowed_mentions=discord.AllowedMentions.none(),
    )


ARVORE_SEGREDOS = [
    "foi trocada na maternidade pelo(a) vizinho(a) de feira",
    "nunca perdoou quem a espremeu para fazer suco",
    "tem um primo distante que virou geleia e não fala sobre isso",
    "jura que descende da realeza das frutas",
    "só aparece nas festas de fim de ano",
]


@bot.tree.command(name="arvoregenealogica", description="Cria uma árvore genealógica fictícia de uma fruta")
@app_commands.describe(fruta="Qual fruta? (vazio = sorteada)")
@app_commands.choices(fruta=FRUTA_CHOICES)
async def arvoregenealogica(interaction: discord.Interaction, fruta: str = None):
    fruta = fruta or random.choice(list(CATALOGO))
    parentes = random.sample([f for f in CATALOGO if f != fruta], 7)
    texto = (
        f"{fruta}\n"
        f"├─ Avô: {parentes[0]}\n"
        f"├─ Avó: {parentes[1]}\n"
        f"├─ Pai: {parentes[2]}\n"
        f"├─ Mãe: {parentes[3]}\n"
        f"├─ Tio(a) misterioso(a): {parentes[4]}\n"
        f"├─ Primo(a) de 2º grau: {parentes[5]}\n"
        f"└─ Ovelha negra da família: {parentes[6]}"
    )
    await interaction.response.send_message(
        f"🌳 **Árvore genealógica de {fruta}**\n```\n{texto}\n```Segredo de família: {fruta.split(' ', 1)[1]} {random.choice(ARVORE_SEGREDOS)}."
    )


@bot.tree.command(name="frutaria", description="Mostra o catálogo de frutas conhecidas pela Moderamaça")
async def frutaria(interaction: discord.Interaction):
    linhas = "\n".join(f"**{nome}** — {desc}" for nome, desc in CATALOGO.items())
    embed = discord.Embed(title="🧺 Frutaria da Moderamaça", description=linhas, color=discord.Color.red())
    embed.set_footer(text=f"{len(CATALOGO)} frutas catalogadas")
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="uvaaleatoria", description="Gera uma quantidade aleatória de uvas")
async def uvaaleatoria(interaction: discord.Interaction):
    chuva = random.random() < 0.02
    qtd = 100 if chuva else random.randint(1, 60)
    titulo = "🌧️ **CHUVA DE UVAS!** (raríssimo)" if chuva else f"🍇 Você ganhou **{qtd}** uva(s)!"
    await interaction.response.send_message(f"{titulo}\n{'🍇' * qtd}")


MACA_MENSAGENS = [
    "Hoje o servidor está mais bonito, e não é só porque eu cheguei. 🍎",
    "Lembrete oficial: beber água e respeitar os colegas.",
    "A moderação sorri hoje. Não abusem da sorte. 😌",
    "Se você está lendo isso, ganhou um elogio: você é demais!",
    "A maçã do dia afasta o médico. Eu afasto o caos.",
    "Dica da Moderamaça: antes de enviar, respire. Depois envie um meme.",
]


@bot.tree.command(name="maçadodia", description="Mostra uma mensagem especial da Moderamaça")
async def maca_do_dia(interaction: discord.Interaction):
    msg = random.Random(f"{hoje_str()}-maca").choice(MACA_MENSAGENS)
    embed = discord.Embed(title="🍎 A mensagem do dia", description=msg, color=discord.Color.red())
    await interaction.response.send_message(embed=embed)


LENDA_ACOES = [
    "roubou a coroa do abacaxi usando só um garfo",
    "venceu o dragão de gelo oferecendo-lhe um picolé",
    "descobriu o caminho secreto para a feira mágica",
    "atravessou o deserto carregando uma melancia",
    "negociou a paz entre os cítricos e os doces",
]
LENDA_FINAIS = [
    "E todos viveram felizes, menos o abacaxi.",
    "Dizem que até hoje o eco dessa história se ouve na feira.",
    "Desde então, ninguém mais teve coragem de duvidar das frutas.",
    "A lenda diz que a última uva dessa história ainda não foi comida.",
]


@bot.tree.command(name="frutalendaria", description="Conta uma história absurda sobre frutas")
async def frutalendaria(interaction: discord.Interaction):
    heroi, vilao_f, sabio = random.sample(list(CATALOGO), 3)
    texto = (
        f"📖 **A Lenda da Fruta Destemida**\n"
        f"Há muito tempo, no Reino da Fruteira, vivia {heroi}, a mais destemida de todas. "
        f"Certo dia, o terrível {vilao_f} ameaçou dominar a feira inteira. "
        f"Guiada pela sabedoria de {sabio}, {heroi} {random.choice(LENDA_ACOES)}. "
        f"{random.choice(LENDA_FINAIS)}"
    )
    await interaction.response.send_message(texto)


RIVALIDADE_MOTIVOS = [
    "disputa pelo último lugar na cesta de frutas",
    "desacordo sobre quem é mais refrescante no verão",
    "uma discussão antiga sobre quem tem a melhor cor",
    "ciúmes por causa de uma salada de frutas que não os incluiu juntos",
    "um mal-entendido na fila da feira que ninguém esqueceu",
]


@bot.tree.command(name="rivalidade", description="Descobre qual fruta é rival de outra")
@app_commands.describe(fruta="Qual fruta?")
@app_commands.choices(fruta=FRUTA_CHOICES)
async def rivalidade(interaction: discord.Interaction, fruta: str):
    r = random.Random(f"rival-{fruta}")
    rival = r.choice([f for f in CATALOGO if f != fruta])
    await interaction.response.send_message(
        f"⚔️ A maior rival de **{fruta}** é **{rival}**!\nMotivo: {r.choice(RIVALIDADE_MOTIVOS)}."
    )


ATRIBUTOS_FRUTA = ["Doçura", "Crocância", "Drama", "Carisma", "Azedume"]


def ficha_fruta(fruta):
    r = random.Random(f"ficha-{fruta}")
    return {atributo: r.randint(10, 100) for atributo in ATRIBUTOS_FRUTA}


@bot.tree.command(name="frutaversus", description="Coloca duas frutas para competir")
@app_commands.describe(fruta1="Primeira fruta", fruta2="Segunda fruta")
@app_commands.choices(fruta1=FRUTA_CHOICES, fruta2=FRUTA_CHOICES)
async def frutaversus(interaction: discord.Interaction, fruta1: str, fruta2: str):
    if fruta1 == fruta2:
        return await interaction.response.send_message("❌ Escolha duas frutas diferentes! Nem uma fruta briga consigo mesma.", ephemeral=True)
    f1, f2 = ficha_fruta(fruta1), ficha_fruta(fruta2)
    pontos1 = sum(f1.values()) + random.randint(-40, 40)
    pontos2 = sum(f2.values()) + random.randint(-40, 40)
    tabela = "\n".join(f"{a:<10}{f1[a]:>4}  x {f2[a]:<4}" for a in ATRIBUTOS_FRUTA)
    vencedora = fruta1 if pontos1 > pontos2 else fruta2 if pontos2 > pontos1 else None
    final = f"🏆 **{vencedora}** venceu a disputa!" if vencedora else "🤝 Deu empate! As duas saíram da briga para dividir um suco."
    await interaction.response.send_message(f"🥊 **{fruta1}** vs **{fruta2}**\n```\n{tabela}\n```{final}")


# =====================================================
#                  COMANDOS ESPECIAIS
# =====================================================
CHANGELOG = [
    ("2.0.0", ["Sugestões, denúncias, avisos, histórico e logs", "Raid mode, trancar canal e modo lento",
               "Lembretes que sobrevivem a reinícios", "Frutaria completa: safra, fruta do dia, versus e mais",
               "Modo manutenção e estatísticas"]),
    ("1.2.0", ["/ajuda, /regras, /sorteio, /enquete, /ship, /crime, /humor", "Frutômetro, recorde de uvas e histórico por usuário"]),
    ("1.1.0", ["Moderação: /limpar, /kick, /ban, /unban, /silenciar", "Resposta quando o bot é marcado", "/dado, /avatar, /userinfo"]),
    ("1.0.0", ["Nascimento da Moderamaça 🍎", "/ping, /dizer, /uva e !ola"]),
]


@bot.tree.command(name="sobre", description="Informações sobre o desenvolvimento da Moderamaça")
async def sobre(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🍎 Sobre a Moderamaça",
        description="Uma bot moderadora, contadora de uvas e especialista em frutas, feita com carinho (e muitos testes).",
        color=discord.Color.red(),
    )
    embed.set_thumbnail(url=bot.user.display_avatar.url)
    embed.add_field(name="Versão", value=VERSAO, inline=True)
    embed.add_field(name="Criador(a)", value=CRIADOR, inline=True)
    embed.add_field(name="Comandos", value=len(bot.tree.get_commands()), inline=True)
    embed.add_field(name="Nasceu em", value=discord.utils.format_dt(bot.user.created_at, "D"), inline=True)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="creditos", description="Mostra quem criou o bot e as bibliotecas usadas")
async def creditos(interaction: discord.Interaction):
    embed = discord.Embed(title="🎬 Créditos", color=discord.Color.gold())
    embed.add_field(name="Criação", value=CRIADOR, inline=False)
    embed.add_field(name="Linguagem", value=f"Python {platform.python_version()}", inline=True)
    embed.add_field(name="Biblioteca do Discord", value=f"discord.py {discord.__version__}", inline=True)
    embed.add_field(name="Configuração", value="python-dotenv", inline=True)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="changelog", description="Mostra as últimas atualizações")
async def changelog(interaction: discord.Interaction):
    embed = discord.Embed(title="📝 Últimas atualizações", color=discord.Color.blurple())
    for versao_n, itens in CHANGELOG[:3]:
        embed.add_field(name=f"v{versao_n}", value="\n".join(f"• {i}" for i in itens), inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="versao", description="Mostra a versão atual da Moderamaça")
async def versao(interaction: discord.Interaction):
    await interaction.response.send_message(
        f"🍎 **Moderamaça v{VERSAO}** — Python {platform.python_version()} • discord.py {discord.__version__}"
    )


@bot.tree.command(name="manutencao", description="Mostra (ou define) se o bot está em manutenção")
@app_commands.describe(ativar="Ligar ou desligar o modo manutenção (só administradores)")
async def manutencao(interaction: discord.Interaction, ativar: bool = None):
    if ativar is None:
        estado = "em manutenção 🛠️" if dados["manutencao"] else "funcionando normalmente ✅"
        return await interaction.response.send_message(f"A Moderamaça está **{estado}**.")

    perms = getattr(interaction.user, "guild_permissions", None)
    if not (perms and perms.administrator):
        return await interaction.response.send_message("❌ Só administradores podem mudar isso.", ephemeral=True)
    dados["manutencao"] = ativar
    salvar_dados()
    await interaction.response.send_message(
        "🛠️ Modo manutenção **ligado**: só administradores conseguem usar os comandos." if ativar
        else "✅ Modo manutenção **desligado**. Tudo liberado!"
    )


@bot.tree.command(name="estatisticas", description="Mostra estatísticas gerais de funcionamento")
async def estatisticas(interaction: discord.Interaction):
    segundos = (datetime.datetime.now(datetime.timezone.utc) - INICIO).total_seconds()
    usos = dados["usos"]
    top = sorted(usos.items(), key=lambda x: x[1], reverse=True)[:3]
    texto_top = "\n".join(f"{i}. `/{n}` — {q}x" for i, (n, q) in enumerate(top, start=1)) or "Ainda sem dados."
    embed = discord.Embed(title="📊 Estatísticas da Moderamaça", color=discord.Color.dark_teal())
    embed.add_field(name="Online há", value=formatar_duracao(segundos), inline=True)
    embed.add_field(name="Latência", value=f"{round(bot.latency * 1000)} ms", inline=True)
    embed.add_field(name="Servidores", value=len(bot.guilds), inline=True)
    embed.add_field(name="Membros", value=sum(g.member_count or 0 for g in bot.guilds), inline=True)
    embed.add_field(name="Comandos usados", value=sum(usos.values()), inline=True)
    embed.add_field(name="Uvas vistas", value=f"{uvas['total']} 🍇", inline=True)
    embed.add_field(name="Mais usados", value=texto_top, inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="comandoaleatorio", description="Escolhe um comando disponível aleatoriamente")
async def comandoaleatorio(interaction: discord.Interaction):
    livres = [c for c in bot.tree.get_commands() if c.default_permissions is None]
    cmd = random.choice(livres)
    await interaction.response.send_message(f"🎲 Que tal experimentar `/{cmd.name}`?\n*{cmd.description}*")


EVENTO_ATORES = ["Um pombo diplomata", "A maçã mais famosa do servidor", "Um cacho de uvas misterioso", "O gato do vizinho", "Uma capivara de óculos escuros", "O último pedaço de bolo"]
EVENTO_ACOES = [
    "vai anunciar a abertura de uma padaria clandestina", "será visto negociando a paz entre as frutas",
    "vai exigir um aumento de salário", "vai tentar organizar uma reunião que não precisava existir",
    "vai lançar um perfume com cheiro de pão de queijo",
]
EVENTO_FINAIS = ["Ninguém entendeu nada, mas todo mundo aplaudiu.", "O servidor inteiro vai fingir que não viu.", "Haverá lanche depois.", "A moderação pede calma."]


@bot.tree.command(name="sorteiododia", description="Sorteia um acontecimento fictício do dia")
async def sorteiododia(interaction: discord.Interaction):
    r = random.Random(f"{hoje_str()}-evento")
    hora = f"{r.randint(0, 23):02d}h{r.choice(['00', '15', '30', '45'])}"
    texto = (
        f"🎰 **Acontecimento fictício de hoje**\nÀs {hora}, {r.choice(EVENTO_ATORES).lower()} {r.choice(EVENTO_ACOES)}. "
        f"{r.choice(EVENTO_FINAIS)}\n🌧️ Chance de chover uvas: **{r.randint(0, 100)}%**."
    )
    await interaction.response.send_message(texto)


bot.run(TOKEN)