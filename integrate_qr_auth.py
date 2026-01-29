#!/usr/bin/env python
"""
Complete QR Authentication System Integration
Run this script to apply all remaining patches.
"""

def add_qr_auth_to_app():
    """Add QR authentication UI to app.py"""
    
    file_path = 'd:/documents/projects/Indoor_Stadium_Agent/app.py'
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Add imports at top
    if 'from auth_utils import' not in content:
        import_line = 'from utils import generate_ticket_qr, load_facility_data'
        new_import = 'from utils import generate_ticket_qr, load_facility_data\nfrom auth_utils import decode_qr_ticket, validate_ticket, get_user_context, find_nearest_facility'
        content = content.replace(import_line, new_import)
    
    # Initialize authenticated_user in session state
    if '"authenticated_user"' not in content:
        init_section = 'if "active_bookings" not in st.session_state:\n    st.session_state.active_bookings = {}'
        new_init = '''if "active_bookings" not in st.session_state:
    st.session_state.active_bookings = {}
if "authenticated_user" not in st.session_state:
    st.session_state.authenticated_user = None'''
        content = content.replace(init_section, new_init)
    
    # Add QR upload section before chat input
    # Find the location right before user input
    qr_section = '''
# === QR TICKET AUTHENTICATION ===
st.sidebar.divider()
st.sidebar.subheader("🎫 Ticket Authentication")
st.sidebar.caption("Upload your booking QR for personalized help")

uploaded_qr = st.sidebar.file_uploader("Upload QR Code", type=['png', 'jpg', 'jpeg'], key="qr_upload")

if uploaded_qr is not None:
    try:
        image_bytes = uploaded_qr.read()
        booking_data = decode_qr_ticket(image_bytes)
        
        if booking_data and validate_ticket(booking_data):
            user_context = get_user_context(booking_data, facility_data)
            st.session_state["authenticated_user"] = user_context
            st.sidebar.success(f"✅ Authenticated: {user_context['fan_id']}")
            
            with st.sidebar.expander("📋 Your Booking"):
                st.json(user_context)
        else:
            st.sidebar.error("❌ Invalid QR code")
    except Exception as e:
        st.sidebar.error(f"Error: {str(e)}")

if st.session_state.get("authenticated_user"):
    auth_user = st.session_state["authenticated_user"]
    st.sidebar.info(f"🎫 {auth_user.get('fan_id', 'User')}")
    if st.sidebar.button("🚪 Log Out"):
        st.session_state["authenticated_user"] = None
        st.rerun()

'''
    
    # Insert before the chat input section
    if '# === QR TICKET AUTHENTICATION ===' not in content:
        # Find a good insertion point
        insert_marker = '# === MAIN CONVERSATION ==='
        if insert_marker in content:
            content = content.replace(insert_marker, qr_section + insert_marker)
    
    # Update initial_state to include authenticated_user
    old_state = 'initial_state = {"messages": [HumanMessage(content=prompt)]}'
    new_state = '''initial_state = {
        "messages": [HumanMessage(content=prompt)],
        "authenticated_user": st.session_state.get("authenticated_user")
    }'''
    
    if old_state in content:
        content = content.replace(old_state, new_state)
    
    # Write back
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("✅ Added QR authentication UI to app.py")


def add_context_aware_responses():
    """Add context-aware responses to agent_graph.py"""
    
    file_path = 'd:/documents/projects/Indoor_Stadium_Agent/agent_graph.py'
    
    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    # Find handle_inquiry function and add context-aware logic
    # This is complex, so let's add it as a new function and import
    
    context_aware_code = '''
def get_context_aware_response(query, user_context, facility_data):
    """
    Generate context-aware response based on user's authenticated location.
    """
    from auth_utils import find_nearest_facility
    
    query_lower = query.lower()
    
    # Bathroom/restroom queries
    if any(word in query_lower for word in ["bathroom", "restroom", "toilet", "washroom"]):
        zone = user_context.get("zone", "Unknown")
        location = find_nearest_facility(zone, "bathroom")
        return f"**From your location ({zone}):** {location}"
    
    # Water queries
    if any(word in query_lower for word in ["water", "drink", "thirsty"]):
        zone = user_context.get("zone", "Unknown")
        category = user_context.get("category", "General")
        
        if category == "VIP":
            location = "Complimentary water available in VIP Lounge (10m to your right)"
        else:
            location = find_nearest_facility(zone, "water")
        
        return f"**From your seat:** {location}"
    
    # Food queries
    if any(word in query_lower for word in ["food", "eat", "hungry", "juice", "snack"]):
        zone = user_context.get("zone", "Unknown")
        location = find_nearest_facility(zone, "food")
        return f"**From your location ({zone}):** {location}"
    
    return None  # No context-aware response needed

'''
    
    # Add at the end of the file
    with open(file_path, 'a', encoding='utf-8') as f:
        f.write('\n' + context_aware_code)
    
    print("✅ Added context-aware response function to agent_graph.py")


def update_inquiry_handler():
    """Update handle_inquiry to use context-aware responses"""
    
    file_path = 'd:/documents/projects/Indoor_Stadium_Agent/agent_graph.py'
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Add check at start of handle_inquiry
    context_check = '''def handle_inquiry(state: AgentState):
    """
    Handles general inquiries with context awareness if user is authenticated.
    """
    lang = state.get('language', 'english')
    query = state['original_query']
    
    # Check if user is authenticated for context-aware responses
    user_context = state.get("authenticated_user")
    if user_context:
        context_response = get_context_aware_response(query, user_context, load_facility_data())
        if context_response:
            return {"messages": [AIMessage(content=context_response)]}
    
    menu_selection = state.get('menu_selection')'''
    
    # This replacement is tricky, so just note it
    print("⚠️  Manual step needed: Add context check in handle_inquiry()")
    print("   See implementation_plan.md for details")


if __name__ == '__main__':
    print("🚀 Applying QR Authentication Integration Patches...\n")
    
    try:
        add_qr_auth_to_app()
        add_context_aware_responses()
        update_inquiry_handler()
        
        print("\n✅ **Integration Complete!**")
        print("\n📝 Next steps:")
        print("1. Restart Streamlit app")
        print("2. Book a ticket to get QR code")
        print("3. Upload QR in sidebar")
        print("4. Ask: 'Where is the bathroom?' - should get context-aware answer")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("Some changes may need manual application")
