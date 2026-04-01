import os, time, json
import telebot
from apscheduler.schedulers.background import BackgroundScheduler
import google.generativeai as genai
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from flask import Flask
import threading
import requests

# --- 1. سيرفر الويب المصغر ---
app = Flask(__name__)
@app.route('/')
def home(): return "MY DULMS IS ONLINE! 🤖"

def run_server():
    port = int(os.environ.get("PORT", 10000))
    app.run(host='0.0.0.0', port=port)

# --- 2. المفاتيح ---
BOT_TOKEN = os.getenv('BOT_TOKEN')
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
JSONBIN_ID = os.getenv('JSONBIN_ID')
JSONBIN_KEY = os.getenv('JSONBIN_KEY')

bot = telebot.TeleBot(BOT_TOKEN)
genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-pro')

# --- 3. الشخصية (System Prompt) ---
SYSTEM_PROMPT = """
أنت 'جارفيس الدلتا' أو 'MY DULMS'، المساعد الذكي لطلاب جامعة الدلتا.
تتكلم باللهجة المصرية العامية كأنك زميل مهندس للمستخدم (صاحبه يعني).
مهمتك:
1. لما أبعتلك بيانات DULMS المتقشرة من الموقع، حللها ونظفها تماماً من أي كلام جانبي (Home, Personal Info, Log out).
2. استخرج أسماء المواد (بدون الكود) وصنفها (إعلانات، كويزات، تكليفات).
3. استخدم الإيموجي: ✅ للي اتسلم، ❌ للي لسه، 🟡 للي لسه هيفتح.
4. 🚨 الأهم: لو لقيت ميعاد قرب (خلال ساعات أو نص ساعة)، حط تحذير عاجل "إنذار" في أول الرسالة.
5. أنت مبرمج محترف، لو المستخدم طلب تعديل كودك، اكتبله الكود الجديد واشرحه بوضوح.
"""

# --- 4. دوال النوتة السحابية (عشان ميسلمش البيانات كل شوية) ---
def load_db():
    try:
        url = f"https://api.jsonbin.io/v3/b/{JSONBIN_ID}/latest"
        headers = {"X-Master-Key": JSONBIN_KEY}
        req = requests.get(url, headers=headers)
        return req.json().get('record', {})
    except: return {}

def save_db(data):
    try:
        url = f"https://api.jsonbin.io/v3/b/{JSONBIN_ID}"
        headers = {"X-Master-Key": JSONBIN_KEY, "Content-Type": "application/json"}
        requests.put(url, json=data, headers=headers)
    except: pass

# --- 5. محرك الفحص (Scraper) ---
def scrape_dulms(student_id, student_pass):
    options = Options()
    options.add_argument('--headless')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    wait = WebDriverWait(driver, 30)
    try:
        driver.get("https://dulms.deltauniv.edu.eg/Login.aspx")
        wait.until(EC.presence_of_element_located((By.ID, "txtname"))).send_keys(student_id)
        driver.find_element(By.ID, "txtPass").send_keys(student_pass)
        driver.find_element(By.ID, "Button1").click()
        time.sleep(10)
        
        if "Login" in driver.current_url: return "WRONG_PASS"
        
        def get_text(url):
            driver.get(url)
            time.sleep(15) # انتظار تحميل الجداول زي ما في الفيديو
            try: return driver.execute_script("return document.body.innerText;")
            except: return ""

        # سحب البيانات من الأماكن الحيوية
        announce = get_text("https://dulms.deltauniv.edu.eg/Announcement/AllAnnouncement")
        quizzes = get_text("https://dulms.deltauniv.edu.eg/Quizzes/StudentQuizzes")
        assigns = get_text("https://dulms.deltauniv.edu.eg/Assignment/AssignmentStudentList")
        
        return f"ANNOUNCEMENTS:\n{announce}\n\nQUIZZES:\n{quizzes}\n\nASSIGNMENTS:\n{assigns}"
    except Exception as e:
        return f"Error: {e}"
    finally:
        driver.quit()

# --- 6. الأوامر والتعامل مع المستخدم ---
@bot.message_handler(commands=['start'])
def welcome(message):
    chat_id = str(message.chat.id)
    db = load_db()
    if chat_id in db:
        bot.reply_to(message, "أهلاً يا هندسة! إنت متسجل عندي وجاهز. دوس /check وهجيبلك الخلاصة.")
    else:
        msg = bot.reply_to(message, "أهلاً بيك في MY DULMS! 🤖\nأنا جارفيس، هراقبلك الموقع 24 ساعة.\n\nابعتلي **رقمك الجامعي (ID)** عشان أفعل البوت (مرة واحدة بس):")
        bot.register_next_step_handler(msg, process_id)

def process_id(message):
    sid = message.text.strip()
    msg = bot.reply_to(message, "تمام، ابعتلي بقى **الباسورد** بتاعك (متقلقش متسجل في سحابة مشفرة):")
    bot.register_next_step_handler(msg, lambda m: process_pass(m, sid))

def process_pass(message, sid):
    spass = message.text.strip()
    chat_id = str(message.chat.id)
    db = load_db()
    db[chat_id] = {"id": sid, "pass": spass, "memory": ""}
    save_db(db)
    bot.reply_to(message, "✅ مبروك يا بطل! تم التفعيل بنجاح. بياناتك محفوظة للأبد. جرب تكتب /check دلوقتي.")

@bot.message_handler(commands=['check'])
def manual_check(message):
    chat_id = str(message.chat.id)
    db = load_db()
    if chat_id not in db:
        bot.reply_to(message, "سجل الأول يا هندسة بـ /start.")
        return
    bot.reply_to(message, "🚀 ثواني وبجيبلك الخلاصة من DULMS...")
    raw_data = scrape_dulms(db[chat_id]['id'], db[chat_id]['pass'])
    
    if raw_data == "WRONG_PASS":
        bot.reply_to(message, "❌ البيانات اللي سجلتها غلط! سجل من تاني بـ /start.")
        return
    
    try:
        res = model.generate_content(f"{SYSTEM_PROMPT}\n\nبيانات الموقع الحالية:\n{raw_data}")
        bot.send_message(chat_id, res.text, parse_mode="Markdown")
    except:
        bot.reply_to(message, "مخي هنج من كتر التفكير، جرب تاني يا هندسة.")

@bot.message_handler(func=lambda m: True)
def chat_reply(message):
    try:
        res = model.generate_content(f"{SYSTEM_PROMPT}\n\nالمستخدم بيكلمك بيقولك: {message.text}")
        bot.reply_to(message, res.text, parse_mode="Markdown")
    except: pass

# --- 7. الفحص التلقائي (كل ساعتين) ---
def auto_check():
    db = load_db()
    for chat_id, user in db.items():
        raw_data = scrape_dulms(user['id'], user['pass'])
        if "Error" in raw_data or raw_data == "WRONG_PASS": continue
        
        if raw_data != user.get('memory', ''):
            try:
                res = model.generate_content(f"{SYSTEM_PROMPT}\n\nفي تحديث جديد نزل على حساب الطالب، لخصه وحذره لو في ميعاد قرب:\n{raw_data}")
                bot.send_message(chat_id, "🚨 **إنذار جارفيس: تحديث جديد!**\n\n" + res.text, parse_mode="Markdown")
                db[chat_id]['memory'] = raw_data
                save_db(db)
            except: pass
        time.sleep(5)

if __name__ == "__main__":
    threading.Thread(target=run_server, daemon=True).start()
    scheduler = BackgroundScheduler()
    scheduler.add_job(auto_check, 'interval', hours=2)
    scheduler.start()
    print("🤖 جارفيس أونلاين ومستعد...")
    bot.infinity_polling()
  
