#!/usr/bin/env python
"""Fix state persistence for booking continuation"""

file_path = 'd:/documents/projects/Indoor_Stadium_Agent/app.py'

with open(file_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find where we construct initial_state
for i, line in enumerate(lines):
    if 'initial_state = {' in line and 'HumanMessage' in lines[i+1]:
        # Found it - now we need to add booking state from session
        # Insert after authenticated_user line
        for j in range(i, min(len(lines), i+10)):
            if '"authenticated_user"' in lines[j]:
                # Add resource_id, booking_date, etc from session
                indent = '        '
                additions = [
                    f'{indent}"resource_id": st.session_state.get("resource_id"),\n',
                    f'{indent}"booking_date": st.session_state.get("booking_date"),\n',
                    f'{indent}"booking_start_hour": st.session_state.get("booking_start_hour"),\n',
                    f'{indent}"booking_duration": st.session_state.get("booking_duration"),\n',
                    f'{indent}"selected_match_id": st.session_state.get("selected_match_id"),\n',
                    f'{indent}"selected_category": st.session_state.get("selected_category"),\n',
                ]
                # Insert after authenticated_user line
                lines[j+1:j+1] = additions
                break
        break

# Also need to save these values after result
for i, line in enumerate(lines):
    if 'result = graph_app.invoke(initial_state)' in line:
        # After this, we need to save state
        # Find the section where we handle result
        insert_point = None
        for j in range(i+1, min(len(lines), i+20)):
            if 'if "messages" in result' in lines[j]:
                # Insert state saving before this
                insert_point = j
                break
        
        if insert_point:
            state_save = '''        # Save booking state for continuation
        for key in ['resource_id', 'booking_date', 'booking_start_hour', 
                    'booking_duration', 'selected_match_id', 'selected_category']:
            if key in result:
                st.session_state[key] = result[key]
        
'''
            lines.insert(insert_point, state_save)
        break

with open(file_path, 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("✅ Fixed state persistence for booking continuation")
print("Now resource_id and other booking state will persist between turns!")
