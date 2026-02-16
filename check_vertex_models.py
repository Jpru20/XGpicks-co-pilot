import vertexai
from vertexai.generative_models import GenerativeModel
import google.auth
import os

# --- CONFIGURATION ---
PROJECT_ID = "xgpicks-server"
LOCATION = "us-central1" # <--- We are testing the Iowa data center

# List of all potential model names to test
CANDIDATE_MODELS = [
    "gemini-2.0-flash",           # The Bleeding Edge
    "gemini-2.0-flash-001",       # The Stable Edge
    "gemini-1.5-flash-002",       # The Newest Flash
    "gemini-1.5-flash-001",       # The Older Flash
    "gemini-1.5-pro-002",         # The Newest Pro
    "gemini-1.5-pro-001",         # The Older Pro
    "gemini-1.0-pro-002",         # The Updated 1.0
    "gemini-1.0-pro-001",         # The Original 1.0
    "gemini-1.0-pro",             # The Universal Alias
    "gemini-pro"                  # The Legacy Alias
]

print(f"📡 Connecting to Vertex AI in {LOCATION}...")

try:
    vertexai.init(project=PROJECT_ID, location=LOCATION)
except Exception as e:
    print(f"❌ CRITICAL: Could not connect to Vertex AI. Error: {e}")
    exit()

print(f"{'MODEL ID':<30} | {'STATUS'}")
print("-" * 50)

available_models = []

for model_id in CANDIDATE_MODELS:
    try:
        # We try to create the model and send a tiny prompt
        model = GenerativeModel(model_id)
        response = model.generate_content("test", stream=False)
        print(f"{model_id:<30} | ✅ AVAILABLE")
        available_models.append(model_id)
    except Exception as e:
        error_str = str(e)
        if "404" in error_str or "not found" in error_str.lower():
            print(f"{model_id:<30} | ❌ NOT FOUND (404)")
        elif "429" in error_str or "quota" in error_str.lower():
            print(f"{model_id:<30} | ⚠️  QUOTA EXCEEDED (Exists but full)")
            available_models.append(model_id) # It exists!
        else:
            print(f"{model_id:<30} | ⚠️  ERROR: {error_str[:50]}...")

print("-" * 50)
if available_models:
    print(f"🎉 BEST MODEL TO USE: {available_models[0]}")
else:
    print("❌ No models found. Try changing LOCATION to 'us-east4' or 'us-west1'.")
