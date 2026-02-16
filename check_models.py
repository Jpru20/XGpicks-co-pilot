import google.generativeai as genai
import os

# 1. Setup
api_key = input("\n🔑 Paste your API Key: ").strip()
genai.configure(api_key=api_key)

print("\n📡 Contacting Google to fetch available models...")

try:
    # 2. List all models
    print(f"{'MODEL NAME':<40} | {'CAPABILITIES'}")
    print("-" * 60)
    
    found_any = False
    for m in genai.list_models():
        if 'generateContent' in m.supported_generation_methods:
            print(f"{m.name:<40} | Text/Chat")
            found_any = True
            
    if not found_any:
        print("❌ No models found that support 'generateContent'.")
        print("   This usually means the API Key is invalid or has no quota.")
        
except Exception as e:
    print(f"\n❌ Error: {e}")
