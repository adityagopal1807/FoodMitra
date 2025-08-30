import os
import csv
import sqlite3
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, jsonify
import re
from difflib import SequenceMatcher


# ---------------- CONFIG ----------------
app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'static/images'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

DB_FILE = "foodmitra.db"
food_items = []   # In-memory for uploads

# ---------------- DB INIT ----------------
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS donations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    donorName TEXT,
                    foodItem TEXT,
                    category TEXT,
                    expiry TEXT,
                    pickup TEXT,
                    pincode TEXT,
                    contact TEXT,
                    createdAt TEXT
                )''')
    conn.commit()
    conn.close()

init_db()


# ---------------- FAQ KNOWLEDGE BASE ----------------
FAQ = [
    {
        "intent": "greeting",
        "answer": "Hello 👋! How can I help you today?",
        "patterns": ["hello", "hi", "hey", "hello there", "good morning", "good afternoon", "good evening"]
    },
    {
        "intent": "donate_food",
        "answer": "To donate food, go to the 'Donate Food' page and fill the form with details about the food.",
        "patterns": ["how to donate food", "donate food", "i want to donate food", "how do i donate", "make a donation", "where to donate food", "donation form"]
    },
    {
        "intent": "browse_food",
        "answer": "You can browse available food under the 'Browse Listings' page.",
        "patterns": ["where can i find food", "browse food", "find food", "available food", "search listings", "browse listings"]
    },
    {
        "intent": "volunteer",
        "answer": "To volunteer, please reach out via the Contact page. We'd love your support! ❤️",
        "patterns": ["how to volunteer", "volunteer sign up", "become a volunteer", "join as volunteer"]
    },
    {
        "intent": "contact",
        "answer": "You can contact us via the 'Contact' page or email us at support@foodmitra.org.",
        "patterns": ["contact", "contact us", "support", "email", "helpdesk", "customer support"]
    },
    {
        "intent": "ngo",
        "answer": "We work with NGOs to distribute food efficiently. Check the 'NGO' page for more details.",
        "patterns": ["ngo", "partner ngo", "ngo partners", "work with ngos", "ngo details"]
    },
    {
        "intent": "thanks",
        "answer": "You're welcome! 🌸 We appreciate your kindness.",
        "patterns": ["thank you", "thanks", "thx", "tysm"]
    },
    {
        "intent": "about",
        "answer": "FoodMitra is a platform to connect donors, NGOs, and people in need to fight food wastage and hunger. 🍱",
        "patterns": ["what is foodmitra", "about foodmitra", "what do you do", "who are you"]
    },
    {
        "intent": "who_can_donate",
        "answer": "Anyone! 🙌 Households, restaurants, hotels, or individuals can donate food.",
        "patterns": ["who can donate", "eligible donors", "who is allowed to donate"]
    },
    {
        "intent": "food_safety",
        "answer": "Yes, we encourage donating only fresh & hygienic food. Spoiled food can be directed for animal feed or recycling.",
        "patterns": ["is my food safe to donate", "food safety", "can i donate leftover food", "hygiene", "spoiled food"]
    },
    {
        "intent": "ngo_join",
        "answer": "NGOs can register on our 'NGO Registration' page and become partners.",
        "patterns": ["how do ngos join", "ngo registration", "register ngo", "become partner"]
    },
    {
        "intent": "track_donation",
        "answer": "Once you donate, you will receive updates via our system or assigned NGO contact.",
        "patterns": ["how to track my donation", "track donation", "donation status", "status update"]
    },
    {
        "intent": "locations",
        "answer": "We operate in multiple cities 🌍. Check our 'About Us' page for detailed locations.",
        "patterns": ["where are you located", "location", "cities", "areas you serve", "service area"]
    },
    {
        "intent": "money",
        "answer": "Currently, we focus on food donations. Monetary donations may be available in the future.",
        "patterns": ["can i donate money", "monetary donation", "donate cash", "funds"]
    },
    {
        "intent": "report_issue",
        "answer": "If you face any issue, please report it via the 'Contact' page or email support@foodmitra.org.",
        "patterns": ["how to report an issue", "report issue", "complaint", "problem", "bug"]
    },
    {
        "intent": "feed_animals",
        "answer": "You can mention in the donation form if your food is meant for animals 🐾, and we’ll route it properly.",
        "patterns": ["how to feed animals", "animal feed", "gaushala", "stray animals", "animal donation"]
    },
    {
        "intent": "mission",
        "answer": "Our mission is to reduce food waste and ensure no one sleeps hungry. 🌍❤️",
        "patterns": ["mission", "what's your mission", "goal", "vision"]
    },
]

PATTERNS = []
ANSWERS = []
for item in FAQ:
    for p in item["patterns"]:
        PATTERNS.append(p.lower())
        ANSWERS.append(item["answer"])

_CLEAN_RE = re.compile(r"[^a-z0-9\s]+")

def _normalize(text: str) -> str:
    return _CLEAN_RE.sub(" ", (text or "").lower()).strip()

def _scores(user_text: str):
    q = _normalize(user_text)
    if not q:
        return []
    out = []
    for i, pat in enumerate(PATTERNS):
        base = SequenceMatcher(None, q, pat).ratio()
        words = [w for w in pat.split() if len(w) > 2]
        hits = sum(1 for w in words if w in q)
        bonus = 0.08 * hits
        if pat in q:
            bonus += 0.15
        out.append((i, min(1.0, base + bonus)))
    return out

def _top_answers(user_text: str, threshold: float = 0.30, max_answers: int = 3):
    scored = _scores(user_text)
    if not scored:
        return []
    scored.sort(key=lambda t: t[1], reverse=True)
    seen = set()
    results = []
    for idx, sc in scored:
        if sc < threshold:
            break
        ans = ANSWERS[idx]
        if ans not in seen:
            seen.add(ans)
            results.append(ans)
        if len(results) >= max_answers:
            break
    return results


# ---------------- BOT ROUTES ----------------
@app.route("/chat")
def chat():
    return render_template("chat.html")

@app.route("/get", methods=["POST"])
def get_bot_response():
    msg = ""
    if request.is_json:
        msg = (request.json.get("message") or "").strip()
    else:
        msg = (request.form.get("message") or request.args.get("message", "")).strip()

    if not msg:
        return jsonify({"reply": "🤖 Please type your question. For example: 'How to donate food?'"})

    matches = _top_answers(msg)

    if not matches:
        reply = (
            "🤖 I couldn't find an exact answer to that.\n"
            "Try asking about: donating food, browsing listings, volunteering, NGO registration, contact, locations, or reporting an issue."
        )
        return jsonify({"reply": reply})

    if len(matches) == 1:
        return jsonify({"reply": matches[0]})

    bullets = "\n\n".join(f"• {ans}" for ans in matches)
    return jsonify({"reply": f"Here are a few things that might help:\n\n{bullets}"})


# ---------------- WEBSITE ROUTES ----------------
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/contact")
def contact():
    return render_template("contact.html")

@app.route("/ngo")
def ngo():
    return render_template("ngo.html")

@app.route("/leaderboard")
def leaderboard():
    return render_template("leaderboard.html")

@app.route("/receipt_template")
def receipt_template():
    return render_template("receipt_template.html")


# ---------------- DONATION ----------------
@app.route("/donate", methods=["GET", "POST"])
def donate():
    if request.method == "POST":
        donorName = request.form["donorName"]
        foodItem = request.form["foodItem"]
        category = request.form["category"]
        expiry = request.form["expiry"]
        pickup = request.form["pickup"]
        pincode = request.form["pincode"]
        contact = request.form["contact"]

        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("INSERT INTO donations (donorName, foodItem, category, expiry, pickup, pincode, contact, createdAt) VALUES (?,?,?,?,?,?,?,?)",
                  (donorName, foodItem, category, expiry, pickup, pincode, contact, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        conn.commit()
        conn.close()

        return redirect(url_for("thank_you"))
    return render_template("donate.html")

@app.route("/thank_you")
def thank_you():
    return render_template("thank_you.html")

@app.route("/all_donations")
def all_donations():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT donorName, foodItem, category, expiry, pickup, pincode, contact FROM donations")
    donations = c.fetchall()
    conn.close()
    return render_template("all_donations.html", donations=donations)


# ---------------- CLAIM & CSV ----------------
@app.route("/claim")
def claim():
    name = request.args.get('name', 'Item')
    price = int(request.args.get('price', 100))
    discount = int(request.args.get('discount', 10))
    return render_template('claim.html', name=name, price=price, discount=discount)

@app.route("/confirm", methods=["POST"])
def confirm():
    name = request.form['name']
    price = int(request.form['price'])
    discount = int(request.form['discount'])
    address = request.form['address']

    final_price = price - (price * discount // 100)

    csv_file = 'claimed_items.csv'
    file_exists = os.path.isfile(csv_file)

    with open(csv_file, mode='a', newline='', encoding='utf-8') as file:
        writer = csv.writer(file)
        if not file_exists:
            writer.writerow(['Item Name', 'Original Price', 'Discount (%)', 'Final Price', 'Delivery Address'])
        writer.writerow([name, price, discount, final_price, address])

    return render_template("thank_you.html", name=name, final_price=final_price, address=address)


# ---------------- UPLOAD & LISTINGS ----------------
@app.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        expiry = request.form['expiry']
        image = request.files['image']

        filename = image.filename
        path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        image.save(path)

        food_items.append({
            'id': len(food_items),
            'title': title,
            'description': description,
            'expiry': expiry,
            'image': filename,
            'posted_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'reserved': False
        })
        return redirect(url_for('listings'))
    return render_template('upload.html')

@app.route("/listings")
def listings():
    return render_template('listings.html', food_items=food_items)

@app.route("/reserve/<int:item_id>")
def reserve(item_id):
    if 0 <= item_id < len(food_items):
        food_items[item_id]['reserved'] = True
        return render_template('reserve.html', item=food_items[item_id])
    return redirect(url_for('listings'))


# ---------------- RUN APP ----------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
