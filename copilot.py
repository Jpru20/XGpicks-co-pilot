import json, os, requests, google.auth, re
from google.auth.transport.requests import Request as GoogleRequest
from google import genai
from google.genai import types
from datetime import datetime

# --- 1. SESSION MANAGER ---
class SessionManager:
    def __init__(self, filename="session.json"):
        self.filename = filename
        self.data = self.load_session()

    def load_session(self):
        if os.path.exists(self.filename):
            with open(self.filename, 'r') as f: 
                d = json.load(f)
                if "pending_reco" not in d: d["pending_reco"] = None
                return d
        return {"balance": 1000.0, "strategy": "Moderate", "history": [], "pending_reco": None}

    def save_session(self):
        with open(self.filename, 'w') as f: json.dump(self.data, f, indent=4)

    def reset_session(self):
        self.data = {"balance": 1000.0, "strategy": "Moderate", "history": [], "pending_reco": None}
        self.save_session()
        return "🔄 SYSTEM RESET: Bankroll restored to $1,000."

    def set_pending_reco(self, reco: dict):
        self.data["pending_reco"] = reco
        self.save_session()

    def clear_pending_reco(self):
        self.data["pending_reco"] = None
        self.save_session()

    def log_bet(self, team, stake, odds=-110, market="spread", line=None, game_id=None):
        try: s_val = float(str(stake).replace('$','').replace(',',''))
        except: s_val = 0.0
        
        entry = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "team": team, "market": market, "line": line, "game_id": game_id,
            "stake": s_val, "odds": int(odds), "status": "Pending"
        }
        self.data["history"].append(entry)
        self.save_session()
        line_txt = f" {line}" if line is not None else ""
        return f"✅ SUCCESS: Logged ${s_val:.2f} on {team}{line_txt}. Remaining Balance: ${self.data['balance']:.2f}"

    def get_report(self):
        wins = len([b for b in self.data["history"] if b["status"] == "Win"])
        loss = len([b for b in self.data["history"] if b["status"] == "Loss"])
        return f"📊 STATUS: Balance: ${self.data['balance']:.2f} | Record: {wins}W-{loss}L"

session = SessionManager()

# --- 2. API SETUP ---
PROJECT_ID, LOCATION, MODEL_ID = "xgpicks-server", "us-central1", "gemini-2.0-flash"
client = genai.Client(vertexai=True, project=PROJECT_ID, location=LOCATION)

def get_matchup_analysis(team_name: str):
    print(f"[System] 🔍 Checking Database for '{team_name}'...")
    creds, _ = google.auth.default()
    creds.refresh(GoogleRequest())
    try:
        r = requests.post(
            "https://get-matchup-analysis-5honwfjcaa-uc.a.run.app",
            json={"team_name": team_name},
            headers={"Authorization": f"Bearer {creds.id_token}"}
        )
        data = r.json()
        print(f"[System] 📊 DB Response: {str(data)[:100]}...") 
        return data
    except Exception as e: return {"error": str(e)}

def get_board(date: str = None):
    if not date or "today" in date.lower(): date = datetime.now().strftime("%Y-%m-%d")
    print(f"[System] 🔍 Fetching Full Board for {date}...")
    
    creds, _ = google.auth.default()
    creds.refresh(GoogleRequest())
    try:
        payload = {"date": date, "team_name": "all"}
        r = requests.post(
            "https://get-matchup-analysis-5honwfjcaa-uc.a.run.app",
            json=payload,
            headers={"Authorization": f"Bearer {creds.id_token}"}
        )
        data = r.json()
        print(f"[System] 📊 DB Response: {str(data)[:150]}...")
        return data
    except Exception as e: return {"error": str(e)}

# --- HELPERS ---
def is_confirmation(text):
    return any(p in text.lower() for p in ["do it", "place it", "bet it", "tail", "yes", "ok"])

def parse_bet_slip(text):
    m = re.search(r"BET_SLIP\s*=\s*(\{.*\}|null)", text, re.DOTALL)
    if m and m.group(1) != "null":
        try: return json.loads(m.group(1))
        except: return None
    return None

# --- 3. LOGIC ENGINE ---
def run_copilot(user_input):
    system_message = ""

    # A. SETTLEMENT
    if re.search(r"\b(did i win|grade|settle)\b", user_input.lower()):
        pass 

    # B. CONFIRMATION
    elif is_confirmation(user_input) and session.data.get("pending_reco"):
        reco = session.data["pending_reco"]
        system_message = session.log_bet(reco.get("team"), reco.get("stake"), reco.get("odds"), reco.get("market"), reco.get("line"))
        session.clear_pending_reco()

    # C. EXPLICIT BET
    elif "place" in user_input.lower() or "log" in user_input.lower():
        m = re.search(r"\$?(\d+) on (.+)", user_input, re.IGNORECASE)
        if m: system_message = session.log_bet(m.group(2).strip(), m.group(1))

    # D. STATUS
    elif "balance" in user_input.lower(): system_message = session.get_report()
    elif "reset" in user_input.lower(): system_message = session.reset_session()

    # E. TOOL SELECTION
    if not system_message:
        action_config = types.GenerateContentConfig(
            tools=[get_matchup_analysis, get_board],
            system_instruction="""
            You are a Tool Selector.
            1. If user asks for 'BEST BET', 'BOARD', or 'GAMES TODAY', call get_board(date='today').
            2. If user mentions a specific team, call get_matchup_analysis(team_name='Team').
            """
        )
        try:
            res1 = client.models.generate_content(model=MODEL_ID, contents=user_input, config=action_config)
            if res1.candidates[0].content.parts:
                for part in res1.candidates[0].content.parts:
                    if part.function_call:
                        fn = part.function_call
                        if fn.name == "get_matchup_analysis":
                            api_res = get_matchup_analysis(fn.args["team_name"])
                            system_message = f"DB_DATA_FOUND: {json.dumps(api_res)}"
                        elif fn.name == "get_board":
                            api_res = get_board(fn.args.get("date"))
                            system_message = f"DB_DATA_FOUND: {json.dumps(api_res)}"
        except Exception as e:
            system_message = f"SYSTEM ERROR: {e}"
            print(f"[Error Debug]: {e}")

    # PASS 2: HANDICAPPER (Strict Anti-Hallucination)
    search_config = types.GenerateContentConfig(
        tools=[types.Tool(google_search=types.GoogleSearch())],
        system_instruction=f"""
        You are the XGpicks Senior Handicapper.
        Bankroll: ${session.data['balance']}

        YOUR GOLDEN RULES:
        1. **SOURCE OF TRUTH:** The 'SYSTEM OUTPUT' is your ONLY reality.
           - If 'SYSTEM OUTPUT' has 1 game (e.g. UT Rio Grande), you ONLY know about that 1 game.
           - DO NOT invent "Baylor" or "Lakers" or any other game not in the input.
           - If 'SYSTEM OUTPUT' is empty/error, say "No games found in the database."
        
        2. **NO RAW JSON DUMPS:** Never output a code block of JSON as your main answer. Speak in natural English.

        3. **THE ALGORITHM:**
           - Look for 'consensus_spread' and 'spread' in the SYSTEM OUTPUT.
           - Calculate Edge = abs(consensus_spread - spread).
           - Find the game with the biggest Edge.
           - Use Google Search to check that *specific* game for injuries/news.

        4. **FINAL OUTPUT:**
           - State the Best Bet clearly (Team, Spread, Edge).
           - Provide your reasoning.
           - End with: BET_SLIP={{"team": "...", "line": ..., ...}}
        """
    )
    
    final_res = client.models.generate_content(
        model=MODEL_ID,
        contents=f"User: {user_input}\nSYSTEM OUTPUT: {system_message}",
        config=search_config
    )

    slip = parse_bet_slip(final_res.text)
    if slip: session.set_pending_reco(slip)

    return final_res.text

# --- 4. LOOP ---
print("---------------------------------------------------------")
print(f"🤖 XGpicks Co-pilot: REALITY CHECK MODE")
print("---------------------------------------------------------")

while True:
    u_in = input("\nYou: ")
    if u_in.lower() in ["quit", "exit"]: break
    try:
        print(f"Co-pilot: {run_copilot(u_in)}")
    except Exception as e: print(f"[Error]: {e}")
