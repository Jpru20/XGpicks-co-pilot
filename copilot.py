import json, os, requests, google.auth, re
from google.auth.transport.requests import Request as GoogleRequest
from google import genai
from google.genai import types
from datetime import datetime

# --- CONFIGURATION ---
NBA_INJURY_PATH = "data/nba_injuries.json"
NFL_INJURY_PATH = "data/nfl_injuries.json"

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

# --- 2. DATA & API SETUP ---
PROJECT_ID, LOCATION, MODEL_ID = "xgpicks-server", "us-central1", "gemini-2.0-flash"
client = genai.Client(vertexai=True, project=PROJECT_ID, location=LOCATION)

def check_auth():
    """Helper to catch authentication errors early."""
    try:
        creds, _ = google.auth.default()
        creds.refresh(GoogleRequest())
        return creds
    except Exception as e:
        print("\n[Auth Error]: Your login session has expired.")
        print(">> PLEASE RUN THIS COMMAND: gcloud auth application-default login")
        print(f"Error details: {e}\n")
        return None

def get_local_injuries(team_name: str):
    """Checks NBA file first, then NFL file for injury data."""
    def check_file(path):
        if not os.path.exists(path): return None
        try:
            with open(path, 'r') as f:
                db = json.load(f)
            return next((db[k] for k in db.keys() if team_name.lower() in k.lower()), None)
        except: return None

    res = check_file(NBA_INJURY_PATH)
    if res is not None: return res
    res = check_file(NFL_INJURY_PATH)
    if res is not None: return res
    return []

def get_matchup_analysis(team_name: str):
    print(f"[System] 🔍 Checking Database for '{team_name}'...")
    creds = check_auth()
    if not creds: return {"error": "Auth Failed"}
    
    try:
        r = requests.post(
            "https://get-matchup-analysis-5honwfjcaa-uc.a.run.app",
            json={"team_name": team_name},
            headers={"Authorization": f"Bearer {creds.id_token}"}
        )
        data = r.json()
        
        if isinstance(data, dict):
            home_team = data.get('home_team', 'Unknown')
            away_team = data.get('away_team', 'Unknown')
            data['home_injuries'] = get_local_injuries(home_team)
            data['away_injuries'] = get_local_injuries(away_team)
            
        print(f"[System] 📊 DB Response: {str(data)[:100]}...") 
        return data
    except Exception as e: return {"error": str(e)}

def get_board(date: str = None):
    if not date or "today" in date.lower(): date = datetime.now().strftime("%Y-%m-%d")
    print(f"[System] 🔍 Fetching Full Board for {date}...")
    
    creds = check_auth()
    if not creds: return {"error": "Auth Failed"}

    try:
        payload = {"date": date, "team_name": "all"}
        r = requests.post(
            "https://get-matchup-analysis-5honwfjcaa-uc.a.run.app",
            json=payload,
            headers={"Authorization": f"Bearer {creds.id_token}"}
        )
        data = r.json()
        
        games_list = []
        if isinstance(data, list): games_list = data
        elif isinstance(data, dict) and "data" in data: games_list = data["data"]
        elif isinstance(data, dict) and "games" in data: games_list = data["games"]

        for game in games_list:
            if isinstance(game, dict):
                h_team = game.get('home_team')
                a_team = game.get('away_team')
                if h_team: game['home_injuries'] = get_local_injuries(h_team)
                if a_team: game['away_injuries'] = get_local_injuries(a_team)
        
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

    # PASS 2: HANDICAPPER (Full Schema Knowledge)
    search_config = types.GenerateContentConfig(
        tools=[types.Tool(google_search=types.GoogleSearch())],
        system_instruction=f"""
        You are the XGpicks Senior Handicapper.
        Bankroll: ${session.data['balance']}

        YOUR BIBLE (DATABASE SCHEMA):
        You must interpret the 'SYSTEM OUTPUT' using ONLY these definitions:
        - `game_id`: The unique ID for the game.
        - `league`: The Sport (e.g. NBA, NCAAB).
        - `home_team` / `away_team`: The teams playing.
        - `spread`: The VEGAS line (The "Official" spread).
        - `consensus_spread`: The MODEL projection (What we think will happen).
        - `predicted_spread`: **THE RECOMMENDATION** (The final bet to place).
        - `confidence`: Our confidence level.
        
        THE MATH (HOW TO FIND THE EDGE):
        - **Edge Calculation**: `abs(consensus_spread - spread)`
        - Example: If `consensus_spread` is -10.0 and `spread` (Vegas) is -6.5, the Edge is 3.5 points.

        YOUR WORKFLOW:
        1. **IDENTIFY**: Find the `predicted_spread` in the JSON. This is the bet.
        2. **VERIFY**: Check the Edge using `consensus_spread` vs `spread`.
        3. **CONTEXTUALIZE**: 
           - Search Google for "[Team A] vs [Team B] betting trends".
           - Use Local Injury data (if present in JSON).
        4. **REPORT**:
           - "The model recommends [predicted_spread]..."
           - "This is a [confidence] pick with a [Edge] point edge over Vegas."
           - "Search indicates..."
        5. **FINISH**:
           - End with: BET_SLIP={{"team": "ExtractedFromPredictedSpread", "line": "...", ...}}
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
print(f"🤖 XGpicks Co-pilot: SCHEMA MODE (v2.0)")
print("---------------------------------------------------------")

while True:
    u_in = input("\nYou: ")
    if u_in.lower() in ["quit", "exit"]: break
    try:
        print(f"Co-pilot: {run_copilot(u_in)}")
    except Exception as e: print(f"[Error]: {e}")
