from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters
from telegram import InputFile
import pandas as pd
import matplotlib.pyplot as plt
from fpdf import FPDF
from apscheduler.schedulers.background import BackgroundScheduler
import io

# ---------- CONFIGURAÇÃO ----------
TOKEN = "8449477420:AAE9cGrz866qcsSOPf-PImKFp0v7KkwELis"
RESUMO_HORARIO = "20:00"  # hora que o resumo diário será enviado

# ---------- DADOS ----------
gastos = {}       # {user_id: [(descricao, valor, categoria)]}
usuarios = {}     # {user_id: chat_id para resumo}

categorias = ["alimentação", "transporte", "lazer", "outros"]

# ---------- FUNÇÕES ----------
async def start(update, context):
    user_id = update.message.from_user.id
    usuarios[user_id] = update.message.chat_id
    await update.message.reply_text(
        "💰 Olá! Bot de Gastos Profissional.\n"
        "Digite assim: descrição valor categoria\n"
        "Ex: mercado 50 alimentação\n\n"
        "Comandos:\n"
        "/total → mostra total\n"
        "/relatorio → gera PDF e Excel\n"
        "/reset → resetar gastos\n"
        "Categorias: " + ", ".join(categorias)
    )

async def registrar_gasto(update, context):
    user_id = update.message.from_user.id
    texto = update.message.text.split()
    
    if len(texto) < 3:
        await update.message.reply_text("⚠️ Use: descrição valor categoria (ex: mercado 50 alimentação)")
        return

    try:
        valor = float(texto[-2])
        categoria = texto[-1].lower()
        descricao = " ".join(texto[:-2])

        if categoria not in categorias:
            categoria = "outros"

        if user_id not in gastos:
            gastos[user_id] = []

        gastos[user_id].append((descricao, valor, categoria))
        await update.message.reply_text(f"✅ Adicionado: {descricao} - R$ {valor:.2f} ({categoria})")
    except ValueError:
        await update.message.reply_text("❌ Valor inválido.")

async def mostrar_total(update, context):
    user_id = update.message.from_user.id
    if user_id not in gastos or not gastos[user_id]:
        await update.message.reply_text("📭 Nenhum gasto registrado ainda.")
        return

    df = pd.DataFrame(gastos[user_id], columns=["Descrição", "Valor", "Categoria"])
    total = df["Valor"].sum()
    texto = "\n".join([f"- {d}: R$ {v:.2f} ({c})" for d, v, c in gastos[user_id]])
    await update.message.reply_text(f"📊 Seus gastos:\n{texto}\n\n🔢 Total: R$ {total:.2f}")

async def gerar_relatorio(update, context, chat_id=None):
    user_id = update.message.from_user.id if chat_id is None else chat_id
    if user_id not in gastos or not gastos[user_id]:
        if chat_id is None:
            await update.message.reply_text("📭 Nenhum gasto registrado ainda.")
        return

    df = pd.DataFrame(gastos[user_id], columns=["Descrição", "Valor", "Categoria"])

    # --- Excel ---
    excel_buffer = io.BytesIO()
    df.to_excel(excel_buffer, index=False)
    excel_buffer.seek(0)

    # --- Gráfico por categoria ---
    cat_sum = df.groupby("Categoria")["Valor"].sum()
    plt.figure(figsize=(6,4))
    cat_sum.plot(kind="bar", color="skyblue")
    plt.title("Gastos por Categoria")
    plt.ylabel("R$ (Reais)")
    plt.tight_layout()
    graph_buffer = io.BytesIO()
    plt.savefig(graph_buffer, format='png')
    graph_buffer.seek(0)
    plt.close()

    # --- PDF ---
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    pdf.cell(0, 10, "Relatório de Gastos", ln=True, align="C")
    pdf.ln(10)
    for d, v, c in gastos[user_id]:
        pdf.cell(0, 10, f"{d}: R$ {v:.2f} ({c})", ln=True)
    pdf.image(graph_buffer, x=10, y=None, w=180)
    pdf_buffer = io.BytesIO()
    pdf.output(pdf_buffer)
    pdf_buffer.seek(0)

    if chat_id is None:
        await update.message.reply_document(document=InputFile(excel_buffer, filename="gastos.xlsx"))
        await update.message.reply_document(document=InputFile(pdf_buffer, filename="gastos.pdf"))
    else:
        await context.bot.send_document(chat_id=chat_id, document=InputFile(excel_buffer, filename="gastos.xlsx"))
        await context.bot.send_document(chat_id=chat_id, document=InputFile(pdf_buffer, filename="gastos.pdf"))

async def resetar(update, context):
    user_id = update.message.from_user.id
    gastos[user_id] = []
    await update.message.reply_text("♻️ Seus gastos foram resetados.")

# ---------- RESUMO AUTOMÁTICO ----------
async def resumo_diario(context):
    for user_id, chat_id in usuarios.items():
        await gerar_relatorio(None, context, chat_id=chat_id)

# ---------- CONFIGURAÇÃO DO BOT ----------
def main():
    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("total", mostrar_total))
    app.add_handler(CommandHandler("relatorio", gerar_relatorio))
    app.add_handler(CommandHandler("reset", resetar))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, registrar_gasto))

    # Scheduler para resumo diário
    scheduler = BackgroundScheduler()
    hora, minuto = map(int, RESUMO_HORARIO.split(":"))
    scheduler.add_job(lambda: app.create_task(resumo_diario(app)), 'cron', hour=hora, minute=minuto)
    scheduler.start()

    app.run_polling()

if __name__ == "__main__":
    main()
