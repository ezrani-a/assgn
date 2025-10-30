import os
import io
import asyncio
import logging
import base64
import tempfile
from typing import Optional, Dict, Any

from PIL import Image
import pytesseract
import pdf2image
from docx import Document
from dotenv import load_dotenv

import google.generativeai as genai

from telegram import Update, InputFile
from telegram.constants import ParseMode
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from telegram.request import HTTPXRequest

# Logging
logging.basicConfig(
    format='%(asctime)s - %(levelname)s - %(name)s - %(message)s', level=logging.INFO
)
logger = logging.getLogger("assignment_bot")

# Env
load_dotenv(override=True)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GOOGLE_GENERATIVE_AI_API_KEY = os.getenv("GOOGLE_GENERATIVE_AI_API_KEY")
POPPLER_PATH = os.getenv("POPPLER_PATH", "")  # Optional: path to poppler bin on Windows
TESSERACT_CMD = os.getenv("TESSERACT_CMD", "")  # Optional: full path to tesseract.exe

if not TELEGRAM_BOT_TOKEN:
    logger.error("TELEGRAM_BOT_TOKEN is not set in environment or .env file")
if not GOOGLE_GENERATIVE_AI_API_KEY:
    logger.error("GOOGLE_GENERATIVE_AI_API_KEY is not set in environment or .env file")

# Google Generative AI config
genai.configure(api_key=GOOGLE_GENERATIVE_AI_API_KEY or "")
_MODEL_NAME = os.getenv("GENAI_MODEL", "gemini-1.5-pro")


class AssignmentAssistant:
    def __init__(self):
        self.supported_files = {
            'image': ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp'],
            'pdf': ['.pdf'],
            'document': ['.docx'],
            'text': ['.txt']
        }
        self.model = genai.GenerativeModel(_MODEL_NAME)
        # Configure pytesseract if explicit path provided
        if TESSERACT_CMD:
            try:
                pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
            except Exception:
                logger.warning("Failed to set TESSERACT_CMD; continuing with default lookup")

    def extract_text_from_image(self, image_bytes: bytes) -> str:
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as temp_file:
                temp_file.write(image_bytes)
                temp_file_path = temp_file.name
            image = Image.open(temp_file_path)
            text = pytesseract.image_to_string(image)
            os.unlink(temp_file_path)
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting text from image: {e}")
            return ""

    def extract_text_from_pdf(self, pdf_bytes: bytes) -> str:
        try:
            kwargs = {}
            if POPPLER_PATH:
                kwargs["poppler_path"] = POPPLER_PATH
            images = pdf2image.convert_from_bytes(pdf_bytes, **kwargs)
            text = ""
            for image in images:
                text += pytesseract.image_to_string(image) + "\n"
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting text from PDF: {e}")
            return ""

    def extract_text_from_docx(self, docx_bytes: bytes) -> str:
        try:
            document = Document(io.BytesIO(docx_bytes))
            parts = [p.text for p in document.paragraphs if p.text]
            return "\n".join(parts).strip()
        except Exception as e:
            logger.error(f"Error extracting text from DOCX: {e}")
            return ""

    def extract_text_from_txt(self, txt_bytes: bytes) -> str:
        try:
            return txt_bytes.decode('utf-8', errors='ignore').strip()
        except Exception as e:
            logger.error(f"Error extracting text from TXT: {e}")
            return ""

    def create_prompt(self, user_input: str, extracted_text: str = "") -> str:
        base_prompt = (
            "You are an AI-powered Assignment Assistant designed to help students with their academic work. "
            "Provide clear, step-by-step explanations, break down complex concepts, offer examples, "
            "encourage learning, and format responses using Markdown with headings and bullet points.\n\n"
        )
        if extracted_text:
            return (
                f"{base_prompt}The student provided this content (from an uploaded file):\n" \
                f"\"\"\"{extracted_text}\"\"\"\n\n" \
                f"They ask: \"{user_input}\"\n" \
                f"Respond helpfully and educationally."
            )
        return (
            f"{base_prompt}The student asks: \"{user_input}\"\n"
            f"Respond helpfully and educationally."
        )

    async def get_ai_response(self, prompt: str) -> str:
        try:
            response = await asyncio.to_thread(self.model.generate_content, prompt)
            text = getattr(response, 'text', None)
            if not text:
                return "I'm sorry, I couldn't generate a response. Please try rephrasing your question."
            return text.strip()
        except Exception as e:
            logger.error(f"Error from Generative AI: {e}")
            return "I encountered an error while contacting the AI service. Please try again later."

    def process_uploaded_file(self, file_bytes: bytes, file_name: str) -> Dict[str, Any]:
        ext = os.path.splitext(file_name)[1].lower()
        try:
            if ext in self.supported_files['image']:
                text = self.extract_text_from_image(file_bytes)
                ftype = 'image'
            elif ext in self.supported_files['pdf']:
                text = self.extract_text_from_pdf(file_bytes)
                ftype = 'pdf'
            elif ext in self.supported_files['document']:
                text = self.extract_text_from_docx(file_bytes)
                ftype = 'document'
            elif ext in self.supported_files['text']:
                text = self.extract_text_from_txt(file_bytes)
                ftype = 'text'
            else:
                return {"success": False, "file_type": "unsupported", "text": ""}
            return {"success": bool(text), "file_type": ftype, "text": text}
        except Exception as e:
            logger.error(f"File processing error: {e}")
            return {"success": False, "file_type": "error", "text": ""}


assistant = AssignmentAssistant()


# Telegram Handlers
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Hello! I'm your AI Assignment Assistant.\n\n"
        "Send me a question, or upload a file (image, PDF, DOCX, TXT) and add your question."
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "How to use me:\n\n"
        "1) Send a text question.\n"
        "2) Or upload a file and include a question in the caption.\n"
        "Supported: images, PDFs, DOCX, TXT."
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (update.message.text or "").strip()
    if not text:
        return
    prompt = assistant.create_prompt(text)
    await update.message.chat.send_action("typing")
    response = await assistant.get_ai_response(prompt)
    await update.message.reply_text(response, parse_mode=ParseMode.MARKDOWN)


async def _download_file_as_bytes(update: Update, context: ContextTypes.DEFAULT_TYPE, file_id: str) -> bytes:
    file = await context.bot.get_file(file_id)
    bio = io.BytesIO()
    await file.download_to_memory(out=bio)
    return bio.getvalue()


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    photos = update.message.photo
    if not photos:
        return
    # Get highest resolution
    photo = photos[-1]
    image_bytes = await _download_file_as_bytes(update, context, photo.file_id)
    caption = (update.message.caption or "Describe the content").strip()

    processing = assistant.process_uploaded_file(image_bytes, file_name="image.jpg")
    if not processing.get("success"):
        await update.message.reply_text("I couldn't read text from the image. Please ensure it's clear.")
        return

    prompt = assistant.create_prompt(caption, processing["text"])
    await update.message.chat.send_action("typing")
    response = await assistant.get_ai_response(prompt)
    await update.message.reply_text(response, parse_mode=ParseMode.MARKDOWN)


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    doc = update.message.document
    if not doc:
        return

    file_name = doc.file_name or "file"
    # 20MB guard
    if doc.file_size and doc.file_size > 20 * 1024 * 1024:
        await update.message.reply_text("File too large (limit 20MB). Please send a smaller file.")
        return

    file_bytes = await _download_file_as_bytes(update, context, doc.file_id)
    processing = assistant.process_uploaded_file(file_bytes, file_name=file_name)
    if not processing.get("success"):
        await update.message.reply_text(
            "Unsupported or unreadable file. Supported: images, PDFs, DOCX, TXT."
        )
        return

    user_question = (update.message.caption or "Please analyze and explain this content.").strip()
    prompt = assistant.create_prompt(user_question, processing["text"])
    await update.message.chat.send_action("typing")
    response = await assistant.get_ai_response(prompt)
    await update.message.reply_text(response, parse_mode=ParseMode.MARKDOWN)


async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("I didn't understand that command. Try /help")


def main() -> None:
    if not TELEGRAM_BOT_TOKEN or not GOOGLE_GENERATIVE_AI_API_KEY:
        logger.error("Missing TELEGRAM_BOT_TOKEN or GOOGLE_GENERATIVE_AI_API_KEY. Exiting.")
        return

    # Increase HTTP timeouts to mitigate slow networks
    request = HTTPXRequest(
        connect_timeout=30.0,
        read_timeout=60.0,
        write_timeout=30.0,
        pool_timeout=30.0,
    )

    app = (
        ApplicationBuilder()
        .token(TELEGRAM_BOT_TOKEN)
        .request(request)
        .concurrent_updates(True)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))

    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))

    # Text messages
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    # Unknown commands last
    app.add_handler(MessageHandler(filters.COMMAND, unknown))

    logger.info("Bot started. Press Ctrl+C to stop.")
    app.run_polling(close_loop=False)


if __name__ == "__main__":
    main()
