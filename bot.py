import os
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, ConversationHandler, CallbackQueryHandler
from PIL import Image, ImageDraw, ImageFont
from psd_tools import PSDImage
import io

# Получаем токен из переменных окружения Render.com
BOT_TOKEN = os.environ.get('BOT_TOKEN')

if not BOT_TOKEN:
    print("❌ Ошибка: BOT_TOKEN не установлен!")
    print("ℹ️ Установите BOT_TOKEN в настройках Render.com")
    exit(1)

# Список баннеров
BANNERS = {
    "Баннер 1": "banner1.psd",
    "Баннер 2": "banner2.psd", 
    "Баннер 3": "banner3.psd"
}

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Состояния диалога
CHOOSING_BANNER, ENTERING_PROMO = range(2)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда /start"""
    keyboard = [[InlineKeyboardButton("📁 Выбрать баннер", callback_data="choose_banner")]]
    
    await update.message.reply_text(
        "👋 Привет! Я бот для создания баннеров с промокодами.\n\n"
        "Выберите баннер и введите промокод - получите готовый результат!",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def show_banners(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает список баннеров"""
    query = update.callback_query
    await query.answer()
    
    # Создаем кнопки для баннеров
    keyboard = []
    for banner_name in BANNERS.keys():
        keyboard.append([InlineKeyboardButton(banner_name, callback_data=f"select_{banner_name}")])
    
    await query.message.edit_text(
        "🎨 Выберите баннер:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return CHOOSING_BANNER

async def select_banner(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка выбора баннера"""
    query = update.callback_query
    banner_name = query.data.replace('select_', '')
    
    await query.answer(f"Выбран: {banner_name}")
    context.user_data['selected_banner'] = banner_name
    
    await query.message.reply_text(
        f"✅ Выбран: {banner_name}\n\n"
        "📝 Введите ваш промокод:"
    )
    return ENTERING_PROMO

async def process_promocode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Генерация баннера с промокодом"""
    promocode = update.message.text.strip()
    banner_name = context.user_data.get('selected_banner')
    
    if not banner_name:
        await update.message.reply_text("❌ Ошибка. Начните заново /start")
        return ConversationHandler.END
    
    # Сообщение о генерации
    processing_msg = await update.message.reply_text("🔄 Создаю баннер...")
    
    try:
        # Генерация баннера
        psd_file = BANNERS[banner_name]
        final_banner = generate_banner_from_psd(psd_file, promocode)
        
        if final_banner:
            await update.message.reply_photo(
                photo=final_banner,
                caption=f"✅ Готово!\nБаннер: {banner_name}\nПромокод: {promocode}"
            )
            
            # Предлагаем создать еще
            keyboard = [[InlineKeyboardButton("🔄 Создать еще", callback_data="choose_banner")]]
            await update.message.reply_text(
                "Создать еще один баннер?",
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
        else:
            await update.message.reply_text("❌ Ошибка при создании баннера")
    
    except Exception as e:
        logger.error(f"Ошибка генерации: {e}")
        await update.message.reply_text("❌ Произошла ошибка. Попробуйте еще раз.")
    
    finally:
        # Удаляем сообщение о генерации
        await processing_msg.delete()
    
    return ConversationHandler.END

def generate_banner_from_psd(psd_path, promocode):
    """Генерация баннера из PSD файла"""
    try:
        if not os.path.exists(psd_path):
            logger.error(f"Файл не найден: {psd_path}")
            return create_fallback_banner(promocode)
            
        # Открываем PSD
        psd = PSDImage.open(psd_path)
        
        # Ищем текстовый слой
        text_layer = None
        for layer in psd.descendants():
            if hasattr(layer, 'kind') and layer.kind == 'type':
                text_layer = layer
                break
        
        # Заменяем текст или создаем новый слой
        if text_layer:
            text_layer.text = promocode
        else:
            logger.warning("Текстовый слой не найден, создаем поверх")
            return add_text_to_psd(psd, promocode)
        
        # Рендерим результат
        image = psd.composite()
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # Сохраняем как JPEG
        output = io.BytesIO()
        image.save(output, format='JPEG', quality=95)
        output.seek(0)
        
        return output
        
    except Exception as e:
        logger.error(f"Ошибка обработки PSD: {e}")
        return create_fallback_banner(promocode)

def add_text_to_psd(psd, text):
    """Добавляет текст поверх PSD"""
    try:
        image = psd.composite()
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        draw = ImageDraw.Draw(image)
        
        # Пробуем загрузить шрифт
        try:
            font = ImageFont.truetype("arial.ttf", 48)
        except:
            font = ImageFont.load_default()
        
        # Добавляем текст по центру
        width, height = image.size
        text_position = (width // 2, height - 100)
        
        draw.text(
            text_position, 
            text, 
            fill=(255, 255, 255), 
            font=font, 
            anchor="mm",
            stroke_width=2,
            stroke_fill=(0, 0, 0)
        )
        
        output = io.BytesIO()
        image.save(output, format='JPEG', quality=95)
        output.seek(0)
        
        return output
    except Exception as e:
        logger.error(f"Ошибка добавления текста: {e}")
        return None

def create_fallback_banner(promocode):
    """Создает простой баннер если PSD недоступен"""
    try:
        # Создаем простой баннер
        image = Image.new('RGB', (800, 400), color=(30, 64, 175))
        draw = ImageDraw.Draw(image)
        
        try:
            font_large = ImageFont.truetype("arial.ttf", 36)
            font_small = ImageFont.truetype("arial.ttf", 24)
        except:
            font_large = ImageFont.load_default()
            font_small = ImageFont.load_default()
        
        # Заголовок
        draw.text(
            (400, 150), 
            "ВАШ ПРОМОКОД", 
            fill=(255, 255, 255), 
            font=font_large, 
            anchor="mm"
        )
        
        # Промокод
        draw.text(
            (400, 220), 
            promocode, 
            fill=(255, 255, 0), 
            font=font_large, 
            anchor="mm"
        )
        
        # Подпись
        draw.text(
            (400, 350), 
            "Создано Telegram ботом", 
            fill=(200, 200, 200), 
            font=font_small, 
            anchor="mm"
        )
        
        output = io.BytesIO()
        image.save(output, format='JPEG', quality=95)
        output.seek(0)
        
        return output
    except Exception as e:
        logger.error(f"Ошибка создания fallback баннера: {e}")
        return None

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена операции"""
    await update.message.reply_text("❌ Операция отменена. Используйте /start чтобы начать заново.")
    return ConversationHandler.END

def main():
    """Запуск бота"""
    try:
        application = Application.builder().token(BOT_TOKEN).build()
        
        # Настройка обработчиков
        conv_handler = ConversationHandler(
            entry_points=[
                CommandHandler("start", start),
                CallbackQueryHandler(show_banners, pattern="^choose_banner$")
            ],
            states={
                CHOOSING_BANNER: [
                    CallbackQueryHandler(select_banner, pattern="^select_")
                ],
                ENTERING_PROMO: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, process_promocode)
                ],
            },
            fallbacks=[CommandHandler("cancel", cancel)]
        )
        
        application.add_handler(conv_handler)
        
        # Запуск бота
        print("🤖 Бот запускается на Render.com...")
        print("✅ BOT_TOKEN:", "установлен" if BOT_TOKEN else "НЕ УСТАНОВЛЕН")
        print("📁 Доступные баннеры:", list(BANNERS.keys()))
        
        application.run_polling()
        
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
        print(f"💥 Бот упал с ошибкой: {e}")

if __name__ == "__main__":
    main()