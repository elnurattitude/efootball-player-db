import asyncio
import os
import sqlite3
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_USERNAMES = {v.strip().lstrip("@").lower() for v in os.getenv("ADMIN_USERNAMES", "wxetg").split(",") if v.strip()}
ADMIN_IDS = {int(v.strip()) for v in os.getenv("ADMIN_IDS", "").split(",") if v.strip().isdigit()}
REQUIRED_CHANNELS = [v.strip() for v in os.getenv("REQUIRED_CHANNELS", "@monicha_gaming,@monicha_shop").split(",") if v.strip()]
PUBLISH_CHANNELS = [v.strip() for v in os.getenv("PUBLISH_CHANNELS", "@monicha_shop").split(",") if v.strip()]
DB_PATH = os.getenv("DB_PATH", "monicha.db")

if not TOKEN:
    raise RuntimeError("BOT_TOKEN sozlanmagan. .env faylini yarating.")

bot = Bot(TOKEN)
dp = Dispatcher()


class AdForm(StatesGroup):
    photo = State()
    title = State()
    description = State()
    price = State()
    contact = State()


def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with connect() as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS ads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT,
            photo_id TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            price TEXT NOT NULL,
            contact TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL
        )
        """)
        con.execute("""
        CREATE TABLE IF NOT EXISTS admin_users (
            user_id INTEGER PRIMARY KEY,
            username TEXT
        )
        """)


def is_admin(user):
    username = (user.username or "").lower()
    return user.id in ADMIN_IDS or username in ADMIN_USERNAMES


def menu(user):
    rows = [
        [KeyboardButton(text="🛍 Akkauntlar"), KeyboardButton(text="➕ E'lon berish")],
        [KeyboardButton(text="📌 Qoidalar"), KeyboardButton(text="👤 Profil")],
    ]
    if is_admin(user):
        rows.append([KeyboardButton(text="🛠 Admin panel")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


async def subscribed(user_id: int) -> bool:
    for channel in REQUIRED_CHANNELS:
        try:
            member = await bot.get_chat_member(channel, user_id)
            if member.status in ("left", "kicked"):
                return False
        except Exception:
            # Bot must be added to the channels to check membership.
            return False
    return True


def sub_keyboard():
    kb = InlineKeyboardBuilder()
    for channel in REQUIRED_CHANNELS:
        kb.row(InlineKeyboardButton(
            text=f"➕ {channel} kanaliga obuna",
            url=f"https://t.me/{channel.lstrip('@')}"
        ))
    kb.row(InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_sub"))
    return kb.as_markup()


def caption(ad):
    return (
        f"🎮 <b>{ad['title']}</b>\n\n"
        f"{ad['description']}\n\n"
        f"💰 Narx: <b>{ad['price']} so'm</b>\n"
        f"📩 Aloqa: {ad['contact']}\n"
        f"🆔 E'lon: #{ad['id']}\n\n"
        f"⚡ <b>MONICHA GAMING</b>"
    )


@dp.message(Command("myid"))
async def my_id(message: Message):
    await message.answer(
        f"Telegram ID: <code>{message.from_user.id}</code>\n"
        "Ushbu raqamni bot egasi .env faylidagi ADMIN_IDS qatoriga kiritishi mumkin."
    )


@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    if is_admin(message.from_user):
        with connect() as con:
            con.execute(
                "INSERT OR REPLACE INTO admin_users(user_id, username) VALUES(?,?)",
                (message.from_user.id, message.from_user.username)
            )
    if not await subscribed(message.from_user.id):
        await message.answer(
            "👋 <b>MONICHA GAMING</b> ga xush kelibsiz!\n\n"
            "Botdan foydalanish uchun ikkala kanalga obuna bo'ling:",
            reply_markup=sub_keyboard()
        )
        return
    await message.answer(
        "🎮 <b>MONICHA GAMING</b>\n"
        "eFootball akkauntlari uchun premium marketplace.\n\n"
        "Kerakli bo'limni tanlang:",
        reply_markup=menu(message.from_user)
    )


@dp.callback_query(F.data == "check_sub")
async def check_sub(call: CallbackQuery):
    if await subscribed(call.from_user.id):
        await call.message.edit_text("✅ Obuna tasdiqlandi. Botdan foydalanishingiz mumkin.")
        await call.message.answer("🎮 <b>MONICHA GAMING</b>", reply_markup=menu(call.from_user))
    else:
        await call.answer("Ikkala kanalga ham obuna bo'ling.", show_alert=True)


@dp.message(F.text == "➕ E'lon berish")
async def begin_ad(message: Message, state: FSMContext):
    if not await subscribed(message.from_user.id):
        await message.answer("Avval majburiy kanallarga obuna bo'ling.", reply_markup=sub_keyboard())
        return
    await state.set_state(AdForm.photo)
    await message.answer("📸 Akkaunt rasmini yuboring. Maxfiy ma'lumotlarni berkitib qo'ying.")


@dp.message(AdForm.photo, F.photo)
async def save_photo(message: Message, state: FSMContext):
    await state.update_data(photo_id=message.photo[-1].file_id)
    await state.set_state(AdForm.title)
    await message.answer("📝 E'lon sarlavhasini yozing.")


@dp.message(AdForm.photo)
async def photo_hint(message: Message):
    await message.answer("Iltimos, rasmni foto sifatida yuboring.")


@dp.message(AdForm.title)
async def save_title(message: Message, state: FSMContext):
    await state.update_data(title=(message.text or "")[:120])
    await state.set_state(AdForm.description)
    await message.answer("📋 Akkaunt haqida batafsil ma'lumot yozing.")


@dp.message(AdForm.description)
async def save_description(message: Message, state: FSMContext):
    await state.update_data(description=(message.text or "")[:1500])
    await state.set_state(AdForm.price)
    await message.answer("💰 Narxini so'mda kiriting. Masalan: 250 000")


@dp.message(AdForm.price)
async def save_price(message: Message, state: FSMContext):
    await state.update_data(price=(message.text or "")[:40])
    await state.set_state(AdForm.contact)
    await message.answer("☎️ Aloqa uchun Telegram username yozing. Masalan: @username")


@dp.message(AdForm.contact)
async def save_contact(message: Message, state: FSMContext):
    contact = (message.text or "").strip()
    if not contact.startswith("@") or len(contact) < 3:
        await message.answer("Username @ bilan boshlanishi kerak. Masalan: @username")
        return
    data = await state.get_data()
    user = message.from_user
    with connect() as con:
        cur = con.execute(
            """INSERT INTO ads(user_id, username, photo_id, title, description, price, contact, created_at)
               VALUES(?,?,?,?,?,?,?,?)""",
            (user.id, user.username, data["photo_id"], data["title"],
             data["description"], data["price"], contact, datetime.now(timezone.utc).isoformat())
        )
        ad_id = cur.lastrowid
        admins = con.execute("SELECT user_id FROM admin_users").fetchall()
    await state.clear()
    await message.answer(
        f"✅ E'loningiz #{ad_id} qabul qilindi. Admin tekshiruvidan so'ng @monicha_shop kanaliga chiqadi.",
        reply_markup=menu(user)
    )
    with connect() as con:
        ad = con.execute("SELECT * FROM ads WHERE id=?", (ad_id,)).fetchone()
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"approve:{ad_id}"),
        InlineKeyboardButton(text="❌ Rad etish", callback_data=f"reject:{ad_id}")
    ]])
    review_caption = "🆕 <b>Yangi e'lon — moderatsiya</b>\n\n" + caption(ad)
    sent_to = set()
    for admin_id in ADMIN_IDS | {row["user_id"] for row in admins}:
        try:
            await bot.send_photo(admin_id, ad["photo_id"], caption=review_caption, reply_markup=kb)
            sent_to.add(admin_id)
        except Exception:
            pass
    if not sent_to:
        await message.answer("⚠️ Admin xabarnomasi yuborilmadi. Admin botni /start qilishi va ADMIN_IDS sozlanishi kerak.")


@dp.callback_query(F.data.startswith("approve:"))
async def approve(call: CallbackQuery):
    if not is_admin(call.from_user):
        await call.answer("Admin huquqi kerak.", show_alert=True)
        return
    ad_id = int(call.data.split(":")[1])
    with connect() as con:
        ad = con.execute("SELECT * FROM ads WHERE id=?", (ad_id,)).fetchone()
        if not ad or ad["status"] != "pending":
            await call.answer("E'lon topilmadi yoki avval ko'rib chiqilgan.", show_alert=True)
            return
    sent = []
    failed = []
    for channel in PUBLISH_CHANNELS:
        try:
            await bot.send_photo(channel, ad["photo_id"], caption=caption(ad))
            sent.append(channel)
        except Exception:
            failed.append(channel)
    if sent:
        with connect() as con:
            con.execute("UPDATE ads SET status='published' WHERE id=?", (ad_id,))
        await bot.send_message(ad["user_id"], f"🎉 E'loningiz #{ad_id} tasdiqlandi va {', '.join(sent)} kanaliga joylandi.")
        await call.message.edit_caption((call.message.caption or "") + "\n\n✅ TASDIQLANDI: " + ", ".join(sent))
    else:
        await call.message.edit_caption((call.message.caption or "") + "\n\n⚠️ Kanalga joylanmadi. Bot admin huquqini tekshiring.")
        await bot.send_message(ad["user_id"], f"E'loningiz #{ad_id} tasdiqlandi, ammo kanalga joylashda xatolik yuz berdi.")
    await call.answer("Moderatsiya yakunlandi.")


@dp.callback_query(F.data.startswith("reject:"))
async def reject(call: CallbackQuery):
    if not is_admin(call.from_user):
        await call.answer("Admin huquqi kerak.", show_alert=True)
        return
    ad_id = int(call.data.split(":")[1])
    with connect() as con:
        ad = con.execute("SELECT * FROM ads WHERE id=?", (ad_id,)).fetchone()
        if not ad or ad["status"] != "pending":
            await call.answer("E'lon topilmadi yoki avval ko'rib chiqilgan.", show_alert=True)
            return
        con.execute("UPDATE ads SET status='rejected' WHERE id=?", (ad_id,))
    await call.message.edit_caption((call.message.caption or "") + "\n\n❌ RAD ETILDI")
    await bot.send_message(ad["user_id"], f"❌ E'loningiz #{ad_id} rad etildi.")
    await call.answer("E'lon rad etildi.")


@dp.message(F.text == "🛍 Akkauntlar")
async def show_ads(message: Message):
    if not await subscribed(message.from_user.id):
        await message.answer("Avval majburiy kanallarga obuna bo'ling.", reply_markup=sub_keyboard())
        return
    with connect() as con:
        ads = con.execute("SELECT * FROM ads WHERE status='published' ORDER BY id DESC LIMIT 10").fetchall()
    if not ads:
        await message.answer("Hozircha e'lonlar mavjud emas.")
        return
    for ad in ads:
        await message.answer_photo(ad["photo_id"], caption=caption(ad))


@dp.message(F.text == "📌 Qoidalar")
async def rules(message: Message):
    await message.answer(
        "📌 <b>MONICHA GAMING QOIDALARI</b>\n\n"
        "1. Faqat o'zingizga tegishli akkauntni e'lon qiling.\n"
        "2. Narx va ma'lumotlarni aniq kiriting.\n"
        "3. Soxta rasm va firibgarlik taqiqlanadi.\n"
        "4. Har bir e'lon admin tekshiruvidan o'tadi.\n"
        "5. Hozircha e'lon berish bepul."
    )


@dp.message(F.text == "👤 Profil")
async def profile(message: Message):
    with connect() as con:
        count = con.execute("SELECT COUNT(*) FROM ads WHERE user_id=?", (message.from_user.id,)).fetchone()[0]
    await message.answer(f"👤 ID: <code>{message.from_user.id}</code>\n📢 Yuborgan e'lonlaringiz: {count}")


@dp.message(Command("admin"))
@dp.message(F.text == "🛠 Admin panel")
async def admin_panel(message: Message):
    if not is_admin(message.from_user):
        await message.answer("Admin huquqi mavjud emas.")
        return
    with connect() as con:
        pending = con.execute("SELECT COUNT(*) FROM ads WHERE status='pending'").fetchone()[0]
        total = con.execute("SELECT COUNT(*) FROM ads").fetchone()[0]
    await message.answer(
        f"🛠 <b>ADMIN PANEL</b>\n\n⏳ Kutilayotgan: {pending}\n📦 Jami e'lonlar: {total}\n"
        "Yangi e'lonlar moderatsiya uchun shu akkauntga yuboriladi."
    )


async def main():
    init_db()
    print("MONICHA GAMING bot started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
