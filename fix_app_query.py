#!/usr/bin/env python
"""Fix missing original_query in app.py"""

file_path = 'd:/documents/projects/Indoor_Stadium_Agent/app.py'

with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Find and replace initial_state definition
old = '''    initial_state = {
        "messages": [HumanMessage(content=prompt)],
        "authenticated_user": st.session_state.get("authenticated_user")
    }'''

new = '''    initial_state = {
        "messages": [HumanMessage(content=prompt)],
        "original_query": prompt,
        "authenticated_user": st.session_state.get("authenticated_user")
    }'''

if old in content:
    content = content.replace(old, new)
    
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("✅ Fixed: Added original_query to initial_state")
else:
    print("ℹ️ Could not find exact match, trying alternative...")
    # Try a more flexible match
    import re
    pattern = r'initial_state = \{\s*"messages": \[HumanMessage\(content=prompt\)\]'
    if re.search(pattern, content):
        # Just add original_query after messages
        content = re.sub(
            r'("messages": \[HumanMessage\(content=prompt\)\],)',
            r'\1\n        "original_query": prompt,',
            content
        )
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(content)
        print("✅ Fixed with regex replacement")
    else:
        print("❌ Could not find pattern")
