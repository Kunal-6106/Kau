import os, json, uuid, sqlite3, urllib.request, urllib.error
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone
from flask import Flask, render_template, request, jsonify, send_from_directory, g, has_app_context
from werkzeug.utils import secure_filename
try:
    from dotenv import load_dotenv
except ImportError:  # The app remains usable with process environment variables alone.
    def load_dotenv():
        return False

load_dotenv()
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "instance"
UPLOADS = DATA / "uploads"
DATA.mkdir(exist_ok=True)
UPLOADS.mkdir(exist_ok=True)
DB = DATA / "kaushalkatha.db"

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 150 * 1024 * 1024

QUESTION_BANK = {
    "Traditional pottery": [
        "Aap bartan banane ke liye mitti kahan se laate hain, aur achhi mitti ko kaise pehchante hain?",
        "Mitti ko istemal ke liye taiyar karne ke liye aap kaun-kaun se kaam karte hain?",
        "Aap kaise jaanchte hain ki mitti mein paani ya nami sahi matra mein hai?",
        "Chak par bartan banana shuru karte waqt sabse pehle aap kya karte hain?",
        "Bartan ko sahi aakar aur motai dene ke liye aap kin baaton ka dhyan rakhte hain?",
        "Bartan ko sukhane ka sahi tareeka aur samay aap kaise tay karte hain?",
        "Bhatthi mein pakane se pehle aap bartan aur bhatthi ko kaise taiyar karte hain?",
        "Pakane ke dauran aap kin sanketon se samajhte hain ki bartan theek se pak raha hai?",
        "Aam taur par kaun si galtiyan ya kharabiyaan hoti hain, aur aap unhe kaise pehchante hain?",
        "Aapke anubhav se ek naya kumhar sabse zaroori kaunsi baat seekhe?"
    ],
    "Handloom weaving": [
        "Aap is bunai ke liye dhaga ya resha kaise chunte hain?",
        "Kargha taiyar karne ke liye sabse pehle kya karna hota hai?",
        "Dhage ka tanav sahi hai ya nahi, aap kaise pehchante hain?",
        "Bunai ke dauran design aur naap ko sahi kaise rakhte hain?",
        "Dhaga tootne ya pattern bigadne par aap kya karte hain?",
        "Taiyar kapde ki quality aap kin baaton se jaanchte hain?"
    ],
    "Traditional carpentry": [
        "Aap kaam ke liye lakdi kaise chunte hain?",
        "Lakdi mein nami, daraar ya doosre defects kaise pehchante hain?",
        "Lakdi ko naapne aur kaatne se pehle aap kya taiyari karte hain?",
        "Joints ko mazboot aur seedha banane ke liye aapki technique kya hai?",
        "Kaam ke dauran aam galtiyan kya hoti hain aur unhe kaise sudharte hain?",
        "Taiyar kaam ki mazbooti aur finishing kaise jaanchte hain?"
    ],
    "Metalworking": [
        "Aap kaam ke liye dhatu ya metal kaise chunte hain?",
        "Metal ko garam karne ke liye sahi sthiti kaise pehchante hain?",
        "Aap kaun se auzar istemal karte hain aur unka chunav kaise karte hain?",
        "Shape dene ke dauran kin sanketon par dhyan dete hain?",
        "Aam defects kaise pehchante aur sudharte hain?",
        "Taiyar vastu ki quality kaise jaanchte hain?"
    ],
    "Other traditional skill": [
        "Aap is kaushal mein istemal hone wali mukhya samagri kaise chunte hain?",
        "Kaam shuru karne se pehle aap kya taiyari karte hain?",
        "Kaise pehchante hain ki pehla step sahi hua hai?",
        "Kaam ke beech kaun se faisle aap apne anubhav se lete hain?",
        "Aam galtiyan kya hoti hain aur aap unhe kaise sudharte hain?",
        "Naye seekhne wale ko aap kya salah denge?"
    ]
}

def conn():
    if has_app_context():
        if "db" not in g:
            g.db = sqlite3.connect(DB)
            g.db.row_factory = sqlite3.Row
        return g.db
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

@app.teardown_appcontext
def close_db(_error=None):
    database = g.pop("db", None)
    if database is not None:
        database.close()

def now():
    return datetime.now(timezone.utc).isoformat()

def init():
    with closing(conn()) as c, c:
        c.execute("""CREATE TABLE IF NOT EXISTS knowledge(
            id TEXT PRIMARY KEY, craft TEXT, artisan TEXT, experience TEXT, language TEXT,
            title TEXT, materials TEXT, steps TEXT, precautions TEXT, transcript TEXT,
            answers_json TEXT, audio_filename TEXT, status TEXT, consent INTEGER,
            created_at TEXT, approved_at TEXT
        )""")

def asdict(row):
    d = dict(row)
    d["answers"] = json.loads(d.pop("answers_json") or "[]")
    d.pop("consent", None)
    return d

def ollama_extract(craft, language, transcript, answers):
    """Optional local enhancement. The interview itself never waits for this call."""
    model = os.getenv("OLLAMA_MODEL", "qwen3.5:4b")
    base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.1, "num_predict": 700},
        "format": "json",
        "messages": [
            {"role": "system", "content": (
                "You organize only the artisan's supplied statements. Do not invent steps, "
                "measurements, tools, safety advice, or traditional methods. If absent, write "
                "'Not documented'. Return JSON with title, materials, steps, precautions, unknowns."
            )},
            {"role": "user", "content": json.dumps({
                "craft": craft, "language": language, "transcript": transcript, "answers": answers
            }, ensure_ascii=False)}
        ]
    }
    req = urllib.request.Request(
        base + "/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=int(os.getenv("OLLAMA_TIMEOUT", "45"))) as res:
        result = json.loads(res.read().decode("utf-8"))
    content = result.get("message", {}).get("content", "")
    return json.loads(content)

def fallback_guide(craft, transcript, answers):
    qa = "\n".join(f"Q: {x['question']}\nA: {x['answer']}" for x in answers if x.get("answer"))
    combined = transcript + (("\n\nArtisan interview:\n" + qa) if qa else "")
    return {
        "title": f"{craft}: artisan knowledge",
        "materials": "Not separately identified. Review and enter only materials named by the artisan.",
        "steps": combined,
        "precautions": "Not documented. Ask the artisan before adding precautions or safety instructions.",
        "unknowns": ["Materials and tools need artisan review.", "Any unstated measurements, timings or safety precautions remain undocumented."]
    }

def get_draft(kid):
    with conn() as c:
        row = c.execute("SELECT * FROM knowledge WHERE id=? AND status='draft'", (kid,)).fetchone()
    return row

def interview_next_question(craft, answers):
    """Return one answer-specific follow-up or the next craft question."""
    base = QUESTION_BANK.get(craft, QUESTION_BANK["Other traditional skill"])
    completed = sum(1 for item in answers if not item.get("adaptive"))
    followups = sum(1 for item in answers if item.get("adaptive"))
    if answers and not answers[-1].get("adaptive") and followups < 3:
        answer = answers[-1].get("answer", "")
        low = answer.lower()
        cues = {
            "judgement": ("Traditional pottery", ("jab", "when", "kaise pata", "pehchan", "sanket", "temperature", "nami", "moisture", "feel", "sound", "rang", "colour", "color"), "You mentioned judging the work by its signs. What exactly do you look, feel, or listen for, and what do you do when the sign is different?"),
            "materials": ("Traditional pottery", ("mitti", "clay", "soil", "material", "dhaga", "resha", "lakdi", "wood", "metal", "loha", "rang", "dye"), "What signs help you choose or prepare that material for this craft?"),
            "process": ("Traditional pottery", ("step", "process", "karne ke baad", "uske baad", "phir", "then", "first", "pehle", "baad mein", "next"), "You described a step in your process. What do you do immediately before and after it, and how do you know it is ready to continue?"),
            "failure": ("Traditional pottery", ("galti", "problem", "crack", "toot", "break", "kharab", "defect", "fail", "issue", "daraar"), "You mentioned a problem that can happen. What usually causes it, how do you recognise it early, and how do you correct it?"),
            "variation": ("Traditional pottery", ("mausam", "weather", "season", "alag", "different", "badal", "change", "naya", "new", "design", "pattern"), "You mentioned that the work can vary. What changes with that situation, and what do you keep constant?"),
        }
        matched = next((key for key, (_, words, _) in cues.items() if any(word in low for word in words)), None)
        if matched:
            asked = {item.get("topic") for item in answers}
            if matched not in asked:
                _, _, prompt = cues[matched]
                return {"question": f"{craft}: {prompt}", "adaptive": True, "topic": matched}
    if completed < len(base):
        return {"question": base[completed], "adaptive": False, "topic": None}
    return None

@app.get("/")
def home():
    return render_template("index.html")

@app.get("/api/health")
def health():
    # Health checks stay local and fast; never probe or wait for an Ollama server here.
    ollama_configured = bool(os.getenv("OLLAMA_BASE_URL"))
    return jsonify(ok=True, ai_configured=ollama_configured,
                   ai_provider="Ollama optional" if ollama_configured else "Deterministic interview mode",
                   interview_mode="adaptive guided", message="Interview questions are local and do not wait for AI.")

@app.get("/api/interview/questions")
def interview_questions():
    craft = request.args.get("craft", "Traditional pottery")
    return jsonify(questions=QUESTION_BANK.get(craft, QUESTION_BANK["Other traditional skill"]))

@app.post("/api/drafts")
def create_draft():
    d = request.get_json(force=True)
    if d.get("consent") is not True:
        return jsonify(error="Explicit consent is required before saving a session."), 400
    transcript = (d.get("transcript") or "").strip()
    if not transcript:
        return jsonify(error="Add or dictate the artisan's opening story first."), 400
    kid = str(uuid.uuid4())
    craft = d.get("craft", "Traditional pottery")
    answers = []
    guide = fallback_guide(craft, transcript, answers)
    with conn() as c:
        c.execute("INSERT INTO knowledge VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            kid, craft, d.get("artisan") or "Anonymous artisan", d.get("experience") or "",
            d.get("language") or "hi-IN", guide["title"], guide["materials"], guide["steps"],
            guide["precautions"], transcript, "[]", None, "draft", 1, now(), None
        ))
    return jsonify(id=kid, status="draft"), 201

@app.post("/api/drafts/<kid>/answer")
def save_interview_answer(kid):
    d = request.get_json(force=True)
    question = (d.get("question") or "").strip()
    answer = (d.get("answer") or "").strip()
    adaptive = d.get("adaptive") is True
    if not question:
        return jsonify(error="Question is missing."), 400
    row = get_draft(kid)
    if not row:
        return jsonify(error="Draft session not found."), 404
    answers = json.loads(row["answers_json"] or "[]")
    normal = lambda value: " ".join(value.casefold().split())
    match = next((item for item in answers if normal(item.get("question", "")) == normal(question)), None)
    duplicate = False
    if match:
        duplicate = (match.get("answer", "") == answer and match.get("adaptive", False) == adaptive)
        if not duplicate:
            match.update({"answer": answer, "adaptive": adaptive, "topic": d.get("topic"),
                          "saved_at": now(), "skipped": not bool(answer)})
    else:
        answers.append({"question": question, "answer": answer, "adaptive": adaptive,
                        "topic": d.get("topic"), "saved_at": now(), "skipped": not bool(answer)})
    with conn() as c:
        c.execute("UPDATE knowledge SET answers_json=? WHERE id=? AND status='draft'",
                  (json.dumps(answers, ensure_ascii=False), kid))
    return jsonify(saved=True, duplicate=duplicate, answer_count=len(answers),
                   next=interview_next_question(row["craft"], answers))

@app.post("/api/drafts/<kid>/guide")
def update_draft_guide(kid):
    d = request.get_json(force=True)
    if not get_draft(kid):
        return jsonify(error="Draft session not found."), 404
    allowed = ("title", "materials", "steps", "precautions")
    fields = {k: (d.get(k) or "") for k in allowed}
    with conn() as c:
        c.execute("UPDATE knowledge SET title=?,materials=?,steps=?,precautions=? WHERE id=? AND status='draft'",
                  (fields["title"], fields["materials"], fields["steps"], fields["precautions"], kid))
    return jsonify(saved=True)

@app.post("/api/drafts/<kid>/approve")
def approve_draft(kid):
    if not get_draft(kid):
        return jsonify(error="Draft session not found."), 404
    audio = request.files.get("audio")
    audio_name = None
    if audio and audio.filename:
        ext = secure_filename(audio.filename).rsplit(".", 1)[-1].lower() if "." in audio.filename else ""
        if ext not in {"webm", "wav", "mp3", "m4a", "ogg", "mp4"}:
            return jsonify(error="Unsupported audio format."), 400
        audio_name = f"{kid}.{ext}"
        audio.save(UPLOADS / audio_name)
    with conn() as c:
        c.execute("UPDATE knowledge SET status='approved', approved_at=?, audio_filename=COALESCE(?,audio_filename) WHERE id=? AND status='draft'",
                  (now(), audio_name, kid))
    return jsonify(id=kid, status="approved", audio_saved=bool(audio_name))

@app.post("/api/extract")
def extract():
    d = request.get_json(force=True)
    transcript = (d.get("transcript") or "").strip()
    if not transcript:
        return jsonify(error="Transcript is required."), 400
    craft = d.get("craft", "Traditional pottery")
    answers = d.get("answers") or []
    try:
        result = ollama_extract(craft, d.get("language", "hi-IN"), transcript, answers)
        required = {"title", "materials", "steps", "precautions", "unknowns"}
        if not isinstance(result, dict) or not required.issubset(result):
            raise ValueError("Local model returned an incomplete guide.")
        return jsonify(result=result, mode="ollama_local")
    except Exception as e:
        # The workflow remains usable; no model call blocks interview capture.
        return jsonify(result=fallback_guide(craft, transcript, answers), mode="deterministic",
                       note="Local AI extraction unavailable or timed out. The transcript and answers are preserved verbatim.")

@app.get("/api/knowledge")
def library():
    q = request.args.get("q", "").strip()
    with conn() as c:
        if q:
            x = f"%{q}%"
            rows = c.execute("""SELECT * FROM knowledge WHERE status='approved'
                AND (craft LIKE ? OR title LIKE ? OR artisan LIKE ? OR materials LIKE ? OR steps LIKE ? OR precautions LIKE ?)
                ORDER BY approved_at DESC""", (x, x, x, x, x, x)).fetchall()
        else:
            rows = c.execute("SELECT * FROM knowledge WHERE status='approved' ORDER BY approved_at DESC").fetchall()
    return jsonify([asdict(r) for r in rows])

@app.get("/api/knowledge/<kid>")
def get_guide(kid):
    with conn() as c:
        row = c.execute("SELECT * FROM knowledge WHERE id=? AND status='approved'", (kid,)).fetchone()
    return (jsonify(asdict(row)), 200) if row else (jsonify(error="Approved guide not found."), 404)

@app.post("/api/ask")
def ask():
    q = (request.get_json(force=True).get("question") or "").strip()
    if not q:
        return jsonify(error="Question required."), 400
    with conn() as c:
        docs = [asdict(x) for x in c.execute("SELECT * FROM knowledge WHERE status='approved'").fetchall()]
    if not docs:
        return jsonify(answer="This information has not been documented in the approved artisan library. I won't invent an answer.", sources=[], mode="no_data")
    terms = [w.lower() for w in q.split() if len(w) > 2]
    scored = []
    for doc in docs:
        qa = " ".join(f"{x.get('question','')} {x.get('answer','')}" for x in doc.get("answers", []))
        corpus = " ".join([doc["title"], doc["craft"], doc["materials"], doc["steps"], doc["precautions"], qa]).lower()
        score = sum(1 for term in terms if term in corpus)
        if score:
            scored.append((score, doc))
    if not scored:
        return jsonify(answer="This information has not been documented in the approved artisan library. I won't invent an answer.", sources=[], mode="no_match")
    doc = sorted(scored, key=lambda x: x[0], reverse=True)[0][1]
    answer_parts = [doc.get("steps", "")]
    relevant = [x for x in doc.get("answers", []) if x.get("answer")]
    if relevant:
        answer_parts.append("Artisan interview notes:\n" + "\n".join(f"{x['question']}\n{x['answer']}" for x in relevant))
    return jsonify(answer="\n\n".join(x for x in answer_parts if x).strip(),
                   sources=[{"id": doc["id"], "title": doc["title"], "artisan": doc["artisan"]}],
                   mode="approved_record_match")

@app.get("/media/<filename>")
def media(filename):
    return send_from_directory(UPLOADS, filename)

init()
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")),
            debug=os.getenv("FLASK_DEBUG", "0") == "1")
