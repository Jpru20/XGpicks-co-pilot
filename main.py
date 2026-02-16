import functions_framework
import psycopg2
from psycopg2.extras import RealDictCursor
import os
import json
import re

def parse_spread(spread_str):
    if not spread_str: return None
    if 'PK' in spread_str.upper(): return 0.0
    try:
        matches = re.findall(r'-?\d+\.?\d*', spread_str)
        if matches: return float(matches[-1])
        return None
    except: return None

@functions_framework.http
def get_matchup_analysis(request):
    request_json = request.get_json(silent=True)
    request_args = request.args
    
    team_name = request_json.get('team_name') if request_json else request_args.get('team_name')
    if not team_name:
        return json.dumps({"error": "Please provide a team_name."}), 400

    # Clean the input (remove extra spaces)
    clean_name = team_name.strip()

    try:
        conn = psycopg2.connect(os.environ["DATABASE_URL"])
    except Exception as e:
        return json.dumps({"error": f"Database connection failed: {str(e)}"}), 500

    # UPDATED QUERY: Use ILIKE for case-insensitive partial matching
    query = """
        SELECT
            game_id, home_team, away_team, date,
            predicted_winner, predicted_spread, 
            consensus_spread, spread, confidence,
            predicted_total, total
        FROM "predictions_2.0"
        WHERE (home_team ILIKE %s OR away_team ILIKE %s)
        ORDER BY date DESC LIMIT 1;
    """

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Add wildcards (%) to search for the name ANYWHERE in the string
            # e.g. "Lakers" becomes "%Lakers%"
            search_param = f"%{clean_name}%"
            
            cur.execute(query, (search_param, search_param))
            row = cur.fetchone()
            
            if row:
                model_fair_value = parse_spread(row['consensus_spread'])
                book_line = parse_spread(row['spread'])
                edge_value = 0.0
                internal_grade = "Standard Value"

                if model_fair_value is not None and book_line is not None:
                    edge_value = abs(model_fair_value - book_line)
                    if edge_value > 4.0:
                        internal_grade = "HIGH CONFIDENCE (Whale Play)"
                    elif edge_value >= 2.0:
                        internal_grade = "Moderate Value"
                    else:
                        internal_grade = "Lean / Thin Value"

                response_data = {
                    "found": True,
                    "game": f"{row['home_team']} vs {row['away_team']}",
                    "recommendation": {
                        "bet_on": row['predicted_spread'], 
                        "calculated_edge": f"{edge_value:.1f} points",
                        "internal_grade": internal_grade,
                        "db_confidence": row['confidence']
                    },
                    "math_breakdown": {
                        "our_fair_line": row['consensus_spread'], 
                        "sportsbook_line": row['spread']
                    }
                }
            else:
                response_data = {"found": False, "message": f"No predictions found for {team_name}."}

        conn.close()
        return json.dumps(response_data, default=str), 200, {'Content-Type': 'application/json'}

    except Exception as e:
        return json.dumps({"error": str(e)}), 500
