#!/usr/bin/env python
"""Apply date-aware booking patches to agent_graph.py"""

def apply_date_patches():
    file_path = 'd:/documents/projects/Indoor_Stadium_Agent/agent_graph.py'
    
    # Read file
    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    # Find the line with "import re" around line 443
    import_line_idx = None
    for i, line in enumerate(lines):
        if i > 430 and i < 450 and 'import re' in line and 'time_match' in lines[i+1]:
            import_line_idx = i
            break
    
    if not import_line_idx:
        print("Could not find import location")
        return False
    
    # Insert date parsing code after "import re"
    date_code = [
        "    from datetime import datetime\n",
        "    from date_utils import parse_booking_date, has_date_keyword\n",
        "    \n",
        "    # Get persisted booking parameters\n",
        "    selected_date = state.get('booking_date', None)\n",
        "    \n",
        "    # DATE PARSING\n",
        "    if has_date_keyword(query) and not selected_date:\n",
        "        date_str, date_display, error = parse_booking_date(query)\n",
        "        if error:\n",
        "            return {'messages': [AIMessage(content=f'📅 {error}\\n\\nPlease specify like:\\n- \\'January 24\\'\\n- \\'tomorrow\\'\\n- \\'next Friday\\'\\n- \\'24th\\'')]}\n",
        "        selected_date = date_str\n",
        "    \n",
        "    # Default to today\n",
        "    if not selected_date:\n",
        "        selected_date = datetime.now().strftime('%Y-%m-%d')\n",
        "    \n",
        "    date_obj = datetime.strptime(selected_date, '%Y-%m-%d')\n",
        "    date_display = date_obj.strftime('%A, %B %d, %Y')\n",
        "    \n",
    ]
    
    # Insert after "import re" line
    lines[import_line_idx+1:import_line_idx+1] = date_code
    
    # Write back
    with open(file_path, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    
    print(f"Successfully added date parsing at line {import_line_idx}")
    return True

if __name__ == '__main__':
    apply_date_patches()
