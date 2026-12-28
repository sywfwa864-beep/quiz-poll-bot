#!/usr/bin/env python3
"""
بوت أسئلة الاختبار السريعة — Quiz Poll Bot
============================================
أي حد يبعت للبوت سؤال واختياراته في رسالة واحدة، والبوت يحوّله فورًا
لاستطلاع اختبار (Quiz Poll) بتاع Telegram نفسه: سؤال واختيارات،
والطالب يختار فيعرف صح ولا غلط وتظهر له الإجابة الصحيحة والشرح.

الصيغة الأسرع:
    ما عاصمة مصر؟
    القاهرة ✅
    الإسكندرية
    الجيزة
    أسوان

لوحة الأدمن (/admin للمالك والأدمنز):
- إحصائيات: عدد الأعضاء، الجدد النهاردة، النشطين، المحظورين، الأسئلة المنشورة
- قائمة الأعضاء وبيانات كل عضو (الاسم، اليوزرنيم، الآي دي، تاريخ الدخول)
- حظر / فك حظر أي عضو
- إضافة أدمنز جدد من داخل البوت (المالك بس) وحذفهم
- إشعار فوري للمالك والأدمنز عند دخول عضو جديد، باسمه وحسابه والآي دي
  بتاعه ورابط يفتح حسابه حتى لو معندوش يوزرنيم، مع زراري حظر وترقية

متغيرات البيئة:
  BOT_TOKEN        (إلزامي) توكن البوت من BotFather — مكانه Railway Variables بس
  OWNER_ID         الآي دي الرقمي للمالك (الأدمن الأساسي). اعرفه من /myid في البوت
  DATA_DIR         مكان قاعدة البيانات (افتراضي /data لو موجود، وإلا ./data)
  NOTIFY_NEW_USERS 1 = إشعار عند دخول عضو جديد (افتراضي)، 0 = إيقاف
"""

from __future__ import annotations

import asyncio
import html
import logging
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Poll,
    Update,
    User,
)
from telegram.constants import ChatType, ParseMode
from telegram.error import BadRequest, RetryAfter, TelegramError
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from quiz_parser import Quiz, parse_questions, shuffled
from storage import Storage

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO
)
logger = logging.getLogger("quiz-poll-bot")

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
OWNER_ID = int(os.environ["OWNER_ID"]) if os.environ.get("OWNER_ID", "").strip().isdigit() else None
NOTIFY_NEW_USERS = os.environ.get("NOTIFY_NEW_USERS", "1").strip() != "0"
_data_dir = os.environ.get("DATA_DIR", "").strip()
DATA_DIR = Path(_data_dir) if _data_dir else (Path("/data") if Path("/data").is_dir() else Path("./data"))
TZ = ZoneInfo("Africa/Cairo")

db = Storage(DATA_DIR / "bot.db")
DEFAULT_SETTINGS = {"anonymous": True, "shuffle": False, "target": None, "target_title": None}
PAGE_SIZE = 10

EXAMPLE_TEXT = """ما عاصمة مصر؟
القاهرة ✅
الإسكندرية
الجيزة
أسوان
---
أي كوكب يُلقَّب بالكوكب الأحمر؟
أ) الزهرة
ب) المريخ
ج) المشتري
د) زحل
الإجابة: ب
شرح: لونه الأحمر بسبب أكسيد الحديد على سطحه."""

WELCOME = """أهلًا بيك 👋 أنا بوت الأسئلة السريعة.

ابعتلي سؤال واختياراته في رسالة واحدة، وأنا أحوّله فورًا لاستطلاع اختبار (Quiz) بتاع Telegram: الطالب يختار فيعرف صح ولا غلط على طول.

أسرع صيغة — علّم الإجابة الصحيحة بـ ✅:

<pre>ما عاصمة مصر؟
القاهرة ✅
الإسكندرية
الجيزة
أسوان</pre>

أو بحروف وسطر إجابة وشرح اختياري بيظهر بعد ما الطالب يجاوب:

<pre>أي كوكب يُلقَّب بالكوكب الأحمر؟
أ) الزهرة
ب) المريخ
ج) المشتري
د) زحل
الإجابة: ب
شرح: لونه الأحمر بسبب أكسيد الحديد على سطحه.</pre>

عايز أسئلة كتير مرة واحدة؟ حط بين كل سؤال والتاني سطر فيه <code>---</code>، أو ابعت ملف <code>.txt</code> فيه الأسئلة بنفس الصيغة.

حدود Telegram: السؤال 300 حرف، الاختيار 100 حرف، من اختيارين لـ 10 اختيارات، والشرح 200 حرف.

جرّب بنفسك: ابعت أي سؤال دلوقتي 👇"""

HELP_TEXT = """<b>إزاي تستخدم البوت؟</b>

1️⃣ ابعت سؤال واختياراته في رسالة واحدة وعلّم الصح بـ ✅ (أو اكتب سطر «الإجابة: ب»).
2️⃣ البوت يبعتلك استطلاع الاختبار جاهز هنا، حوّله (Forward) لأي جروب أو قناة.
3️⃣ أو خلّي البوت ينشر بنفسه مباشرة: ضيفه أدمن في القناة/الجروب وبعدين ابعت <code>/sendto @username</code> — بعدها كل أسئلتك هتتنشر هناك على طول. وللرجوع للنشر هنا: <code>/sendto here</code>

<b>الأوامر:</b>
/example — مثال جاهز تشوف شكله
/settings — التصويت المجهول ولخبطة الاختيارات ووجهة النشر
/sendto — تحديد قناة/جروب النشر المباشر
/myid — الآي دي بتاعك
/help — الشرح ده

<b>ملحوظة للجروبات:</b> لو ضفت البوت في جروب وخليته أدمن، الأدمنز يقدروا يبعتوا السؤال في الجروب نفسه فيتحول لاستطلاع اختبار في مكانه."""


# ---------------------------------------------------------------- مساعدات
def full_name(record: dict) -> str:
    name = " ".join(p for p in [record.get("first_name"), record.get("last_name")] if p)
    return name or "بدون اسم"


def user_link(record: dict) -> str:
    """رابط يفتح حساب العضو حتى لو معندوش يوزرنيم."""
    return f'<a href="tg://user?id={record["user_id"]}">{html.escape(full_name(record))}</a>'


def username_text(record: dict) -> str:
    return f"@{record['username']}" if record.get("username") else "من غير يوزرنيم"


def fmt_date(ts: int | None) -> str:
    if not ts:
        return "—"
    return datetime.fromtimestamp(ts, TZ).strftime("%Y-%m-%d %I:%M %p")


def is_owner(user_id: int) -> bool:
    return OWNER_ID is not None and user_id == OWNER_ID


def is_admin(user_id: int) -> bool:
    return db.is_admin(user_id, OWNER_ID)


async def ensure_user(update: Update, context: ContextTypes.DEFAULT_TYPE,
                      notify: bool = True) -> dict | None:
    """يسجّل المستخدم، ويبعت إشعار لو جديد. يرجع None لو محظور."""
    user: User | None = update.effective_user
    if user is None or user.is_bot:
        return None
    record, is_new = db.register_user(user.id, user.username, user.first_name, user.last_name)
    if is_new and notify and NOTIFY_NEW_USERS:
        await notify_new_user(context, record)
    if record["banned"] and not is_admin(user.id):
        return None
    return record


async def notify_new_user(context: ContextTypes.DEFAULT_TYPE, record: dict) -> None:
    recipients = set()
    if OWNER_ID is not None:
        recipients.add(OWNER_ID)
    recipients.update(a["user_id"] for a in db.list_admins())
    recipients.discard(record["user_id"])
    if not recipients:
        return
    text = (
        "🆕 <b>عضو جديد دخل البوت</b>\n\n"
        f"👤 الاسم: {user_link(record)}\n"
        f"🔗 الحساب: {html.escape(username_text(record))}\n"
        f"🆔 الآي دي: <code>{record['user_id']}</code>\n"
        f"🕐 الوقت: {fmt_date(record['first_seen'])}"
    )
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("🚫 حظر", callback_data=f"adm:ban:{record['user_id']}"),
        InlineKeyboardButton("⭐ ترقية لأدمن", callback_data=f"adm:promote:{record['user_id']}"),
    ]])
    for chat_id in recipients:
        try:
            await context.bot.send_message(
                chat_id, text, parse_mode=ParseMode.HTML, reply_markup=keyboard
            )
        except TelegramError as exc:
            logger.warning("new-user notify to %s failed: %s", chat_id, exc)


# ---------------------------------------------------------------- إرسال الأسئلة
async def _send_one_quiz(bot, chat_id, quiz: Quiz, anonymous: bool) -> None:
    kwargs = dict(
        chat_id=chat_id,
        question=quiz.question,
        options=quiz.options,
        type=Poll.QUIZ,
        correct_option_id=quiz.correct_index,
        is_anonymous=anonymous,
    )
    if quiz.explanation:
        kwargs["explanation"] = quiz.explanation
    try:
        await bot.send_poll(**kwargs)
    except RetryAfter as exc:
        await asyncio.sleep(exc.retry_after + 1)
        await bot.send_poll(**kwargs)
    except BadRequest:
        if not anonymous:
            kwargs["is_anonymous"] = True
            await bot.send_poll(**kwargs)
        else:
            raise


async def publish_quizzes(update: Update, context: ContextTypes.DEFAULT_TYPE,
                          quizzes: list[Quiz]) -> None:
    user = update.effective_user
    chat = update.effective_chat
    settings = db.get_settings(user.id, DEFAULT_SETTINGS) if user else dict(DEFAULT_SETTINGS)

    if chat and chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
        destination, destination_title = chat.id, None
    elif settings.get("target"):
        destination = settings["target"]
        destination_title = settings.get("target_title") or str(destination)
    else:
        destination, destination_title = chat.id, None

    sent, failures = 0, []
    for i, quiz in enumerate(quizzes):
        to_send = shuffled(quiz) if settings.get("shuffle") else quiz
        try:
            await _send_one_quiz(context.bot, destination, to_send,
                                 anonymous=bool(settings.get("anonymous", True)))
            sent += 1
        except TelegramError as exc:
            logger.warning("send_poll failed: %s", exc)
            failures.append(f"«{quiz.question[:40]}…»: {exc.message}")
        if i < len(quizzes) - 1:
            await asyncio.sleep(0.4)

    if user and sent:
        db.add_quizzes(user.id, sent)

    if destination_title:
        if sent:
            await update.effective_message.reply_text(
                f"✅ اتنشر {sent} سؤال في «{destination_title}»."
                + (f"\n⚠️ وفشل {len(failures)}:\n" + "\n".join(failures) if failures else "")
            )
        else:
            await update.effective_message.reply_text(
                "❌ ما قدرتش أنشر في «" + destination_title + "». "
                "اتأكد إن البوت أدمن هناك وله صلاحية النشر.\n" + "\n".join(failures)
            )
    elif failures:
        await update.effective_message.reply_text(
            f"⚠️ اتبعت {sent} سؤال، وفشل {len(failures)}:\n" + "\n".join(failures)
        )


async def handle_question_text(update: Update, context: ContextTypes.DEFAULT_TYPE,
                               text: str) -> None:
    result = parse_questions(text)
    if result.quizzes:
        await publish_quizzes(update, context, result.quizzes)
    notes = result.errors + result.warnings
    if notes:
        prefix = "⚠️ في حاجات محتاجة تتصلح:\n" if result.errors else "ملحوظة:\n"
        await update.effective_message.reply_text(
            prefix + "\n".join(f"• {n}" for n in notes)
            + ("\n\nمثال للصيغة الصح: /example" if result.errors and not result.quizzes else "")
        )


# ---------------------------------------------------------------- أوامر المستخدم
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    record = await ensure_user(update, context)
    if record is None:
        await update.effective_message.reply_text("🚫 حسابك محظور من استخدام البوت.")
        return
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🎯 جرّب مثال جاهز", callback_data="example")],
        [InlineKeyboardButton("⚙️ الإعدادات", callback_data="settings")],
    ])
    await update.effective_message.reply_text(
        WELCOME, parse_mode=ParseMode.HTML, reply_markup=keyboard
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await ensure_user(update, context) is None:
        return
    await update.effective_message.reply_text(HELP_TEXT, parse_mode=ParseMode.HTML)


async def cmd_myid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    await ensure_user(update, context)
    await update.effective_message.reply_text(
        f"🆔 الآي دي بتاعك: <code>{user.id}</code>"
        + (f"\n🔗 اليوزرنيم: @{user.username}" if user.username else "\n🔗 معندكش يوزرنيم"),
        parse_mode=ParseMode.HTML,
    )


async def cmd_example(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await ensure_user(update, context) is None:
        return
    await update.effective_message.reply_text(
        "ده مثال لرسالة فيها سؤالين، وهحوّلهم لاستطلاعات اختبار دلوقتي:\n\n"
        f"<pre>{EXAMPLE_TEXT}</pre>",
        parse_mode=ParseMode.HTML,
    )
    await handle_question_text(update, context, EXAMPLE_TEXT)


def _settings_keyboard(settings: dict) -> InlineKeyboardMarkup:
    anon = "مجهول 🙈" if settings["anonymous"] else "بأسماء الطلبة 👀"
    shuf = "شغالة 🔀" if settings["shuffle"] else "مقفولة"
    target = settings.get("target_title") or "هنا في المحادثة دي"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"التصويت: {anon}", callback_data="toggle_anonymous")],
        [InlineKeyboardButton(f"لخبطة الاختيارات: {shuf}", callback_data="toggle_shuffle")],
        [InlineKeyboardButton(f"النشر في: {target}", callback_data="target_info")],
    ])


def _settings_text() -> str:
    return (
        "⚙️ <b>إعداداتك</b>\n\n"
        "• <b>التصويت المجهول:</b> الطلبة يجاوبوا من غير ما يبان مين اختار إيه. "
        "اقفله لو عايز تشوف مين جاوب صح ومين غلط (بيشتغل في الجروبات).\n"
        "• <b>لخبطة الاختيارات:</b> ترتيب الاختيارات يتغير كل مرة، مفيدة لو الإجابة الصحيحة دايمًا أول اختيار في أسئلتك. "
        "خلي بالك لو عندك اختيار زي «كل ما سبق».\n"
        "• <b>وجهة النشر:</b> غيّرها بـ <code>/sendto @username</code> بعد ما تضيف البوت أدمن في القناة/الجروب، "
        "أو <code>/sendto here</code> للنشر هنا."
    )


async def cmd_settings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await ensure_user(update, context) is None:
        return
    settings = db.get_settings(update.effective_user.id, DEFAULT_SETTINGS)
    await update.effective_message.reply_text(
        _settings_text(), parse_mode=ParseMode.HTML,
        reply_markup=_settings_keyboard(settings),
    )


async def cmd_sendto(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await ensure_user(update, context) is None:
        return
    user_id = update.effective_user.id
    settings = db.get_settings(user_id, DEFAULT_SETTINGS)
    arg = " ".join(context.args).strip() if context.args else ""

    if not arg:
        current = settings.get("target_title") or "هنا في المحادثة دي"
        await update.effective_message.reply_text(
            f"وجهة النشر الحالية: <b>{html.escape(str(current))}</b>\n\n"
            "عشان الأسئلة تتنشر مباشرة في قناة أو جروب:\n"
            "1) ضيف البوت أدمن هناك (بصلاحية نشر الرسائل).\n"
            "2) ابعت هنا: <code>/sendto @username</code>\n\n"
            "وللرجوع للنشر هنا: <code>/sendto here</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    if arg.lower() in ("here", "هنا", "off", "إلغاء"):
        settings["target"] = None
        settings["target_title"] = None
        db.save_settings(user_id, settings)
        await update.effective_message.reply_text(
            "تمام ✅ الأسئلة هتتبعت هنا في المحادثة دي، وتقدر تحوّلها لأي مكان."
        )
        return

    target_ref = arg if arg.startswith("@") or arg.lstrip("-").isdigit() else f"@{arg}"
    try:
        chat = await context.bot.get_chat(target_ref)
        me = await context.bot.get_me()
        member = await context.bot.get_chat_member(chat.id, me.id)
    except TelegramError as exc:
        await update.effective_message.reply_text(
            f"❌ ما لقيتش «{arg}» أو البوت مش عضو هناك ({exc.message}).\n"
            "اتأكد من اليوزرنيم، وضيف البوت أدمن في القناة/الجروب الأول."
        )
        return

    if member.status not in ("administrator", "creator"):
        await update.effective_message.reply_text(
            f"❌ البوت مش أدمن في «{chat.title}». خلّيه أدمن بصلاحية نشر الرسائل وبعدين جرّب تاني."
        )
        return
    if chat.type == ChatType.CHANNEL and not getattr(member, "can_post_messages", False):
        await update.effective_message.reply_text(
            f"❌ البوت أدمن في «{chat.title}» بس من غير صلاحية نشر الرسائل. فعّلها من إعدادات الأدمنز."
        )
        return

    settings["target"] = chat.id
    settings["target_title"] = chat.title or target_ref
    db.save_settings(user_id, settings)
    await update.effective_message.reply_text(
        f"تمام ✅ من دلوقتي كل أسئلتك هتتنشر مباشرة في «{settings['target_title']}».\n"
        "للإلغاء: /sendto here"
    )


# ---------------------------------------------------------------- لوحة الأدمن
def _admin_home_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 الإحصائيات", callback_data="adm:stats")],
        [InlineKeyboardButton("👥 الأعضاء", callback_data="adm:users:0"),
         InlineKeyboardButton("🚫 المحظورين", callback_data="adm:banned:0")],
        [InlineKeyboardButton("⭐ الأدمنز", callback_data="adm:admins")],
    ])


def _stats_text() -> str:
    now = datetime.now(TZ)
    today_start = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    week_ago = int((now - timedelta(days=7)).timestamp())
    s = db.stats(new_since=today_start, active_since=week_ago)
    admins_count = len(db.list_admins()) + (1 if OWNER_ID is not None else 0)
    return (
        "📊 <b>إحصائيات البوت</b>\n\n"
        f"👥 إجمالي الأعضاء: <b>{s['total']}</b>\n"
        f"🆕 دخلوا النهاردة: <b>{s['new_count']}</b>\n"
        f"🟢 نشطين آخر 7 أيام: <b>{s['active_count']}</b>\n"
        f"🚫 محظورين: <b>{s['banned_count']}</b>\n"
        f"⭐ الأدمنز: <b>{admins_count}</b>\n"
        f"🎯 أسئلة اتعملت بالبوت: <b>{s['quizzes_total']}</b>"
    )


def _users_page(banned: bool, page: int) -> tuple[str, InlineKeyboardMarkup]:
    total = db.count_users(banned=banned)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(max(page, 0), pages - 1)
    users = db.list_users(limit=PAGE_SIZE, offset=page * PAGE_SIZE, banned=banned)
    title = "🚫 <b>المحظورين</b>" if banned else "👥 <b>الأعضاء</b>"
    lines = [f"{title} — الإجمالي {total} (صفحة {page + 1} من {pages})", ""]
    buttons = []
    for i, record in enumerate(users, start=page * PAGE_SIZE + 1):
        lines.append(
            f"{i}. {user_link(record)} — {html.escape(username_text(record))} — "
            f"<code>{record['user_id']}</code>"
        )
        buttons.append([InlineKeyboardButton(
            f"{i}. {full_name(record)}",
            callback_data=f"adm:user:{record['user_id']}",
        )])
    if not users:
        lines.append("مفيش حد هنا لسه.")
    nav = []
    kind = "banned" if banned else "users"
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ اللي قبلها", callback_data=f"adm:{kind}:{page - 1}"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton("اللي بعدها ➡️", callback_data=f"adm:{kind}:{page + 1}"))
    if nav:
        buttons.append(nav)
    buttons.append([InlineKeyboardButton("🏠 لوحة الأدمن", callback_data="adm:home")])
    return "\n".join(lines), InlineKeyboardMarkup(buttons)


def _user_card(record: dict, viewer_id: int) -> tuple[str, InlineKeyboardMarkup]:
    uid = record["user_id"]
    role = "المالك 👑" if is_owner(uid) else ("أدمن ⭐" if is_admin(uid) else "عضو")
    text = (
        f"👤 <b>{html.escape(full_name(record))}</b>\n\n"
        f"🔗 الحساب: {user_link(record)} — {html.escape(username_text(record))}\n"
        f"🆔 الآي دي: <code>{uid}</code>\n"
        f"🎖️ الصلاحية: {role}\n"
        f"🚫 الحالة: {'محظور' if record['banned'] else 'مش محظور'}\n"
        f"📅 أول دخول: {fmt_date(record['first_seen'])}\n"
        f"🕐 آخر نشاط: {fmt_date(record['last_seen'])}\n"
        f"🎯 أسئلة عملها: {record['quizzes_count']}"
    )
    buttons = []
    if not is_owner(uid):
        if record["banned"]:
            buttons.append([InlineKeyboardButton("✅ فك الحظر", callback_data=f"adm:unban:{uid}")])
        else:
            buttons.append([InlineKeyboardButton("🚫 حظر", callback_data=f"adm:ban:{uid}")])
        if is_owner(viewer_id):
            if is_admin(uid):
                buttons.append([InlineKeyboardButton(
                    "⬇️ إزالة من الأدمنز", callback_data=f"adm:demote:{uid}")])
            else:
                buttons.append([InlineKeyboardButton(
                    "⭐ ترقية لأدمن", callback_data=f"adm:promote:{uid}")])
    buttons.append([InlineKeyboardButton("👥 الأعضاء", callback_data="adm:users:0"),
                    InlineKeyboardButton("🏠 لوحة الأدمن", callback_data="adm:home")])
    return text, InlineKeyboardMarkup(buttons)


def _admins_text(viewer_id: int) -> tuple[str, InlineKeyboardMarkup]:
    lines = ["⭐ <b>الأدمنز</b>", ""]
    if OWNER_ID is not None:
        owner = db.get_user(OWNER_ID)
        if owner:
            lines.append(f"👑 {user_link(owner)} — {html.escape(username_text(owner))} — "
                         f"<code>{OWNER_ID}</code> (المالك)")
        else:
            lines.append(f"👑 المالك — <code>{OWNER_ID}</code>")
    buttons = []
    for admin in db.list_admins():
        name = full_name(admin) if admin.get("first_name") else "لسه ما دخلش البوت"
        lines.append(
            f"⭐ {html.escape(name)} — {html.escape(username_text(admin))} — "
            f"<code>{admin['user_id']}</code>"
        )
        if is_owner(viewer_id):
            buttons.append([InlineKeyboardButton(
                f"⬇️ إزالة {name}", callback_data=f"adm:demote:{admin['user_id']}")])
    if is_owner(viewer_id):
        buttons.append([InlineKeyboardButton("➕ إضافة أدمن بالآي دي", callback_data="adm:addadmin")])
        lines += ["", "لإضافة أدمن: اضغط الزرار وابعت الآي دي بتاعه، "
                      "أو ابعت <code>/addadmin 123456789</code>، أو رقّيه من بطاقته في قائمة الأعضاء."]
    buttons.append([InlineKeyboardButton("🏠 لوحة الأدمن", callback_data="adm:home")])
    return "\n".join(lines), InlineKeyboardMarkup(buttons)


async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    await ensure_user(update, context)
    if OWNER_ID is None:
        await update.effective_message.reply_text(
            "⚠️ لوحة الأدمن مقفولة لأن متغير OWNER_ID مش مضاف في Railway.\n"
            f"الآي دي بتاعك <code>{user_id}</code> — ضيفه قيمة لمتغير OWNER_ID "
            "وهتتفتح اللوحة على طول.",
            parse_mode=ParseMode.HTML,
        )
        return
    if not is_admin(user_id):
        await update.effective_message.reply_text("اللوحة دي للأدمنز بس.")
        return
    await update.effective_message.reply_text(
        "🛠️ <b>لوحة الأدمن</b>\n\n" + _stats_text(),
        parse_mode=ParseMode.HTML, reply_markup=_admin_home_keyboard(),
    )


def _resolve_target(arg: str) -> int | None:
    """يحوّل مدخل (آي دي أو @يوزرنيم لعضو معروف) لآي دي رقمي."""
    arg = arg.strip()
    if arg.isdigit():
        return int(arg)
    if arg.startswith("@"):
        record = db.find_user_by_username(arg)
        return record["user_id"] if record else None
    return None


async def _admin_action(update: Update, context: ContextTypes.DEFAULT_TYPE,
                        action: str, target_id: int) -> str:
    """ينفّذ حظر/فك/ترقية/إزالة ويرجع رسالة النتيجة."""
    actor_id = update.effective_user.id
    if action in ("promote", "demote") and not is_owner(actor_id):
        return "إضافة الأدمنز وإزالتهم للمالك بس."
    if is_owner(target_id):
        return "المالك ما يتحظرش وما يتشالش من الأدمنز."
    if action == "ban":
        if is_admin(target_id) and not is_owner(actor_id):
            return "الأدمن ما يحظرش أدمن تاني، دي للمالك."
        db.set_banned(target_id, True)
        return f"🚫 اتحظر العضو <code>{target_id}</code> ومش هيقدر يستخدم البوت."
    if action == "unban":
        if db.set_banned(target_id, False):
            return f"✅ اتفك حظر العضو <code>{target_id}</code>."
        return "العضو ده مش موجود في قاعدة البيانات."
    if action == "promote":
        if db.add_admin(target_id, actor_id):
            try:
                await context.bot.send_message(
                    target_id, "⭐ مبروك، بقيت أدمن في البوت. افتح لوحة الأدمن بـ /admin"
                )
            except TelegramError:
                pass
            return f"⭐ بقى أدمن: <code>{target_id}</code>"
        return "هو أدمن أصلًا."
    if action == "demote":
        if db.remove_admin(target_id):
            return f"⬇️ اتشال من الأدمنز: <code>{target_id}</code>"
        return "هو مش أدمن أصلًا."
    return "أمر مش معروف."


async def _cmd_admin_target(update: Update, context: ContextTypes.DEFAULT_TYPE,
                            action: str, usage: str) -> None:
    await ensure_user(update, context)
    if not is_admin(update.effective_user.id):
        await update.effective_message.reply_text("الأمر ده للأدمنز بس.")
        return
    if not context.args:
        await update.effective_message.reply_text(usage, parse_mode=ParseMode.HTML)
        return
    target_id = _resolve_target(context.args[0])
    if target_id is None:
        await update.effective_message.reply_text(
            "مش لاقي العضو ده. ابعت الآي دي الرقمي، أو @اليوزرنيم لو هو دخل البوت قبل كده."
        )
        return
    result = await _admin_action(update, context, action, target_id)
    await update.effective_message.reply_text(result, parse_mode=ParseMode.HTML)


async def cmd_addadmin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _cmd_admin_target(update, context, "promote",
                            "الاستخدام: <code>/addadmin 123456789</code>")


async def cmd_removeadmin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _cmd_admin_target(update, context, "demote",
                            "الاستخدام: <code>/removeadmin 123456789</code>")


async def cmd_ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _cmd_admin_target(update, context, "ban",
                            "الاستخدام: <code>/ban 123456789</code>")


async def cmd_unban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _cmd_admin_target(update, context, "unban",
                            "الاستخدام: <code>/unban 123456789</code>")


# ---------------------------------------------------------------- الأزرار
async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    user_id = query.from_user.id
    data = query.data or ""

    if data.startswith("adm:"):
        if not is_admin(user_id):
            await query.answer("اللوحة دي للأدمنز بس.", show_alert=True)
            return
        await query.answer()
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else "home"
        arg = parts[2] if len(parts) > 2 else None

        if action in ("ban", "unban", "promote", "demote") and arg and arg.isdigit():
            result = await _admin_action(update, context, action, int(arg))
            record = db.get_user(int(arg))
            if record and query.message and "لوحة الأدمن" not in (query.message.text or ""):
                # جاي من بطاقة عضو أو إشعار عضو جديد: حدّث البطاقة في مكانها
                try:
                    text, keyboard = _user_card(record, user_id)
                    await query.edit_message_text(
                        text + f"\n\n{result}", parse_mode=ParseMode.HTML,
                        reply_markup=keyboard,
                    )
                    return
                except BadRequest:
                    pass
            await query.message.reply_text(result, parse_mode=ParseMode.HTML)
            return

        if action == "addadmin":
            if not is_owner(user_id):
                await query.message.reply_text("إضافة الأدمنز للمالك بس.")
                return
            context.user_data["awaiting_admin_id"] = True
            await query.message.reply_text(
                "ابعت الآي دي الرقمي للشخص اللي عايز تخليه أدمن، "
                "أو @اليوزرنيم بتاعه لو دخل البوت قبل كده.\n"
                "هو يقدر يعرف الآي دي بتاعه بـ /myid من البوت."
            )
            return

        # تنقّل اللوحة: تعديل نفس الرسالة
        if action == "stats":
            text, keyboard = _stats_text(), _admin_home_keyboard()
        elif action == "users":
            text, keyboard = _users_page(False, int(arg or 0))
        elif action == "banned":
            text, keyboard = _users_page(True, int(arg or 0))
        elif action == "admins":
            text, keyboard = _admins_text(user_id)
        elif action == "user" and arg and arg.isdigit():
            record = db.get_user(int(arg))
            if record is None:
                await query.message.reply_text("العضو ده مش موجود في قاعدة البيانات.")
                return
            text, keyboard = _user_card(record, user_id)
        else:  # home
            text = "🛠️ <b>لوحة الأدمن</b>\n\n" + _stats_text()
            keyboard = _admin_home_keyboard()
        try:
            await query.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
        except BadRequest:
            await query.message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
        return

    await query.answer()
    if await ensure_user(update, context) is None:
        return
    settings = db.get_settings(user_id, DEFAULT_SETTINGS)

    if data == "example":
        await query.message.reply_text(
            f"مثال لرسالة فيها سؤالين:\n\n<pre>{EXAMPLE_TEXT}</pre>",
            parse_mode=ParseMode.HTML,
        )
        fake_update = Update(update.update_id, message=query.message)
        await handle_question_text(fake_update, context, EXAMPLE_TEXT)
    elif data == "settings":
        await query.message.reply_text(
            _settings_text(), parse_mode=ParseMode.HTML,
            reply_markup=_settings_keyboard(settings),
        )
    elif data in ("toggle_anonymous", "toggle_shuffle"):
        key = "anonymous" if data == "toggle_anonymous" else "shuffle"
        settings[key] = not settings[key]
        db.save_settings(user_id, settings)
        await query.edit_message_reply_markup(reply_markup=_settings_keyboard(settings))
    elif data == "target_info":
        await query.message.reply_text(
            "غيّر وجهة النشر بـ /sendto @username بعد ما تضيف البوت أدمن هناك، "
            "أو /sendto here للنشر هنا."
        )


# ---------------------------------------------------------------- الرسائل
async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat

    if chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
        try:
            member = await context.bot.get_chat_member(chat.id, update.effective_user.id)
        except TelegramError:
            return
        if member.status not in ("administrator", "creator"):
            return
        if "\n" not in message.text:
            return
        if await ensure_user(update, context, notify=False) is None:
            return
        await handle_question_text(update, context, message.text)
        return

    if await ensure_user(update, context) is None:
        return

    # المالك بيضيف أدمن من اللوحة وبعت الآي دي
    if context.user_data.pop("awaiting_admin_id", False) and is_owner(update.effective_user.id):
        target_id = _resolve_target(message.text)
        if target_id is None:
            await message.reply_text(
                "مش لاقي الشخص ده. ابعت الآي دي الرقمي، أو @اليوزرنيم لو دخل البوت قبل كده. "
                "جرّب تاني من /admin"
            )
            return
        result = await _admin_action(update, context, "promote", target_id)
        await message.reply_text(result, parse_mode=ParseMode.HTML)
        return

    await handle_question_text(update, context, message.text)


async def on_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await ensure_user(update, context) is None:
        return
    document = update.effective_message.document
    name = (document.file_name or "").lower()
    if not (name.endswith(".txt") or document.mime_type == "text/plain"):
        await update.effective_message.reply_text(
            "ابعت الأسئلة كنص في رسالة، أو ملف .txt فيه الأسئلة مفصولة بسطر ---"
        )
        return
    if document.file_size and document.file_size > 1_000_000:
        await update.effective_message.reply_text("الملف كبير أوي (أكتر من 1 ميجا). قسّمه على مرتين.")
        return
    tg_file = await document.get_file()
    raw = await tg_file.download_as_bytearray()
    try:
        text = bytes(raw).decode("utf-8-sig")
    except UnicodeDecodeError:
        await update.effective_message.reply_text("ما قدرتش أقرأ الملف. احفظه بترميز UTF-8 وجرّب تاني.")
        return
    await handle_question_text(update, context, text)


async def post_init(app: Application) -> None:
    await app.bot.set_my_commands([
        BotCommand("start", "ابدأ واعرف الصيغة"),
        BotCommand("example", "مثال جاهز"),
        BotCommand("settings", "الإعدادات"),
        BotCommand("sendto", "النشر المباشر في قناة/جروب"),
        BotCommand("myid", "الآي دي بتاعك"),
        BotCommand("admin", "لوحة الأدمن"),
        BotCommand("help", "الشرح"),
    ])
    if OWNER_ID is None:
        logger.warning("OWNER_ID مش مضاف: لوحة الأدمن مقفولة لحد ما يتضاف في المتغيرات")


def main() -> None:
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN مش موجود. حط توكن البوت من BotFather في متغيرات البيئة.")
    app = ApplicationBuilder().token(BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("myid", cmd_myid))
    app.add_handler(CommandHandler("example", cmd_example))
    app.add_handler(CommandHandler("settings", cmd_settings))
    app.add_handler(CommandHandler("sendto", cmd_sendto))
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CommandHandler("addadmin", cmd_addadmin))
    app.add_handler(CommandHandler("removeadmin", cmd_removeadmin))
    app.add_handler(CommandHandler("ban", cmd_ban))
    app.add_handler(CommandHandler("unban", cmd_unban))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.Document.ALL, on_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    logger.info("Quiz Poll Bot started (owner_id=%s)", OWNER_ID)
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
