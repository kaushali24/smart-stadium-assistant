#!/usr/bin/env python
"""Fix intent detection for booking continuation"""

file_path = 'd:/documents/projects/Indoor_Stadium_Agent/agent_graph.py'

with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Add booking context check at the start of detect_intent
old_code = '''    # 1. DETERMINISTIC SAFETY LAYER (High-Recall - HIGHEST PRIORITY)
    if any(word in normalized_input for word in safety_words):
        return {"intent": "safety"}'''

new_code = '''    # 0. BOOKING CONTINUATION CHECK (if user has active booking state)
    if state.get("resource_id") or state.get("selected_match_id") or state.get("booking_date"):
        return {"intent": "booking"}
    
    # 1. DETERMINISTIC SAFETY LAYER (High-Recall - HIGHEST PRIORITY)
    if any(word in normalized_input for word in safety_words):
        return {"intent": "safety"}'''

if old_code in content:
    content = content.replace(old_code, new_code)
    
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("✅ Fixed intent detection for booking continuation")
    print("\nNow when you have an active booking (resource_id set),")
    print("ANY response will be treated as booking continuation!")
else:
    print("❌ Could not find target code")
