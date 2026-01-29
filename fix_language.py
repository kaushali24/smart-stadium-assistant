#!/usr/bin/env python
"""Add language to initial_state"""

file_path = 'd:/documents/projects/Indoor_Stadium_Agent/app.py'

with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Add language to initial_state
old = '''    initial_state = {
        "messages": [HumanMessage(content=prompt)],
        "original_query": prompt,
        "authenticated_user": st.session_state.get("authenticated_user")
    }'''

new = '''    initial_state = {
        "messages": [HumanMessage(content=prompt)],
        "original_query": prompt,
        "language": st.session_state.get("preferred_language", "english"),
        "authenticated_user": st.session_state.get("authenticated_user")
    }'''

if old in content:
    content = content.replace(old, new)
    
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("✅ Added language to initial_state")
else:
    print("❌ Could not find target")
