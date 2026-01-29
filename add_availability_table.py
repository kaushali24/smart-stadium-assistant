#!/usr/bin/env python
"""
Add updated availability table to booking confirmation.
Run this script to apply the enhancement.
"""

import re

file_path = 'd:/documents/projects/Indoor_Stadium_Agent/agent_graph.py'

# Read the file
with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Find and replace the booking confirmation message section
old_pattern = r'msg = f"""✅ \*\*Booking Confirmed!\*\*\r\n\r\n📅 \*\*{res_name}\*\*\r\n⏰ \*\*Time\*\*: {selected_hour}:00 - {end_hour}:00 \({duration_hours} hours\)'

new_code = '''# Generate updated availability table
        availability_table = "\\n| Time | Status |\\n|------|--------|\\n"
        for h in range(8, 22):
            status = get_slot_status(selected_resource_id, h, selected_date)
            if h >= selected_hour and h < end_hour:
                availability_table += f"| {h}:00 | ✅ **BOOKED (You)** |\\n"
            else:
                icon = "✅" if status == "FREE" else "❌" if status == "BOOKED" else "🔧"
                availability_table += f"| {h}:00 | {icon} {status} |\\n"
        
        msg = f"""✅ **Booking Confirmed!**

📅 **{res_name}**
📆 **Date**: {date_display}
⏰ **Time**: {selected_hour}:00 - {end_hour}:00 ({duration_hours} hours)'''

# Simple replacement - add generation code before msg assignment
content = content.replace(
    '        msg = f"""✅ **Booking Confirmed!**',
    '''        # Generate updated availability table
        availability_table = "\\n| Time | Status |\\n|------|--------|\\n"
        for h in range(8, 22):
            status = get_slot_status(selected_resource_id, h, selected_date)
            if h >= selected_hour and h < end_hour:
                availability_table += f"| {h}:00 | ✅ **BOOKED (You)** |\\n"
            else:
                icon = "✅" if status == "FREE" else "❌" if status == "BOOKED" else "🔧"
                availability_table += f"| {h}:00 | {icon} {status} |\\n"
        
        msg = f"""✅ **Booking Confirmed!**'''
)

# Add the availability table to the message
content = content.replace(
    'Your court is reserved! Show your ticket at the entrance.\n"""',
    '''Your court is reserved! Show your ticket at the entrance.

---

📊 **Updated Availability for {date_display}**:
{availability_table}
"""'''
)

# Write back
with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("✅ Successfully added availability table to booking confirmation!")
print("Streamlit will auto-reload. Test by booking a court.")
