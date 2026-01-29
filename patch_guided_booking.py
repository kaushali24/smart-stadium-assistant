#!/usr/bin/env python
"""
Implement Guided Booking Flow - Automated Patch
"""
import re

def apply_guided_booking():
    file_path = 'd:/documents/projects/Indoor_Stadium_Agent/agent_graph.py'
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # PART 1: Replace availability table display with guided prompts
    old_pattern = r'''if not selected_hour:
        # Show Availability Matrix with selected date
        msg = f""".*?return \{"messages": \[AIMessage\(content=msg\)\], "resource_id": selected_resource_id\}'''
    
    new_code = '''if not selected_hour:
        # GUIDED FLOW: Prompt step-by-step instead of showing full table
        from date_utils import has_date_keyword
        
        # Step 1: If no clear date, ask for it
        if not has_date_keyword(state.get('original_query', '')):
            if selected_date == datetime.now().strftime("%Y-%m-%d"):
                date_prompt = f"""**Ready to book {res_name}!**

📅 **Which date would you like?**

Say:
• "today" for {datetime.now().strftime("%B %d")}
• "tomorrow"
• A specific date like "January 25"

💡 Tip: You can say it all at once: "tomorrow at 2pm for 3 hours"
"""
                return {"messages": [AIMessage(content=date_prompt)], 
                        "resource_id": selected_resource_id}
        
        # Step 2: Have date, ask for time
        time_prompt = f"""**Booking {res_name}**
📅 **Date**: {date_display}

⏰ **What time and for how long?**

Examples:
• "2pm for 3 hours"
• "10:00 for 2 hours"
• "14:00 for 1 hour"
"""
        return {"messages": [AIMessage(content=time_prompt)],
                "resource_id": selected_resource_id,
                "booking_date": selected_date}'''
    
    # Use a simpler replacement strategy
    # Find the section and replace it
    start_marker = "if not selected_hour:"
    section_start = content.find(start_marker)
    
    if section_start == -1:
        print("❌ Could not find 'if not selected_hour:' section")
        return False
    
    # Find the end of this if block (next major section or function)
    # Look for the duration prompt section
    duration_marker = "# Ask for duration if not provided"
    section_end = content.find(duration_marker, section_start)
    
    if section_end == -1:
        print("❌ Could not find end marker")
        return False
    
    # Extract before and after
    before = content[:section_start]
    after = content[section_end:]
    
    # Insert new code
    content = before + new_code + "\n    \n    " + after
    
    # Write back
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("✅ Applied guided booking flow")
    return True

if __name__ == '__main__':
    print("🔧 Applying Guided Booking Flow...")
    success = apply_guided_booking()
    
    if success:
        print("\n✅ DONE! Guided booking is now active.")
        print("\nTest it:")
        print("1. Say 'Book volleyball court'")
        print("2. System will ask for date")
        print("3. Say 'tomorrow'")
        print("4. System will ask for time")
    else:
        print("\n⚠️  Automated patch failed. Use manual guide instead.")
