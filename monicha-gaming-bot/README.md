# Monicha Gaming

Telegram-only eFootball account marketplace bot. Mini App ishlatilmaydi.

## Features
- Majburiy obuna: @monicha_gaming va @monicha_shop
- E'lon berish: rasm, sarlavha, tavsif, narx va aloqa
- Admin moderatsiyasi: tasdiqlash/rad etish
- Tasdiqlangan e'lonlarni avtomatik @monicha_shop kanaliga chiqarish
- Akkauntlar ro'yxati, profil va qoidalar
- Hozircha e'lon berish bepul

## Setup
1. Python 3.10+ o'rnating.
2. `pip install -r requirements.txt`
3. `.env.example` faylidan nusxa olib `.env` yarating.
4. @BotFather tokenini `BOT_TOKEN` ga kiriting.
5. Botni @monicha_gaming va @monicha_shop kanallariga qo'shing.
6. Obunani tekshirish uchun bot ikkala kanalga qo'shilgan bo'lishi kerak.
7. Avtomatik post uchun bot @monicha_shop kanalida administrator va post yozish huquqiga ega bo'lishi kerak.
8. @wxetg botga /start yuborsin va /myid orqali Telegram ID sini olsin. Shu ID ni `ADMIN_IDS` ga kiriting. Username admin tekshiruvi uchun ham sozlangan.

## Run
```bash
python bot.py
```

## Security
- Haqiqiy bot tokenini GitHub'ga yoki kodga joylamang.
- Faqat server environment variables / secret settings ichida saqlang.
- Bot tokeni oshkor bo'lsa, @BotFather orqali yangilang.

## Environment variables
- `BOT_TOKEN`: BotFather tokeni
- `ADMIN_USERNAMES`: admin username lar, vergul bilan
- `ADMIN_IDS`: admin raqamli Telegram ID lar, vergul bilan
- `REQUIRED_CHANNELS`: obuna shart bo'lgan kanallar
- `PUBLISH_CHANNELS`: tasdiqlangan e'lonlar chiqadigan kanal(lar)
- `DB_PATH`: SQLite database fayli
