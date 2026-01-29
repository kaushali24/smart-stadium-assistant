#!/usr/bin/env python
"""
Implement Group Seat Booking - Automated Patch
"""

def apply_group_booking():
    file_path = 'd:/documents/projects/Indoor_Stadium_Agent/agent_graph.py'
    
    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    # Find the seat booking section
    # Look for "# Payment & Confirmation" in seat booking
    insert_idx = None
    for i, line in enumerate(lines):
        if "# Payment & Confirmation" in line and i > 300 and i < 400:
            # Check if we're in seat booking section
            if "seat" in ''.join(lines[max(0,i-50):i]).lower():
                insert_idx = i
                break
    
    if not insert_idx:
        print("❌ Could not find seat booking payment section")
        return False
    
    # Insert seat quantity logic BEFORE payment
    quantity_code = '''        # === SEAT QUANTITY (Group Booking) ===
        seat_quantity = state.get("seat_quantity", None)
        
        if not seat_quantity:
            # Check if user mentioned quantity
            import re
            qty_match = re.search(r'(\\d+)\\s*seats?', query_lower)
            
            if qty_match:
                seat_quantity = int(qty_match.group(1))
                if seat_quantity < 1 or seat_quantity > 10:
                    return {"messages": [AIMessage(content="ℹ️ Please book 1-10 seats at a time.")]}
            else:
                # Prompt for quantity
                qty_prompt = f"""**{match_data['name']} - {selected_category} Seats**

**How many seats?** (1-10)

Examples: "5 seats", "just 1", "3"
"""
                return {"messages": [AIMessage(content=qty_prompt)],
                        "booking_type": "seat",
                        "selected_match_id": selected_match_id,
                        "selected_category": selected_category}
        
'''
    
    lines.insert(insert_idx, quantity_code)
    
    # Now find and update the pricing line
    for i, line in enumerate(lines[insert_idx:insert_idx+20], start=insert_idx):
        if 'price = match_data' in line and 'prices' in line:
            # Replace with group-aware pricing
            lines[i] = '''        unit_price = match_data['prices'].get(selected_category, 600)
        total_price = unit_price * seat_quantity
        
        # Check group capacity
        available_seats = match_data["capacity"] - match_data["booked"]
        if available_seats < seat_quantity:
            return {"messages": [AIMessage(content=f"""❌ Not enough seats

**Requested**: {seat_quantity}
**Available**: {available_seats} {selected_category} seats

Book {available_seats} instead?
""")]}
        
        price = total_price  # For backward compatibility
'''
            break
    
    # Update confirmation message
    for i, line in enumerate(lines):
        if '**Seat Booking Confirmed!**' in line:
            # Find the msg = f""" line
            msg_start = None
            for j in range(max(0, i-5), i+2):
                if 'msg = f"""' in lines[j]:
                    msg_start = j
                    break
            
            if msg_start:
                # Replace confirmation message
                new_msg = '''        # Group-aware confirmation
        if seat_quantity > 1:
            seats_text = f"{seat_quantity} × {selected_category} Seats"
        else:
            seats_text = f"1 × {selected_category} Seat"
        
        msg = f"""✅ **Seat Booking Confirmed!**

🎫 **{seats_text}**
📅 **Match**: {match_data['name']}
💰 **Total**: {total_price} LKR ({seat_quantity} × {unit_price} LKR)
💳 **Balance**: {new_balance} LKR

🆔 **Ticket ID**: {new_fan_id}

{"**GROUP TICKET**: Admits " + str(seat_quantity) + " people" if seat_quantity > 1 else "Show at entrance"}
'''
                # Find end of msg
                msg_end = msg_start
                for j in range(msg_start, min(len(lines), msg_start + 15)):
                    if '"""' in lines[j] and j > msg_start:
                        msg_end = j
                        break
                
                # Replace
                lines[msg_start:msg_end+1] = [new_msg + '"""\n']
                break
    
    # Update QR generation
    for i, line in enumerate(lines):
        if 'booking_context = {' in line and i > 350:
            # Look for this specific context in seat booking
            for j in range(i, min(len(lines), i+10)):
                if '"match_id"' in lines[j]:
                    # Found it, update the dict
                    context_new = '''        booking_context = {
            "match_id": selected_match_id,
            "match_name": match_data['name'],
            "category": selected_category,
            "seat_count": seat_quantity,
            "unit_price": unit_price,
            "total_price": total_price,
            "booking_type": "group_seat" if seat_quantity > 1 else "single_seat",
            "zone": "Main Hall" if "Main Hall" in match_data['name'] else "East Wing"
        }
'''
                    # Find closing brace
                    brace_end = j
                    for k in range(j, min(len(lines), j+10)):
                        if '}' in lines[k]:
                            brace_end = k
                            break
                    
                    lines[i:brace_end+1] = [context_new]
                    break
            break
    
    # Write back
    with open(file_path, 'w', encoding='utf-8') as f:
        f.writelines(lines)
    
    print("✅ Applied group seat booking")
    return True

if __name__ == '__main__':
    print("🔧 Applying Group Seat Booking...")
    success = apply_group_booking()
    
    if success:
        print("\n✅ DONE! Group booking is now active.")
        print("\nTest it:")
        print("1. Say 'Book seats for Match A'")
        print("2. Pick category")
        print("3. System asks 'How many seats?'")
        print("4. Say '5 seats'")
        print("5. Group booking confirmed!")
    else:
        print("\n⚠️  Automated patch failed. Use manual guide instead.")
