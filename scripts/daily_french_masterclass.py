#!/usr/bin/env python3
"""
Cloud Masterclass Runner (GitHub Actions / Linux / macOS)
- Dispatches 10 Assimil lessons daily hour-by-hour from 7:00 AM to 4:00 PM.
- Supports Curriculum Book Queue:
    1. Assimil : New French with Ease (Lessons 1-113, A0-A2)
    2. Assimil : Using French (Perfectionnement / Advanced B2-C1, Lessons 1-70)
- Evening Accountability Check-in at 9:00 PM.
- Works 100% free with 0 AI model usage, using pre-compiled curriculum & local/cached audio.
"""

import json
import os
import sys
import re
import time
import subprocess
import unicodedata
from datetime import datetime, timezone, timedelta
try:
    import pytz
except ImportError:
    pytz = None

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "9050585287:AAE4z5C06wR5CBvfacHOuooeHhLJpybiLrk")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "8037176264")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACKER_PATH = os.path.join(BASE_DIR, "french_curriculum_tracker.json")

# Book 1: New French with Ease
CATALOG_PATH = os.path.join(BASE_DIR, "assimil_audio_catalog.json")
ASSIMIL_DB_PATH = os.path.join(BASE_DIR, "assimil_lessons_db.json")
AUDIO_DIR = os.path.join(BASE_DIR, "audio")
PDF_PATH = os.path.join(BASE_DIR, "assimil_book.pdf")

# Book 2: Using French (Advanced)
CATALOG_ADVANCE_PATH = os.path.join(BASE_DIR, "assimil_advance_audio_catalog.json")
ASSIMIL_ADVANCE_DB_PATH = os.path.join(BASE_DIR, "assimil_advance_lessons_db.json")
AUDIO_ADVANCE_DIR = os.path.join(BASE_DIR, "audio_advance")
PDF_ADVANCE_PATH = os.path.join(BASE_DIR, "using_french_book.pdf")

PHRASAL_DB_PATH = os.path.join(BASE_DIR, "phrasal_cards_db.json")

def safe_html(text):
    if not text:
        return ""
    text = text.replace("-->", "→").replace("->", "→").replace("<--", "←").replace("<-", "←")
    text = re.sub(r'&(?!(?:amp|lt|gt|quot);)', '&amp;', text)
    tokens = []
    def protect(m):
        tokens.append(m.group(0))
        return f"___TAG_{len(tokens)-1}___"
    
    text = re.sub(r'<\/?(?:b|i|u|s|code|pre|a(?:\s+href=\"[^\"]*\")?)\b[^>]*>', protect, text)
    text = text.replace('<', '&lt;').replace('>', '&gt;')
    for i, t in enumerate(tokens):
        text = text.replace(f"___TAG_{i}___", t)
    return text

def load_tracker():
    if os.path.exists(TRACKER_PATH):
        try:
            with open(TRACKER_PATH, "r", encoding="utf-8") as f:
                tr = json.load(f)
                if "active_book" not in tr:
                    tr["active_book"] = "new_french_with_ease"
                if "queue" not in tr:
                    tr["queue"] = [
                        {
                            "id": "new_french_with_ease",
                            "title": "Assimil : New French with Ease",
                            "level": "A0-A2",
                            "total_lessons": 113,
                            "completed": False,
                            "lesson_index": tr.get("assimil_lesson_index", 0)
                        },
                        {
                            "id": "using_french",
                            "title": "Assimil : Using French (Perfectionnement / Advanced)",
                            "level": "B2-C1",
                            "total_lessons": 70,
                            "completed": False,
                            "lesson_index": tr.get("using_french_lesson_index", 0)
                        }
                    ]
                return tr
        except Exception:
            pass
    return {
        "active_book": "new_french_with_ease",
        "current_level": "A0",
        "max_allowed_level": "A2",
        "level_locked_until_user_approval": True,
        "assimil_lesson_index": 0,
        "using_french_lesson_index": 0,
        "phrasal_card_index": 0,
        "queue": [
            {
                "id": "new_french_with_ease",
                "title": "Assimil : New French with Ease",
                "level": "A0-A2",
                "total_lessons": 113,
                "completed": False,
                "lesson_index": 0
            },
            {
                "id": "using_french",
                "title": "Assimil : Using French (Perfectionnement / Advanced)",
                "level": "B2-C1",
                "total_lessons": 70,
                "completed": False,
                "lesson_index": 0
            }
        ],
        "review_status": {
            "pending_confirmation": False,
            "chat_cards_reviewed": True,
            "anki_cards_completed": 0
        }
    }

def save_tracker(tracker):
    with open(TRACKER_PATH, "w", encoding="utf-8") as f:
        json.dump(tracker, f, indent=2, ensure_ascii=False)

def load_audio_catalog():
    if os.path.exists(CATALOG_PATH):
        try:
            with open(CATALOG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def save_audio_catalog(cat):
    with open(CATALOG_PATH, "w", encoding="utf-8") as f:
        json.dump(cat, f, indent=2, ensure_ascii=False)

def load_audio_advance_catalog():
    if os.path.exists(CATALOG_ADVANCE_PATH):
        try:
            with open(CATALOG_ADVANCE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def save_audio_advance_catalog(cat):
    with open(CATALOG_ADVANCE_PATH, "w", encoding="utf-8") as f:
        json.dump(cat, f, indent=2, ensure_ascii=False)

def load_assimil_db():
    if os.path.exists(ASSIMIL_DB_PATH):
        try:
            with open(ASSIMIL_DB_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []

def load_assimil_advance_db():
    if os.path.exists(ASSIMIL_ADVANCE_DB_PATH):
        try:
            with open(ASSIMIL_ADVANCE_DB_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []

def load_phrasal_db():
    if os.path.exists(PHRASAL_DB_PATH):
        try:
            with open(PHRASAL_DB_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []

def get_assimil_lesson(lesson_num):
    db = load_assimil_db()
    for item in db:
        if item.get("num") == lesson_num:
            return item
    
    # Dynamic extraction from PDF fallback
    try:
        import pypdf
        if os.path.exists(PDF_PATH):
            reader = pypdf.PdfReader(PDF_PATH)
            toc_text = ""
            for p in range(2, 6):
                toc_text += reader.pages[p].extract_text() + "\n"

            toc_lessons = {}
            for line in toc_text.split("\n"):
                m = re.search(r'^(.*?)\s+(\d+)\s+(\d+)$', line.strip())
                if m:
                    toc_lessons[int(m.group(2))] = (m.group(1).strip(), int(m.group(3)) + 12)

            if lesson_num in toc_lessons:
                title, pdf_start = toc_lessons[lesson_num]
                pdf_end = toc_lessons[lesson_num + 1][1] - 1 if (lesson_num + 1) in toc_lessons else pdf_start + 3

                left_pages = [reader.pages[p].extract_text() for p in range(pdf_start, pdf_end + 1) if p % 2 == 1]
                right_pages = [reader.pages[p].extract_text() for p in range(pdf_start, pdf_end + 1) if p % 2 == 0]

                fr_full = "\n".join(left_pages)
                en_full = "\n".join(right_pages)

                fr_lines = re.findall(r'(\d+)\s*[-–]\s*(.*?)(?=\n\s*\d+\s*[-–]|\n\s*PRONONCIATION|\n\s*NOTES|\n\s*EXERCICES|\Z)', fr_full, re.DOTALL)
                en_lines = re.findall(r'(\d+)\s*[-–]\s*(.*?)(?=\n\s*\d+\s*[-–]|\n\s*NOTES|\n\s*EXERCISES|\Z)', en_full, re.DOTALL)
                en_dict = {int(num_str): text.strip().replace('\n', ' ') for num_str, text in en_lines}

                dialogue = []
                for num_str, text in fr_lines:
                    n = int(num_str)
                    dialogue.append([f"{n} - {text.strip().replace(chr(10), ' ')}", en_dict.get(n, "")])

                pron = []
                m_p = re.search(r'PRONONCIATION\s*(.*?)(?=\n\s*NOTES|\n\s*EXERCICES|\Z)', fr_full, re.DOTALL)
                if m_p:
                    for l in m_p.group(1).strip().split('\n'):
                        l = l.strip()
                        if l and not l.isdigit():
                            pron.append(l)

                notes = []
                m_n = re.findall(r'(\(\d+\)|\(\*\)|\*)\s*(.*?)(?=\n\s*(?:\(\d+\)|\(\*\)|\*)|EXERCICES|EXERCISES|\Z)', fr_full + '\n' + en_full, re.DOTALL)
                for n_id, n_txt in m_n:
                    clean_n = n_txt.strip().replace('\n', ' ')
                    if len(clean_n) > 20:
                        notes.append(f"{n_id} {clean_n}")

                exercises = []
                m_e = re.search(r'EXERCICES\s*(.*?)(?=\n\s*EXERCICE\s*[-–]|\n\s*Notes personnelles|\n\s*Fill in|\Z)', fr_full, re.DOTALL)
                if m_e:
                    for ex in re.findall(r'(\d+\.\s*.*?)(?=\s*\d+\.|\Z)', m_e.group(1).strip(), re.DOTALL):
                        exercises.append(ex.strip().replace('\n', ' '))

                les_data = {
                    "num": lesson_num,
                    "french_title": f"Leçon {lesson_num} : {title}",
                    "english_title": f"Lesson {lesson_num} : {title}",
                    "dialogue": dialogue,
                    "pronunciation": pron,
                    "notes": notes,
                    "exercises": exercises
                }

                db.append(les_data)
                with open(ASSIMIL_DB_PATH, "w", encoding="utf-8") as f:
                    json.dump(db, f, indent=2, ensure_ascii=False)

                return les_data
    except Exception as e:
        print(f"Dynamic PDF extraction error: {e}")

    return None

def _do_send_msg(clean_text, reply_markup=None):
    cmd = [
        "curl", "-s", "-X", "POST", f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        "-d", f"chat_id={CHAT_ID}",
        "--data-urlencode", f"text={clean_text}",
        "-d", "parse_mode=HTML"
    ]
    if reply_markup:
        cmd.extend(["--data-urlencode", f"reply_markup={json.dumps(reply_markup)}"])
    res = subprocess.run(cmd, capture_output=True, text=True)
    try:
        j = json.loads(res.stdout)
        if not j.get("ok"):
            print("Telegram send_msg error:", j)
    except Exception:
        pass

def balance_html_chunks(text, max_len=3500):
    lines = text.split("\n")
    blocks = []
    for l in lines:
        if len(l) > max_len:
            words = l.split(" ")
            cur_line = []
            cur_line_len = 0
            for w in words:
                if cur_line_len + len(w) + 1 > max_len:
                    blocks.append(" ".join(cur_line))
                    cur_line = [w]
                    cur_line_len = len(w) + 1
                else:
                    cur_line.append(w)
                    cur_line_len += len(w) + 1
            if cur_line:
                blocks.append(" ".join(cur_line))
        else:
            blocks.append(l)

    raw_chunks = []
    cur_chunk = []
    cur_len = 0
    for b in blocks:
        if cur_len + len(b) + 1 > max_len and cur_chunk:
            raw_chunks.append("\n".join(cur_chunk))
            cur_chunk = [b]
            cur_len = len(b) + 1
        else:
            cur_chunk.append(b)
            cur_len += len(b) + 1
    if cur_chunk:
        raw_chunks.append("\n".join(cur_chunk))

    if len(raw_chunks) <= 1:
        return raw_chunks

    final_chunks = []
    open_tags = []

    for chunk in raw_chunks:
        prefix = "".join(open_tags)
        chunk_content = prefix + chunk
        
        current_stack = []
        for match in re.finditer(r'<(\/)?([a-zA-Z0-9]+)([^>]*)>', chunk_content):
            is_closing = bool(match.group(1))
            tag_name = match.group(2).lower()
            full_tag = match.group(0)
            
            if is_closing:
                for idx in range(len(current_stack) - 1, -1, -1):
                    if current_stack[idx][0] == tag_name:
                        current_stack.pop(idx)
                        break
            else:
                current_stack.append((tag_name, full_tag))

        suffix = "".join([f"</{tag_name}>" for tag_name, _ in reversed(current_stack)])
        final_chunks.append(chunk_content + suffix)
        open_tags = [full_tag for tag_name, full_tag in current_stack]

    return final_chunks

def send_msg(text, reply_markup=None):
    clean_text = safe_html(text)
    if len(clean_text) <= 3500:
        _do_send_msg(clean_text, reply_markup)
        return

    chunks = balance_html_chunks(clean_text, max_len=3500)
    for i, chunk in enumerate(chunks):
        markup = reply_markup if i == len(chunks) - 1 else None
        if len(chunks) > 1:
            header = f"<i>[Partie {i+1}/{len(chunks)}]</i>\n\n" if i > 0 else ""
            footer = f"\n\n<i>(Suite ci-dessous... {i+1}/{len(chunks)})</i>" if i < len(chunks) - 1 else ""
            chunk_to_send = header + chunk + footer
        else:
            chunk_to_send = chunk
        _do_send_msg(chunk_to_send, markup)
        if i < len(chunks) - 1:
            time.sleep(0.35)

def send_audio(file_or_id, caption, is_file_id=False):
    clean_caption = safe_html(caption)
    if is_file_id:
        cmd = [
            "curl", "-s", "-X", "POST", f"https://api.telegram.org/bot{BOT_TOKEN}/sendAudio",
            "-d", f"chat_id={CHAT_ID}",
            "-d", f"audio={file_or_id}",
            "--data-urlencode", f"caption={clean_caption}",
            "-d", "parse_mode=HTML"
        ]
    else:
        cmd = [
            "curl", "-s", "-X", "POST", f"https://api.telegram.org/bot{BOT_TOKEN}/sendAudio",
            "-F", f"chat_id={CHAT_ID}",
            "-F", f"audio=@{file_or_id}",
            "-F", "parse_mode=HTML",
            "-F", f"caption={clean_caption}"
        ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    try:
        j = json.loads(res.stdout)
        if j.get("ok"):
            audio_obj = j.get("result", {}).get("audio") or j.get("result", {}).get("voice")
            if audio_obj:
                return audio_obj.get("file_id")
        else:
            print("Telegram send_audio error:", j)
    except Exception as e:
        print("send_audio error:", e)
    return None

def answer_callback_query(callback_id, text=""):
    if not callback_id:
        return
    cmd = [
        "curl", "-s", "-X", "POST", f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery",
        "-d", f"callback_query_id={callback_id}"
    ]
    if text:
        cmd.extend(["--data-urlencode", f"text={text}"])
    subprocess.run(cmd, capture_output=True, text=True)

def check_incoming_updates():
    tracker = load_tracker()
    cmd = ["curl", "-s", f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    try:
        data = json.loads(res.stdout)
        if not data.get("ok"):
            return tracker
        
        updates = data.get("result", [])
        max_update_id = 0
        for u in updates:
            up_id = u.get("update_id", 0)
            if up_id > max_update_id:
                max_update_id = up_id

            msg = u.get("message", {})
            text = (msg.get("text") or "").lower().strip()
            callback = u.get("callback_query", {})

            if callback:
                cb_id = callback.get("id")
                cb_data = callback.get("data")
                if cb_data == "reviewed_all":
                    tracker["review_status"]["chat_cards_reviewed"] = True
                    tracker["review_status"]["pending_confirmation"] = False
                    tracker["review_status"]["pending_task"] = None
                    answer_callback_query(cb_id, "✅ Awesome! Next lesson unlocked.")
                elif cb_data == "pending":
                    answer_callback_query(cb_id, "⏳ No rush! Click Yes when you're ready.")

            if text:
                if any(re.search(rf'\b{w}\b', text) for w in ["yes", "reviewed", "done", "oui", "completed", "finished", "finish", "ok", "next", "ready"]):
                    tracker["review_status"]["chat_cards_reviewed"] = True
                    tracker["review_status"]["pending_confirmation"] = False
                    tracker["review_status"]["pending_task"] = None
                
                m_anki = re.search(r'(?:^\s*(\d+)\s*$|(\d+)\s*(?:anki|cards|card))', text)
                if m_anki:
                    cards_count = int(m_anki.group(1) or m_anki.group(2))
                    tracker["review_status"]["anki_cards_completed"] = cards_count
                    tracker["review_status"]["pending_confirmation"] = False
                    tracker["review_status"]["pending_task"] = None

        if max_update_id > 0:
            subprocess.run(["curl", "-s", f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates?offset={max_update_id + 1}"], capture_output=True, text=True)

        save_tracker(tracker)
    except Exception as e:
        print("Error checking updates:", e)
    return tracker

def get_ist_now():
    tz_ist = pytz.timezone("Asia/Kolkata") if pytz else None
    return datetime.now(tz_ist) if tz_ist else datetime.now(timezone(timedelta(hours=5, minutes=30)))

def increment_daily_assimil_count(tracker):
    today_str = get_ist_now().strftime("%Y-%m-%d")
    if tracker.get("daily_assimil_date") != today_str:
        tracker["daily_assimil_date"] = today_str
        tracker["daily_assimil_count"] = 1
    else:
        tracker["daily_assimil_count"] = tracker.get("daily_assimil_count", 0) + 1

def deliver_new_french_lesson(tracker, current_idx):
    catalog = load_audio_catalog()
    lesson_num = (current_idx % 113) + 1
    lesson = get_assimil_lesson(lesson_num)
    
    if not lesson:
        print(f"Error: Could not retrieve Assimil lesson {lesson_num}")
        return

    # PART 1: Dialogue + Pronunciation Guide
    dialogue_lines = []
    for fr, en in lesson["dialogue"]:
        dialogue_lines.append(f"<b>{fr}</b>\n<i>{en}</i>\n")
    dialogue_text = "\n".join(dialogue_lines)

    pron_lines = "\n".join([f"• {p}" for p in lesson.get("pronunciation", [])])
    intro_txt = f"<i>{lesson['intro_note']}</i>\n\n" if lesson.get("intro_note") else ""

    msg_part1 = f"""📘 <b>ASSIMIL : NEW FRENCH WITH EASE (A0-A2)</b>
🇫🇷 <b>{lesson['french_title']}</b>
🇬🇧 <b>{lesson['english_title']}</b>

{intro_txt}____

{dialogue_text}
____
🗣 <b>PRONONCIATION (Phonétique Assimil) :</b>
{pron_lines}"""

    send_msg(msg_part1)

    # PART 2: Notes & Exercises
    notes_list = [f"• {n}\n" for n in lesson.get("notes", [])]
    notes_text = "\n".join(notes_list) if notes_list else "<i>(Voir révision générale hebdomadaire)</i>\n"

    ex_list = [f"• {ex}" for ex in lesson.get("exercises", [])]
    ex_text = "\n".join(ex_list) if ex_list else "<i>(Révisez le dialogue et répétez à haute voix !)</i>"

    msg_part2 = f"""💡 <b>NOTES & GRAMMAIRE ({lesson['french_title']}) :</b>
{notes_text}
____
✏️ <b>EXERCICES & PRATIQUE :</b>
{ex_text}"""

    send_msg(msg_part2)

    # PART 3: Official Assimil Audio Delivery
    les_str = str(lesson["num"])
    caption = f"🎧 <b>Assimil • {lesson['french_title']} (Audio Officiel Studio Assimil)</b>"

    if les_str in catalog:
        entry = catalog[les_str]
        file_id = entry.get("file_id") if isinstance(entry, dict) else entry
        
        if file_id:
            print(f"Delivering Lesson {lesson['num']} audio via cached file_id...")
            send_audio(file_id, caption, is_file_id=True)
        else:
            fname = entry.get("file_name", "")
            local_in_repo = None
            if fname:
                for candidate in [
                    os.path.join(AUDIO_DIR, fname),
                    os.path.join(AUDIO_DIR, unicodedata.normalize("NFC", fname)),
                    os.path.join(AUDIO_DIR, unicodedata.normalize("NFD", fname)),
                ]:
                    if os.path.exists(candidate):
                        local_in_repo = candidate
                        break
            if not local_in_repo and os.path.exists(AUDIO_DIR):
                for f in os.listdir(AUDIO_DIR):
                    if f.endswith(".mp3"):
                        norm_f = unicodedata.normalize("NFC", f)
                        m_les = re.search(r'Le[çc]on\s*(\d+)', norm_f, re.IGNORECASE)
                        if m_les and int(m_les.group(1)) == lesson["num"]:
                            local_in_repo = os.path.join(AUDIO_DIR, f)
                            break

            if local_in_repo and os.path.exists(local_in_repo):
                print(f"Uploading Lesson {lesson['num']} audio from {local_in_repo}...")
                new_fid = send_audio(local_in_repo, caption, is_file_id=False)
                if new_fid:
                    entry["file_id"] = new_fid
                    catalog[les_str] = entry
                    save_audio_catalog(catalog)

    tracker["assimil_lesson_index"] = current_idx + 1
    for b in tracker.get("queue", []):
        if b.get("id") == "new_french_with_ease":
            b["lesson_index"] = current_idx + 1
            if current_idx + 1 >= 113:
                b["completed"] = True
    tracker["review_status"]["pending_confirmation"] = True
    tracker["review_status"]["chat_cards_reviewed"] = False
    tracker["review_status"]["pending_task"] = lesson["french_title"]
    increment_daily_assimil_count(tracker)
    save_tracker(tracker)
    print(f"✅ Delivered Assimil Lesson {lesson['num']}!")

def deliver_using_french_lesson(tracker):
    catalog = load_audio_advance_catalog()
    current_idx = tracker.get("using_french_lesson_index", 0)
    total_lessons = 70
    
    if current_idx >= total_lessons:
        print("Using French completed! All books in queue finished.")
        grad_msg = (
            "🏆 <b>CHAPEAU BAS JAINAM ! YOU HAVE MASTERED ASSIMIL USING FRENCH !</b>\n\n"
            "You have completed all 70 Advanced Lessons (B2-C1).\n"
            "Your listening comprehension, French idiomatic fluency, and grammar mastery are officially top-tier! 🇫🇷✨"
        )
        send_msg(grad_msg)
        return
        
    lesson_num = current_idx + 1
    db = load_assimil_advance_db()
    lesson = None
    for item in db:
        if item.get("num") == lesson_num:
            lesson = item
            break
            
    if not lesson:
        print(f"Error: Could not find Using French lesson {lesson_num}")
        return

    # PART 1: Dialogue
    dialogue_lines = []
    for fr, en in lesson.get("dialogue", []):
        if en:
            dialogue_lines.append(f"<b>{fr}</b>\n<i>{en}</i>\n")
        else:
            dialogue_lines.append(f"<b>{fr}</b>\n")
    dialogue_text = "\n".join(dialogue_lines)

    msg_part1 = f"""📘 <b>ASSIMIL : USING FRENCH (ADVANCED B2-C1)</b>
🇫🇷 <b>{lesson['french_title']}</b>
🇬🇧 <b>{lesson['english_title']}</b>

____

{dialogue_text}"""

    send_msg(msg_part1)

    # PART 2: Notes & Grammar / Exercises
    notes_list = [f"• {n}\n" for n in lesson.get("notes", [])]
    notes_text = "\n".join(notes_list) if notes_list else "<i>(Voir révision générale hebdomadaire)</i>\n"

    ex_list = [f"• {ex}" for ex in lesson.get("exercises", [])]
    ex_text = "\n".join(ex_list) if ex_list else "<i>(Révisez le dialogue et écoutez attentivement les liaisons !)</i>"

    msg_part2 = f"""💡 <b>NOTES & GRAMMAIRE ({lesson['french_title']}) :</b>
{notes_text}
____
✏️ <b>EXERCICES & PRATIQUE :</b>
{ex_text}"""

    send_msg(msg_part2)

    # PART 3: Official Studio Audio Track
    les_str = str(lesson["num"])
    caption = f"🎧 <b>Assimil Using French • {lesson['french_title']} (Audio Officiel Studio Assimil)</b>"

    if les_str in catalog:
        entry = catalog[les_str]
        file_id = entry.get("file_id") if isinstance(entry, dict) else entry
        if file_id:
            print(f"Delivering Using French Lesson {lesson['num']} audio via cached file_id...")
            send_audio(file_id, caption, is_file_id=True)
        else:
            fname = entry.get("file_name", "")
            local_path = None
            if fname:
                for candidate in [
                    os.path.join(AUDIO_ADVANCE_DIR, fname),
                    os.path.join(AUDIO_ADVANCE_DIR, unicodedata.normalize("NFC", fname)),
                    os.path.join(AUDIO_ADVANCE_DIR, unicodedata.normalize("NFD", fname)),
                ]:
                    if os.path.exists(candidate):
                        local_path = candidate
                        break
            if not local_path and os.path.exists(AUDIO_ADVANCE_DIR):
                for f in os.listdir(AUDIO_ADVANCE_DIR):
                    if f.endswith(".mp3"):
                        m_les = re.search(r'(\d+)', f)
                        if m_les and int(m_les.group(1)) == lesson["num"]:
                            local_path = os.path.join(AUDIO_ADVANCE_DIR, f)
                            break
            if local_path and os.path.exists(local_path):
                print(f"Uploading Using French Lesson {lesson['num']} audio from {local_path}...")
                new_fid = send_audio(local_path, caption, is_file_id=False)
                if new_fid:
                    entry["file_id"] = new_fid
                    catalog[les_str] = entry
                    save_audio_advance_catalog(catalog)

    tracker["using_french_lesson_index"] = current_idx + 1
    for b in tracker.get("queue", []):
        if b.get("id") == "using_french":
            b["lesson_index"] = current_idx + 1
            if current_idx + 1 >= total_lessons:
                b["completed"] = True
    tracker["review_status"]["pending_confirmation"] = True
    tracker["review_status"]["chat_cards_reviewed"] = False
    tracker["review_status"]["pending_task"] = lesson["french_title"]
    increment_daily_assimil_count(tracker)
    save_tracker(tracker)
    print(f"✅ Delivered Assimil Using French Lesson {lesson['num']}!")

def deliver_assimil_lesson():
    tracker = load_tracker()
    active_book = tracker.get("active_book", "new_french_with_ease")
    
    if active_book == "new_french_with_ease":
        current_idx = tracker.get("assimil_lesson_index", 0)
        total_lessons = 113
        
        # Check if Book 1 is completed
        if current_idx >= total_lessons:
            print("Book 1 (New French with Ease) completed! Transitioning queue to Using French...")
            active_book = "using_french"
            tracker["active_book"] = "using_french"
            tracker["current_level"] = "B2"
            
            promo_msg = (
                "🎓 <b>FÉLICITATIONS JAINAM ! CURRICULUM MILESTONE REACHED !</b>\n\n"
                "You have officially completed all <b>113 Lessons of Assimil : New French with Ease (A0-A2)</b>!\n\n"
                "📚 <b>Advancing to Next Book in Queue:</b>\n"
                "📘 <b>Assimil : Using French (Perfectionnement Français / Advanced B2-C1)</b>\n"
                "• 70 Advanced Masterclass Lessons\n"
                "• Complex idiomatic constructions & literary nuances\n"
                "• Official Studio Audio Recordings\n\n"
                "<i>Beginning Lesson 1 now...</i> 🚀"
            )
            send_msg(promo_msg)
            save_tracker(tracker)
            deliver_using_french_lesson(tracker)
            return
        else:
            deliver_new_french_lesson(tracker, current_idx)
            
    elif active_book == "using_french":
        deliver_using_french_lesson(tracker)

def deliver_phrasal_card():
    tracker = load_tracker()
    cards = load_phrasal_db()
    if not cards:
        return
    idx = tracker.get("phrasal_card_index", 0) % len(cards)
    card = cards[idx]

    syn_lines = "\n".join([f"• {s[0]} (\"{s[1]}\")({s[2]})" for s in card["synonyms"]])

    msg = f"""🇫🇷 <b>{card['french']}</b>
🇬🇧 <b>{card['english']}</b>

____

<b>DEFINITION</b>

The literal meaning is:

{card['literal']}

{card['context']}

Let's see some examples!


<b>HOW TO USE</b>

{card['how_to_use']}


<b>FUN FACT</b>

{card['fun_fact']}


<b>SYNONYMS</b>

{syn_lines}"""

    send_msg(msg)
    tracker["phrasal_card_index"] = idx + 1
    tracker["review_status"]["pending_confirmation"] = True
    tracker["review_status"]["chat_cards_reviewed"] = False
    tracker["review_status"]["pending_task"] = f"Phrasal Card : {card['french']}"
    save_tracker(tracker)
    print(f"✅ Delivered Phrasal Card: {card['french']}")

def send_evening_checkin():
    msg = """🌙 <b>Bonsoir Jainam ! Daily Review & Accountability Check</b>

It's time to log your progress for today's French practice:

1️⃣ <b>Chat Cards:</b> Have you reviewed today's cards sent in the chat?
2️⃣ <b>Anki Progress:</b> How many <b>Anki cards</b> did you complete today?

👉 <i>Click below to confirm your chat card review, and reply with your Anki number (e.g. '25 Anki cards')!</i>
<i>(Tomorrow's 7:00 AM cards will remain locked until this check-in is logged!)</i>"""

    markup = {
        "inline_keyboard": [
            [{"text": "✅ I reviewed all cards!", "callback_data": "reviewed_all"}],
            [{"text": "⏳ Still finishing my review", "callback_data": "pending"}]
        ]
    }
    send_msg(msg, reply_markup=markup)
    tracker = load_tracker()
    tracker["review_status"]["pending_confirmation"] = True
    tracker["review_status"]["chat_cards_reviewed"] = False
    save_tracker(tracker)
    print("✅ Evening check-in sent.")

def send_task_confirmation_card(tracker):
    pending_task = tracker.get("review_status", {}).get("pending_task")
    task_line = f"\n📌 <b>Pending Task:</b> {pending_task}\n" if pending_task else ""
    nudge = (
        "⏸ <b>Action Required Before Moving Forward</b>\n"
        f"{task_line}\n"
        "Have you finished the current task?\n\n"
        "👉 <i>Click <b>Yes</b> below (or reply 'yes' / 'done') once you have finished, and the next lesson/card will be sent!</i>"
    )
    markup = {
        "inline_keyboard": [
            [{"text": "✅ Yes, I finished!", "callback_data": "reviewed_all"}],
            [{"text": "⏳ Still working on it", "callback_data": "pending"}]
        ]
    }
    send_msg(nudge, reply_markup=markup)

def run_hourly_dispatch(force=False):
    tracker = load_tracker()
    tracker = check_incoming_updates()

    # Get current time in IST timezone
    now_ist = get_ist_now()
    current_hour = now_ist.hour
    today_str = now_ist.strftime("%Y-%m-%d")
    slot_key = now_ist.strftime("%Y-%m-%d_%H")

    if tracker.get("daily_assimil_date") != today_str:
        tracker["daily_assimil_date"] = today_str
        tracker["daily_assimil_count"] = 0
        save_tracker(tracker)

    print(f"Dispatching for Hour: {current_hour}:00 IST (Slot: {slot_key})...")

    # Weekday check: Monday (0) through Friday (4) only (matches cron 1-5)
    if not force and now_ist.weekday() >= 5:
        print(f"ℹ️ Weekend ({now_ist.strftime('%A')}) detected. Masterclass runs Monday–Friday (1-5). Skipping.")
        return

    # Active hours check: 7:00 AM to 9:00 PM IST (hours 7-21)
    if not force and (current_hour < 7 or current_hour > 21):
        print(f"ℹ️ Current hour {current_hour}:00 IST is outside masterclass active window (07:00 - 21:00). Skipping.")
        return

    # Idempotency check: prevent duplicate deliveries within the same hour
    if not force and tracker.get("last_delivered_slot") == slot_key:
        print(f"ℹ️ Slot {slot_key} already delivered. Skipping duplicate dispatch.")
        return

    # Strict task-completion gatekeeping: do not send new content until user confirms completion
    if tracker.get("review_status", {}).get("pending_confirmation", False):
        if not force and tracker.get("last_nudge_slot") == slot_key:
            print(f"ℹ️ Confirmation card already sent for slot {slot_key}. Waiting for user response.")
            return
        send_task_confirmation_card(tracker)
        tracker["last_nudge_slot"] = slot_key
        save_tracker(tracker)
        print("⏸ Gatekeeping active: Waiting for user confirmation before sending next content.")
        return

    # 2 Assimil lessons per day, and Phrasal Cards for the rest of the active hours (07:00 - 20:00)
    if 7 <= current_hour <= 20:
        if tracker.get("daily_assimil_count", 0) < 2:
            deliver_assimil_lesson()
        else:
            deliver_phrasal_card()
    elif current_hour in [21, 22]:
        send_evening_checkin()
    else:
        print(f"ℹ️ Hour {current_hour} not assigned to any masterclass batch.")
        return

    tracker = load_tracker()
    tracker["last_delivered_slot"] = slot_key
    tracker["review_status"]["last_delivery_timestamp"] = now_ist.isoformat()
    save_tracker(tracker)

def main():
    if len(sys.argv) > 1:
        action = sys.argv[1]
        if action == "assimil":
            deliver_assimil_lesson()
        elif action == "advance":
            tracker = load_tracker()
            deliver_using_french_lesson(tracker)
        elif action == "phrasal":
            deliver_phrasal_card()
        elif action == "evening":
            send_evening_checkin()
        elif action == "check":
            check_incoming_updates()
        else:
            run_hourly_dispatch()
    else:
        run_hourly_dispatch()

if __name__ == "__main__":
    main()
