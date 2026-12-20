import asyncio
import html
import os
import re
import sqlite3
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton, BotCommand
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

bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()


class BuyForm(StatesGroup):
    photo = State()
    title = State()
    description = State()
    budget = State()
    contact = State()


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
        con.execute("CREATE INDEX IF NOT EXISTS idx_ads_status_id ON ads(status, id DESC)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_ads_user_status ON ads(user_id, status)")
        con.execute("""
        CREATE TABLE IF NOT EXISTS buy_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT,
            photo_id TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            budget TEXT NOT NULL,
            contact TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL
        )
        """)
        con.execute("CREATE INDEX IF NOT EXISTS idx_buy_status_id ON buy_requests(status, id DESC)")


def is_admin(user):
    username = (user.username or "").lower()
    return user.id in ADMIN_IDS or username in ADMIN_USERNAMES


def menu(user):
    rows = [
        [KeyboardButton(text="🎮 Marketplace"), KeyboardButton(text="📤 E'lon joylash")],
        [KeyboardButton(text="📚 Qoidalar"), KeyboardButton(text="👤 Kabinet")],
    ]
    if is_admin(user):
        rows.append([KeyboardButton(text="⚙️ Admin panel")])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Monicha Gaming — bo'limni tanlang"
    )


def posting_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📤 Akkaunt sotish")],
            [KeyboardButton(text="🛒 Akkaunt olish")],
            [KeyboardButton(text="⬅️ Asosiy menyu")],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Sotish yoki akkaunt qidirish"
    )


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


def caption(ad, moderation=False):
    title = html.escape(str(ad["title"]))
    description = html.escape(str(ad["description"]))
    price = html.escape(str(ad["price"]))
    contact = html.escape(str(ad["contact"]))
    header = (
        ("🆕 <b>ADMIN MODERATSIYASI</b>\n\n" if moderation else "")
        + "⚡ <b>🎮 AKKAUNT SOTILADI</b>\n"
        + "━━━━━━━━━━━━━━━━━━━━\n"
        + f"🏷 <b>{title}</b>\n\n"
        + "<blockquote>"
        + f"💸 <b>Narx:</b> {price} so'm\n"
        + f"📩 <b>Murojaat:</b> {contact}\n\n"
        + "📝 <b>Qo'shilgan ma'lumot:</b>\n"
    )
    footer = (
        "</blockquote>\n\n<blockquote>"
        + "🛡 <b>OLDI-SOTDI GARANT ADMIN</b>\n👤 @wxetg\n\n"
        + "🪙 <b>ARZON DONAT XIZMATI</b>\n👤 @wxetg\n\n"
        + "🚀 <b>AKKAUNT KUCHAYTIRISH</b>\n👤 @wxetg"
        + "</blockquote>\n"
        + ("🛡 <i>Admin tekshiruvi uchun</i>\n" if moderation else "📢 <b>E'lon joylash uchun:</b> @monicha_shopbot\n")
        + "✨ <b>MONICHA GAMING</b>"
    )
    available = max(0, 1024 - len(header) - len(footer) - len("</blockquote>"))
    if len(description) > available:
        description = description[:max(0, available - 1)].rstrip() + "…"
    return header + description + footer


def buy_caption(item, moderation=False):
    title = html.escape(str(item["title"]))
    description = html.escape(str(item["description"]))
    budget = html.escape(str(item["budget"]))
    contact = html.escape(str(item["contact"]))
    header = (
        ("🆕 <b>ADMIN MODERATSIYASI</b>\n\n" if moderation else "")
        + "🛒 <b>AKKAUNT SOTIB OLAMAN</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        + f"🎯 <b>Qidirilayotgan akkaunt:</b> {title}\n\n"
        + "<blockquote>"
        + f"💰 <b>Byudjet:</b> {budget}\n📩 <b>Murojaat:</b> {contact}\n\n"
        + "📝 <b>Talablar:</b>\n"
    )
    footer = (
        "</blockquote>\n\n<blockquote>"
        + "🛡 <b>OLDI-SOTDI GARANT ADMIN</b>\n👤 @wxetg\n\n"
        + "🪙 <b>ARZON DONAT XIZMATI</b>\n👤 @wxetg\n\n"
        + "🚀 <b>AKKAUNT KUCHAYTIRISH</b>\n👤 @wxetg"
        + "</blockquote>\n"
        + ("🛡 <i>Admin tekshiruvi uchun</i>\n" if moderation else "📢 <b>E'lon joylash uchun:</b> @monicha_shopbot\n")
        + "✨ <b>MONICHA GAMING</b>"
    )
    available = max(0, 1024 - len(header) - len(footer) - len("</blockquote>"))
    if len(description) > available:
        description = description[:max(0, available - 1)].rstrip() + "…"
    return header + description + footer

def listing_keyboard(ad):
    username = ad["contact"].strip().lstrip("@")
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="📩 Sotuvchi bilan bog'lanish",
            url=f"https://t.me/{username}"
        )
    ]])


@dp.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    if await state.get_state():
        await state.clear()
        await message.answer("✖️ E'lon joylash bekor qilindi.", reply_markup=menu(message.from_user))
    else:
        await message.answer("Hozir faol jarayon yo'q.", reply_markup=menu(message.from_user))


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
            "👋 <b>MONICHA GAMING</b> ga xush kelibsiz!\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🔐 <b>Davom etish uchun</b> quyidagi kanallarga obuna bo'ling.\n"
            "📣 Yangiliklar va yangi e'lonlar sizni kutmoqda!\n\n"
            "👇 <i>Obuna bo'lgach, tekshirish tugmasini bosing.</i>",
            reply_markup=sub_keyboard()
        )
        return
    await message.answer(
        "━━━━━━━━━━━━━━━━━━\n"
        "🎮 <b>MONICHA GAMING</b>\n"
        "<i>eFootball account marketplace</i>\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "🚀 eFootball akkauntlari uchun zamonaviy savdo maydoni.\n\n"
        "🛍 <b>Akkauntlarni ko'ring</b>\n"
        "📤 <b>O'z akkauntingizni joylang</b>\n"
        "🔒 Har bir e'lon moderatsiyadan o'tadi.\n\n"
        "👇 <b>Bo'limni tanlang:</b>",
        reply_markup=menu(message.from_user)
    )


@dp.callback_query(F.data == "check_sub")
async def check_sub(call: CallbackQuery):
    if await subscribed(call.from_user.id):
        await call.message.edit_text("✅ Obuna tasdiqlandi. Botdan foydalanishingiz mumkin.")
        await call.message.answer("🎮 <b>MONICHA GAMING</b>", reply_markup=menu(call.from_user))
    else:
        await call.answer("Ikkala kanalga ham obuna bo'ling.", show_alert=True)


@dp.message(F.text == "📤 E'lon joylash")
async def open_posting_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "━━━━━━━━━━━━━━━━━━\n📤 <b>E'LON JOYLASH</b>\n━━━━━━━━━━━━━━━━━━\n\n"
        "Kerakli xizmatni tanlang:",
        reply_markup=posting_menu()
    )


@dp.message(F.text == "⬅️ Asosiy menyu")
async def back_to_main_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("🏠 Asosiy menyu", reply_markup=menu(message.from_user))


@dp.message(F.text == "📤 Akkaunt sotish")
async def begin_ad(message: Message, state: FSMContext):
    if not await subscribed(message.from_user.id):
        await message.answer("Avval majburiy kanallarga obuna bo'ling.", reply_markup=sub_keyboard())
        return
    await state.set_state(AdForm.photo)
    await message.answer(
        "━━━━━━━━━━━━━━━━━━\n📤 <b>YANGI E'LON</b>\n━━━━━━━━━━━━━━━━━━\n\n"
        "1/5 — <b>Akkaunt rasmi</b>\n"
        "Akkaunt skrinshotini yuboring. Login, parol va boshqa maxfiy ma'lumotlarni rasmda ko'rsatmang.\n\n"
        "Bekor qilish: /cancel"
    )


@dp.message(AdForm.photo, F.photo)
async def save_photo(message: Message, state: FSMContext):
    await state.update_data(photo_id=message.photo[-1].file_id)
    await state.set_state(AdForm.title)
    await message.answer("━━━━━━━━━━━━━━━━━━\n🧩 <b>2 / 5 · SARLAVHA</b>\n━━━━━━━━━━━━━━━━━━\n🏷 Akkauntingizga jozibali va aniq nom yozing.")


@dp.message(AdForm.photo)
async def photo_hint(message: Message):
    await message.answer("📸 Iltimos, akkaunt rasmini foto sifatida yuboring.\n💡 Maxfiy ma'lumotlarni berkitishni unutmang.")


@dp.message(AdForm.title)
async def save_title(message: Message, state: FSMContext):
    title = (message.text or "").strip()
    if not title:
        await message.answer("⚠️ Sarlavha bo'sh bo'lmasligi kerak. Qayta kiriting.")
        return
    await state.update_data(title=title[:120])
    await state.set_state(AdForm.description)
    await message.answer("━━━━━━━━━━━━━━━━━━\n📝 <b>3 / 5 · TAVSIF</b>\n━━━━━━━━━━━━━━━━━━\n⭐ Tarkibi, kuchli tomonlari va muhim ma'lumotlarini yozing.")


@dp.message(AdForm.description)
async def save_description(message: Message, state: FSMContext):
    description = (message.text or "").strip()
    if not description:
        await message.answer("⚠️ Tavsif bo'sh bo'lmasligi kerak. Qayta kiriting.")
        return
    await state.update_data(description=description[:1500])
    await state.set_state(AdForm.price)
    await message.answer("━━━━━━━━━━━━━━━━━━\n💳 <b>4 / 5 · NARX</b>\n━━━━━━━━━━━━━━━━━━\n💰 Narxni so'mda, faqat raqam bilan kiriting.\nMasalan: <code>250000</code>")


@dp.message(AdForm.price)
async def save_price(message: Message, state: FSMContext):
    raw_price = (message.text or "").replace(" ", "").replace(",", "")
    if not raw_price.isdigit() or int(raw_price) <= 0:
        await message.answer("⚠️ <b>Noto'g'ri narx!</b>\nFaqat musbat raqam kiriting. Masalan: <code>250000</code>")
        return
    await state.update_data(price=f"{int(raw_price):,}".replace(",", " "))
    await state.set_state(AdForm.contact)
    await message.answer("━━━━━━━━━━━━━━━━━━\n📩 <b>5 / 5 · ALOQA</b>\n━━━━━━━━━━━━━━━━━━\n👤 Xaridor siz bilan bog'lanishi uchun username kiriting.\nMasalan: <code>@username</code>")


@dp.message(AdForm.contact)
async def save_contact(message: Message, state: FSMContext):
    contact = (message.text or "").strip()
    if not re.fullmatch(r"@[A-Za-z0-9_]{5,32}", contact):
        await message.answer("⚠️ Telegram username noto'g'ri. Faqat harf, raqam va _ ishlating.\nMasalan: <code>@username</code>")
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
        f"🎉 <b>E'loningiz qabul qilindi!</b>\n\n🆔 Raqam: <code>#{ad_id}</code>\n🕵️ Holat: <b>Moderatsiya kutilmoqda</b>\n📣 Tasdiqlansa, @monicha_shop kanalida e'lon qilinadi.\n\n💎 Monicha Gaming'ni tanlaganingiz uchun rahmat!",
        reply_markup=menu(user)
    )
    with connect() as con:
        ad = con.execute("SELECT * FROM ads WHERE id=?", (ad_id,)).fetchone()
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"approve:{ad_id}"),
        InlineKeyboardButton(text="❌ Rad etish", callback_data=f"reject:{ad_id}")
    ]])
    review_caption = caption(ad, moderation=True)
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
            await bot.send_photo(channel, ad["photo_id"], caption=caption(ad), reply_markup=listing_keyboard(ad))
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


@dp.message(F.text == "🎮 Marketplace")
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
        await message.answer_photo(ad["photo_id"], caption=caption(ad), reply_markup=listing_keyboard(ad))



@dp.message(F.text == "🛒 Akkaunt olish")
async def begin_buy(message: Message, state: FSMContext):
    if not await subscribed(message.from_user.id):
        await message.answer("Avval majburiy kanallarga obuna bo'ling.", reply_markup=sub_keyboard())
        return
    await state.set_state(BuyForm.photo)
    await message.answer("━━━━━━━━━━━━━━━━━━\n🛒 <b>AKKAUNT QIDIRUV</b>\n━━━━━━━━━━━━━━━━━━\n\n1/5 — <b>Namuna rasmi</b>\nKerakli akkauntga o'xshash rasm yuboring. Maxfiy ma'lumot yubormang.\nBekor qilish: /cancel")


@dp.message(BuyForm.photo, F.photo)
async def buy_save_photo(message: Message, state: FSMContext):
    await state.update_data(buy_photo_id=message.photo[-1].file_id)
    await state.set_state(BuyForm.title)
    await message.answer("🧩 <b>2 / 5 · QANDAY AKKAUNT?</b>\nKerakli akkaunt nomi yoki asosiy talabni yozing.")


@dp.message(BuyForm.photo)
async def buy_photo_hint(message: Message):
    await message.answer("📸 Iltimos, namuna rasmini foto sifatida yuboring.")


@dp.message(BuyForm.title)
async def buy_save_title(message: Message, state: FSMContext):
    title = (message.text or "").strip()
    if not title:
        await message.answer("⚠️ Talab nomi bo'sh bo'lmasin.")
        return
    await state.update_data(buy_title=title[:120])
    await state.set_state(BuyForm.description)
    await message.answer("📝 <b>3 / 5 · QO'SHIMCHA TALABLAR</b>\nKerakli futbolchilar, reyting va boshqa shartlarni yozing.")


@dp.message(BuyForm.description)
async def buy_save_description(message: Message, state: FSMContext):
    description = (message.text or "").strip()
    if not description:
        await message.answer("⚠️ Talablarni yozing.")
        return
    await state.update_data(buy_description=description[:1200])
    await state.set_state(BuyForm.budget)
    await message.answer("💰 <b>4 / 5 · BYUDJET</b>\nMaksimal byudjetni so'mda kiriting. Masalan: <code>500000</code>")


@dp.message(BuyForm.budget)
async def buy_save_budget(message: Message, state: FSMContext):
    raw = (message.text or "").replace(" ", "").replace(",", "")
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("⚠️ Byudjet musbat raqam bo'lishi kerak. Masalan: <code>500000</code>")
        return
    await state.update_data(buy_budget=f"{int(raw):,}".replace(",", " "))
    await state.set_state(BuyForm.contact)
    await message.answer("📩 <b>5 / 5 · ALOQA</b>\nUsername kiriting. Masalan: <code>@username</code>")


@dp.message(BuyForm.contact)
async def buy_save_contact(message: Message, state: FSMContext):
    contact = (message.text or "").strip()
    if not re.fullmatch(r"@[A-Za-z0-9_]{5,32}", contact):
        await message.answer("⚠️ Username noto'g'ri. Masalan: <code>@username</code>")
        return
    data = await state.get_data()
    user = message.from_user
    with connect() as con:
        cur = con.execute(
            """INSERT INTO buy_requests(user_id, username, photo_id, title, description, budget, contact, created_at)
               VALUES(?,?,?,?,?,?,?,?)""",
            (user.id, user.username, data["buy_photo_id"], data["buy_title"],
             data["buy_description"], data["buy_budget"], contact, datetime.now(timezone.utc).isoformat())
        )
        request_id = cur.lastrowid
        admins = con.execute("SELECT user_id FROM admin_users").fetchall()
    await state.clear()
    await message.answer(f"✅ <b>Akkaunt qidiruv so'rovingiz qabul qilindi!</b>\n🆔 <code>#{request_id}</code>\n🛡 Admin tekshiruvidan so'ng kanalga joylanadi.", reply_markup=menu(user))
    with connect() as con:
        item = con.execute("SELECT * FROM buy_requests WHERE id=?", (request_id,)).fetchone()
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"buyapprove:{request_id}"),
        InlineKeyboardButton(text="❌ Rad etish", callback_data=f"buyreject:{request_id}")
    ]])
    sent = set()
    for admin_id in ADMIN_IDS | {row["user_id"] for row in admins}:
        try:
            await bot.send_photo(admin_id, item["photo_id"], caption=buy_caption(item, moderation=True), reply_markup=kb)
            sent.add(admin_id)
        except Exception:
            pass
    if not sent:
        await message.answer("⚠️ Admin xabarnomasi yuborilmadi. Admin botni /start qilganini tekshiring.")


@dp.callback_query(F.data.startswith("buyapprove:"))
async def buy_approve(call: CallbackQuery):
    if not is_admin(call.from_user):
        await call.answer("Admin huquqi kerak.", show_alert=True)
        return
    request_id = int(call.data.split(":")[1])
    with connect() as con:
        item = con.execute("SELECT * FROM buy_requests WHERE id=?", (request_id,)).fetchone()
        if not item or item["status"] != "pending":
            await call.answer("So'rov topilmadi yoki avval ko'rib chiqilgan.", show_alert=True)
            return
    sent = []
    for channel in PUBLISH_CHANNELS:
        try:
            await bot.send_photo(channel, item["photo_id"], caption=buy_caption(item), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="📩 Xaridor bilan bog'lanish", url=f"https://t.me/{item['contact'].lstrip('@')}")
            ]]))
            sent.append(channel)
        except Exception:
            pass
    if not sent:
        await call.answer("Kanalga joylash amalga oshmadi. Bot huquqlarini tekshiring.", show_alert=True)
        return
    with connect() as con:
        con.execute("UPDATE buy_requests SET status='published' WHERE id=?", (request_id,))
    await bot.send_message(item["user_id"], f"🎉 Akkaunt qidiruv so'rovingiz #{request_id} kanalga joylandi.")
    await call.message.edit_caption((call.message.caption or "") + "\n\n✅ TASDIQLANDI")
    await call.answer("So'rov tasdiqlandi.")


@dp.callback_query(F.data.startswith("buyreject:"))
async def buy_reject(call: CallbackQuery):
    if not is_admin(call.from_user):
        await call.answer("Admin huquqi kerak.", show_alert=True)
        return
    request_id = int(call.data.split(":")[1])
    with connect() as con:
        item = con.execute("SELECT * FROM buy_requests WHERE id=?", (request_id,)).fetchone()
        if not item or item["status"] != "pending":
            await call.answer("So'rov topilmadi yoki avval ko'rib chiqilgan.", show_alert=True)
            return
        con.execute("UPDATE buy_requests SET status='rejected' WHERE id=?", (request_id,))
    await call.message.edit_caption((call.message.caption or "") + "\n\n❌ RAD ETILDI")
    await bot.send_message(item["user_id"], f"❌ Akkaunt qidiruv so'rovingiz #{request_id} rad etildi.")
    await call.answer("So'rov rad etildi.")


@dp.message(F.text == "📚 Qoidalar")
async def rules(message: Message):
    await message.answer(
        "╭━━━━━━━━━━━━━━━━━━╮\n   📚 <b>MONICHA GAMING</b>\n      <i>COMMUNITY RULES</i>\n╰━━━━━━━━━━━━━━━━━━╯\n\n"
        "① Faqat o'zingizga tegishli akkauntni joylang.\n"
        "② Rasm, tavsif va narx haqiqiy bo'lishi shart.\n"
        "③ Login, parol yoki maxfiy ma'lumotlarni e'lon rasmiga qo'ymang.\n"
        "④ Firibgarlik, soxta ma'lumot va spam taqiqlanadi.\n"
        "⑤ Har bir e'lon admin tomonidan tekshiriladi.\n"
        "⑥ Hozircha e'lon joylash mutlaqo bepul.\n\n"
        "⚠️ Xarid qilishdan oldin sotuvchi ma'lumotlarini mustaqil tekshiring.\n"
        "━━━━━━━━━━━━━━━━━━"
    )


@dp.message(F.text == "👤 Kabinet")
async def profile(message: Message):
    with connect() as con:
        count = con.execute("SELECT COUNT(*) FROM ads WHERE user_id=?", (message.from_user.id,)).fetchone()[0]
    with connect() as con:
        published = con.execute("SELECT COUNT(*) FROM ads WHERE user_id=? AND status='published'", (message.from_user.id,)).fetchone()[0]
        pending = con.execute("SELECT COUNT(*) FROM ads WHERE user_id=? AND status='pending'", (message.from_user.id,)).fetchone()[0]
        rejected = con.execute("SELECT COUNT(*) FROM ads WHERE user_id=? AND status='rejected'", (message.from_user.id,)).fetchone()[0]
    username = f"@{message.from_user.username}" if message.from_user.username else "O'rnatilmagan"
    await message.answer(
        "━━━━━━━━━━━━━━━━━━\n👤 <b>SHAXSIY KABINET</b>\n━━━━━━━━━━━━━━━━━━\n\n"
        f"🪪 Telegram ID: <code>{message.from_user.id}</code>\n"
        f"🔗 Username: {username}\n\n"
        f"📦 Jami e'lonlar: <b>{count}</b>\n"
        f"🟢 Joylangan: {published}\n"
        f"🟡 Ko'rib chiqilmoqda: {pending}\n"
        f"🔴 Rad etilgan: {rejected}\n\n"
        "💎 <b>MONICHA GAMING · PREMIUM MEMBER</b>"
    )


@dp.message(Command("pending"))
async def pending_ads(message: Message):
    if not is_admin(message.from_user):
        await message.answer("⛔ Bu bo'lim faqat adminlar uchun.")
        return
    with connect() as con:
        ads = con.execute(
            "SELECT * FROM ads WHERE status='pending' ORDER BY id ASC LIMIT 20"
        ).fetchall()
    if not ads:
        await message.answer("✅ Hozircha moderatsiya kutilayotgan e'lon yo'q.")
        return
    await message.answer(f"🛡 <b>MODERATSIYA NAVBATI</b>\n📥 Kutilayotgan e'lonlar: <b>{len(ads)}</b>")
    for ad in ads:
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"approve:{ad['id']}"),
            InlineKeyboardButton(text="❌ Rad etish", callback_data=f"reject:{ad['id']}")
        ]])
        await message.answer_photo(
            ad["photo_id"], caption=caption(ad, moderation=True), reply_markup=kb
        )


@dp.message(Command("admin"))
@dp.message(F.text == "⚙️ Admin panel")
async def admin_panel(message: Message):
    if not is_admin(message.from_user):
        await message.answer("Admin huquqi mavjud emas.")
        return
    with connect() as con:
        pending = con.execute("SELECT COUNT(*) FROM ads WHERE status='pending'").fetchone()[0]
        total = con.execute("SELECT COUNT(*) FROM ads").fetchone()[0]
    await message.answer(
        f"╭━━━━━━━━━━━━━━━━━━╮\n   ⚙️ <b>ADMIN CONTROL</b>\n╰━━━━━━━━━━━━━━━━━━╯\n\n"
        f"🟡 Moderatsiya kutilmoqda: <b>{pending}</b>\n"
        f"📦 Jami e'lonlar: <b>{total}</b>\n\n"
        "Yangi e'lonlar ushbu akkauntga avtomatik yuboriladi.\n"
        "📥 Navbatni ko'rish: /pending\n"
        "━━━━━━━━━━━━━━━━━━"
    )


async def main():
    init_db()
    await bot.set_my_commands([
        BotCommand(command="start", description="Asosiy menyu"),
        BotCommand(command="cancel", description="Joriy amalni bekor qilish"),
        BotCommand(command="myid", description="Telegram ID ni ko'rish"),
        BotCommand(command="admin", description="Admin panel"),
        BotCommand(command="pending", description="Kutilayotgan e'lonlarni moderatsiya qilish"),
    ])
    print("MONICHA GAMING bot started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
