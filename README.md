# XGpicks Co-pilot 🤖

An AI-powered sports betting assistant that connects to the XGpicks database to find edges, track bankroll, and auto-grade bets using natural language.

## Features

- **🧠 Database Scanner:** Scans the daily board for "High Confidence" plays and calculates edges (Model vs. Vegas).
- **🗣️ Natural Language Betting:** Place bets naturally ("Put 50 on the Lakers") or simply agree with recommendations ("Let's do that").
- **✅ Auto-Grading:** Asks "Did I win?" to settle pending bets based on real-time database results.
- **💰 Bankroll Management:** Tracks your balance, wins/losses, and ROI automatically in `session.json`.
- **🔎 Reality Check:** Verifies database findings with live Google Search for injury reports and news.

## Setup

### 1. Prerequisites
- Python 3.8+
- A Google Cloud Project with the Gemini API enabled.

### 2. Installation
Clone the repo and install dependencies:
```bash
git clone [https://github.com/YOUR_USERNAME/xgpicks-copilot.git](https://github.com/YOUR_USERNAME/xgpicks-copilot.git)
cd xgpicks-copilot
pip install -r requirements.txt
