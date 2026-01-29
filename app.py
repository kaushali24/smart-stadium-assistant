import streamlit as st
import asyncio
from agent_graph import app as graph_app
from langchain_core.messages import HumanMessage, AIMessage
from utils import generate_ticket_qr, load_facility_data
from auth_utils import decode_qr_ticket, validate_ticket, get_user_context, find_nearest_facility
import pandas as pd

st.set_page_config(page_title="Smart Indoor Stadium Concierge", page_icon="🏟️", layout="wide")

# Load Data
facility_data = load_facility_data()

# Initialize Session State
if "messages" not in st.session_state:
    st.session_state.messages = []
if "active_bookings" not in st.session_state:
    st.session_state.active_bookings = {}
if "authenticated_user" not in st.session_state:
    st.session_state.authenticated_user = None

def show_admin_dashboard(facility_data, session_history):
    st.header("🏟️ Stadium Admin Dashboard")
    
    col1, col2 = st.columns(2)
    
    with col1:
        # 1. Resource Monitor
        st.subheader("Court & Seat Status")
        if 'reservable_resources' in facility_data:
            df = pd.DataFrame(facility_data['reservable_resources']).T
            st.table(df[['name', 'location', 'price_per_hour']])
        else:
            st.warning("No resource data found.")

    with col2:
        # 3. Fan ID Database
        st.subheader("🎟️ Active Fan Sessions")
        st.json(st.session_state.get('active_bookings', {}))

    # 2. Live Safety Alerts
    st.subheader("⚠️ Recent Safety Logs")
    # Filter session history for safety intents (As AIMessage logic)
    safety_logs = [m["content"] for m in session_history if m["role"] == "assistant" and "Safety Alert" in m["content"]]
    if safety_logs:
        for log in safety_logs:
            st.error(log)
    else:
        st.success("No active hazards reported.")
    
    st.divider()

# ============= ADMIN PANEL (SIDEBAR) =============
with st.sidebar:
    st.markdown("### ⚙️ Admin Panel")
    
    # Initialize admin authentication state
    if "admin_authenticated" not in st.session_state:
        st.session_state.admin_authenticated = False
    
    if not st.session_state.admin_authenticated:
        # Login form
        with st.form("admin_login"):
            admin_password = st.text_input("Admin Password", type="password")
            login_btn = st.form_submit_button("Login")
            
            if login_btn:
                # Simple password check (in production, use proper authentication)
                if admin_password == "stadium2024":  # Change this password!
                    st.session_state.admin_authenticated = True
                    st.success("✅ Logged in as Admin")
                    st.rerun()
                else:
                    st.error("❌ Invalid password")
    else:
        # Admin is authenticated - show consolidated dashboard
        st.success("🔓 Admin Mode Active")
        
        if st.button("🚪 Logout", use_container_width=True):
            st.session_state.admin_authenticated = False
            st.rerun()
        
        st.divider()
        
        # Tabbed interface for different admin functions
        admin_tab1, admin_tab2, admin_tab3 = st.tabs(["📅 Matches", "📊 Monitor", "📈 Analytics"])
        
        # ========== TAB 1: MATCH SCHEDULE MANAGEMENT ==========
        with admin_tab1:
            st.markdown("#### Match Schedule Manager")
            
            from admin_utils import get_all_matches, add_match, delete_match, generate_match_id
            
            # Display current matches
            matches = get_all_matches()
            if matches:
                st.markdown(f"**Total Matches:** {len(matches)}")
                for match in matches:
                    with st.expander(f"📅 {match['name']}"):
                        st.write(f"**ID:** `{match['id']}`")
                        st.write(f"**Time:** {match['time']}")
                        st.write(f"**Capacity:** {match['capacity']} seats")
                        st.write(f"**Booked:** {match['booked']} / {match['capacity']}")
                        available = match['capacity'] - match['booked']
                        st.write(f"**Available:** {available} seats")
                        st.write(f"**VIP:** {match['prices']['VIP']} LKR")
                        st.write(f"**General:** {match['prices']['General']} LKR")
                        
                        # Delete button
                        if st.button(f"🗑️ Delete", key=f"del_{match['id']}"):
                            if delete_match(match['id']):
                                st.success(f"Deleted {match['name']}")
                                st.rerun()
                            else:
                                st.error("Failed to delete")
            else:
                st.info("No matches scheduled")
            
            st.divider()
            
            # Add new match form
            with st.expander("➕ Add New Match"):
                with st.form("add_match_form"):
                    new_match_name = st.text_input("Match Name*", 
                        placeholder="e.g., Finals - Volleyball Championship")
                    new_match_time = st.text_input("Time*", 
                        placeholder="e.g., 18:00 or 15:00 (Sunday)")
                    new_match_capacity = st.number_input("Capacity*", 
                        min_value=1, max_value=500, value=50)
                    
                    col1, col2 = st.columns(2)
                    with col1:
                        new_vip_price = st.number_input("VIP Price (LKR)*", 
                            min_value=0, value=2000, step=100)
                    with col2:
                        new_general_price = st.number_input("General Price (LKR)*", 
                            min_value=0, value=600, step=50)
                    
                    submit_match = st.form_submit_button("✅ Add Match")
                    
                    if submit_match:
                        if new_match_name and new_match_time:
                            match_id = generate_match_id()
                            match_data = {
                                "id": match_id,
                                "name": new_match_name,
                                "time": new_match_time,
                                "capacity": new_match_capacity,
                                "booked": 0,
                                "prices": {
                                    "VIP": new_vip_price,
                                    "General": new_general_price
                                }
                            }
                            
                            if add_match(match_data):
                                st.success(f"✅ Added: {new_match_name}")
                                st.rerun()
                            else:
                                st.error("❌ Failed (ID conflict)")
                        else:
                            st.warning("⚠️ Fill all required fields")
        
        # ========== TAB 2: LIVE MONITORING ==========
        with admin_tab2:
            st.markdown("#### Live System Monitor")
            
            from utils import load_bookings
            
            # Court bookings
            st.markdown("**🏐 Court Bookings**")
            bookings_data = load_bookings()
            inventory = bookings_data.get("inventory", {})
            
            if inventory:
                from datetime import datetime
                today = datetime.now().strftime("%Y-%m-%d")
                
                for resource_id, dates in inventory.items():
                    if today in dates:
                        booked_count = sum(1 for hour, status in dates[today].items() 
                                         if isinstance(status, dict) and status.get("status") == "BOOKED")
                        if booked_count > 0:
                            st.write(f"**{resource_id}:** {booked_count} hours booked today")
                
                total_bookings = sum(len([h for h, s in dates.get(today, {}).items() 
                                         if isinstance(s, dict) and s.get("status") == "BOOKED"]) 
                                   for dates in inventory.values())
                st.metric("Total Hours Booked Today", total_bookings)
            else:
                st.info("No court bookings today")
            
            st.divider()
            
            # Match seat bookings
            st.markdown("**🎫 Seat Bookings by Match**")
            matches = get_all_matches()
            if matches:
                for match in matches:
                    booked = match.get('booked', 0)
                    capacity = match.get('capacity', 50)
                    percent = (booked / capacity * 100) if capacity > 0 else 0
                    st.progress(percent / 100, text=f"{match['name']}: {booked}/{capacity} ({percent:.0f}%)")
            else:
                st.info("No matches scheduled")
            
            st.divider()
            
            # Safety alerts
            st.markdown("**⚠️ Safety Alerts**")
            safety_logs = [m["content"] for m in st.session_state.messages 
                          if m["role"] == "assistant" and "Safety Alert" in m.get("content", "")]
            
            if safety_logs:
                for i, log in enumerate(safety_logs[-5:]):  # Show last 5
                    st.error(f"Alert {i+1}: {log[:100]}...")
            else:
                st.success("✅ No safety alerts")
        
        # ========== TAB 3: ANALYTICS ==========
        with admin_tab3:
            st.markdown("#### Analytics & Reports")
            
            # Revenue calculations
            st.markdown("**💰 Revenue Overview**")
            
            matches = get_all_matches()
            total_revenue = 0
            
            if matches:
                for match in matches:
                    booked = match.get('booked', 0)
                    vip_price = match['prices'].get('VIP', 0)
                    gen_price = match['prices'].get('General', 0)
                    # Assume 30% VIP, 70% General split
                    estimated_revenue = (booked * 0.3 * vip_price) + (booked * 0.7 * gen_price)
                    total_revenue += estimated_revenue
                
                st.metric("Total Match Revenue (Est.)", f"{total_revenue:,.0f} LKR")
            
            # Court booking revenue
            from datetime import datetime
            bookings_data = load_bookings()
            inventory = bookings_data.get("inventory", {})
            today = datetime.now().strftime("%Y-%m-%d")
            
            court_revenue = 0
            for resource_id, dates in inventory.items():
                if today in dates:
                    booked_hours = sum(1 for hour, status in dates[today].items() 
                                     if isinstance(status, dict) and status.get("status") == "BOOKED")
                    court_revenue += booked_hours * 1500  # Standard rate
            
            st.metric("Court Booking Revenue (Today)", f"{court_revenue:,.0f} LKR")
            st.metric("Combined Revenue", f"{total_revenue + court_revenue:,.0f} LKR")
            
            st.divider()
            
            # Quick stats
            st.markdown("**📊 Quick Stats**")
            col1, col2 = st.columns(2)
            
            with col1:
                total_matches = len(matches) if matches else 0
                st.metric("Active Matches", total_matches)
            
            with col2:
                total_seats_booked = sum(m.get('booked', 0) for m in matches) if matches else 0
                st.metric("Total Seats Booked", total_seats_booked)

st.title("🏟️ Smart Indoor Stadium Assistant")

# CRITICAL BROADCAST BANNER
if "critical_alert" in st.session_state:
    st.error("🚨 EMERGENCY BROADCAST: CRITICAL INCIDENT REPORTED. PLEASE EVACUATE TO THE NEAREST EXIT IMMEDIATELY.")

# Notification: Issue Fixed
if "last_resolved_msg" in st.session_state:
    st.info(st.session_state["last_resolved_msg"])
    # Clear the message after showing it once
    del st.session_state["last_resolved_msg"]

# HYBRID ENTRY FLOW: Language Selection + Welcome on first load
if len(st.session_state.messages) == 0:
    # Ensure fresh state (clear lingering booking context from previous unclosed sessions)
    context_keys = ['resource_id', 'booking_date', 'booking_start_hour', 
                   'booking_duration', 'selected_match_id', 'selected_category', 
                   'booking_type', 'seat_quantity']
    for key in context_keys:
        if key in st.session_state:
            del st.session_state[key]

    # Language Selection (Only shown once at startup)
    if "preferred_language" not in st.session_state:
        # Add custom CSS for attractive language cards
        st.markdown("""
            <style>
            .language-header {
                text-align: center;
                font-size: 1.8rem;
                font-weight: 600;
                color: #1f1f1f;
                margin-bottom: 2rem;
                padding: 1rem;
            }
            .language-subtitle {
                text-align: center;
                font-size: 1rem;
                color: #666;
                margin-bottom: 2.5rem;
            }
            </style>
        """, unsafe_allow_html=True)
        
        st.markdown('<div class="language-header">🌐 Welcome! Choose Your Language</div>', unsafe_allow_html=True)
        st.markdown('<div class="language-subtitle">ආයුබෝවන් | வணக்கம் | Hello</div>', unsafe_allow_html=True)
        
        # Centered layout with better proportions
        col1, col2, col3 = st.columns([1, 2, 1])
        
        with col2:
            # Add spacing
            st.markdown("")
            
            # English Button
            if st.button("🇬🇧  **English**", use_container_width=True, type="primary", key="lang_en"):
                st.session_state.preferred_language = "english"
                st.rerun()
            
            st.markdown("<div style='height: 12px'></div>", unsafe_allow_html=True)
            
            # Sinhala Button
            if st.button("🇱🇰  **සිංහල** (Sinhala)", use_container_width=True, type="primary", key="lang_si"):
                st.session_state.preferred_language = "sinhala"
                st.rerun()
            
            st.markdown("<div style='height: 12px'></div>", unsafe_allow_html=True)
            
            # Tamil Button
            if st.button("🇱🇰  **தமிழ்** (Tamil)", use_container_width=True, type="primary", key="lang_ta"):
                st.session_state.preferred_language = "tamil"
                st.rerun()
            
            st.markdown("<div style='height: 20px'></div>", unsafe_allow_html=True)
        
        # Info note with better styling
        st.markdown("---")
        st.info("💡 **Tip:** You can type in English letters even if you select Sinhala or Tamil  \n(e.g., 'mata juice bar eka one')")
        st.stop()  # Don't show chat until language is selected
    
    # Welcome Message (After language is selected)
    welcome_messages = {
        "english": """
    👋 **Welcome to the Smart Indoor Stadium!**
    
    I can **guide you** through our facilities, or you can tell me **exactly what you need** right now.
    
    **What I can help with:**
    1. 🏢 **Facility Locations** (e.g., "Where is the Juice Bar?")
    2. 📐 **Technical Specs** (e.g., "What is the hall height?")
    3. 🏐 **Sports & Booking** (e.g., "Book Volleyball court")
    4. 🚨 **Safety Alerts** (e.g., "Report water spill at Gate 2")
    """,
        "sinhala": """
    👋 **ආයුබෝවන්! Indoor Stadium එකට සාදරයෙන් පිළිගන්නවා!**
    
    මට ඔයාට මෙහෙයලා දෙන්න පුළුවන්, නැත්නම් ඔයාට අවශ්‍ය දේ කෙලින්ම කියන්න.
    
    **මට උදව් කරන්න පුළුවන්:**
    1. 🏢 **පහසුකම් ස්ථාන** (උදා: "ජුස් බාර් එක කොහෙද?")
    2. 📐 **තාක්ෂණික විස්තර** (උදා: "ශාලාවේ උස කීයද?")
    3. 🏐 **ක්‍රීඩා සහ වෙන්කරවා ගැනීම්** (උදා: "වොලිබෝල් පිටිය  වෙන්කරවන්න")
    4. 🚨 **ආරක්ෂක ඇඟවීම්** (උදා: "ගේට් 2 ළඟ වතුර කාන්දුයි")
    """,
        "tamil": """
    👋 **வணக்கம்! உட்புற மைதானத்திற்கு உங்களை வரவேற்கிறோம்!**
    
    நான் உங்களுக்கு வழிகாட்ட முடியும், அல்லது உங்களுக்கு தேவையானதை நேரடியாக சொல்லலாம்.
    
    **நான் உதவக்கூடியவை:**
    1. 🏢 **வசதிகள் இடங்கள்** (எ.கா: "ஜூஸ் பார் எங்கே?")
    2. 📐 **த தொழில்நுட்ப விவரங்கள்** (எ.கா: "மண்டபத்தின் உயரம் என்ன?")
    3. 🏐 **விளையாட்டு & முன்பதிவு** (எ.கா: "வாலிபால் மைதானம் முன்பதிவு")
    4. 🚨 **பாதுகாப்பு எச்சரிக்கைகள்** (எ.கா: "கேட் 2-ல் தண்ணீர் கசிவு")
    """
    }
    
    lang = st.session_state.get("preferred_language", "english")
    st.info(welcome_messages.get(lang, welcome_messages["english"]))
    
    
    # Quick Action Buttons (Visual Affordances)
    st.markdown("**Quick Actions:**")
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        if st.button("🚨 Report Emergency", use_container_width=True):
            st.session_state.quick_action = "Report a safety incident"
            st.rerun()
    
    with col2:
        if st.button("🎫 Book Court", use_container_width=True):
            st.session_state.quick_action = "I want to book a court"
            st.rerun()
    
    with col3:
        if st.button("📍 Find Facilities", use_container_width=True):
            st.session_state.quick_action = "Show me facility locations"
            st.rerun()
    
    with col4:
        if st.button("ℹ️ Get Help", use_container_width=True):
            st.session_state.quick_action = "Tell me what you can do"
            st.rerun()
    
    st.divider()

# Handle Quick Action trigger
if "quick_action" in st.session_state:
    prompt = st.session_state.quick_action
    del st.session_state.quick_action
    
    # Process as if user typed this
    st.session_state.messages.append({"role": "user", "content": prompt})
    
    initial_state = {
        "messages": [HumanMessage(content=prompt)],
        "original_query": prompt,
        "language": st.session_state.get("preferred_language", "english"),
        "authenticated_user": st.session_state.get("authenticated_user"),
        "resource_id": st.session_state.get("resource_id"),
        "booking_date": st.session_state.get("booking_date"),
        "booking_start_hour": st.session_state.get("booking_start_hour"),
        "booking_duration": st.session_state.get("booking_duration"),
        "selected_match_id": st.session_state.get("selected_match_id"),
        "selected_category": st.session_state.get("selected_category"),
        "booking_type": st.session_state.get("booking_type"),
        "seat_quantity": st.session_state.get("seat_quantity"),
    }
    with st.spinner("Processing..."):
        result = graph_app.invoke(initial_state)
        # Save booking state for continuation
        for key in ['resource_id', 'booking_date', 'booking_start_hour', 
                    'booking_duration', 'selected_match_id', 'selected_category', 'booking_type', 'seat_quantity']:
            if key in result:
                st.session_state[key] = result[key]
        
        if "messages" in result and result["messages"]:
            response_content = result["messages"][-1].content
        else:
            response_content = "Sorry, I encountered an error."
    
    # Handle booking state persistence
    if result.get("fan_id"):
        st.session_state["fan_id"] = result["fan_id"]
        st.session_state["resource_id"] = result.get("resource_id", "")
        st.session_state["role"] = result.get("role", "spectator")
    
    st.session_state.messages.append({"role": "assistant", "content": response_content})
    st.rerun()

# Display chat messages from history on app rerun
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# React to user input
if prompt := st.chat_input("How can I help you?"):
    # Display user message in chat message container
    st.chat_message("user").markdown(prompt)
    st.session_state.messages.append({"role": "user", "content": prompt})

    # Prepare input for graph
    initial_state = {
        "messages": [HumanMessage(content=prompt)],
        "original_query": prompt,
        "language": st.session_state.get("preferred_language", "english"),
        "authenticated_user": st.session_state.get("authenticated_user"),
        "resource_id": st.session_state.get("resource_id"),
        "booking_date": st.session_state.get("booking_date"),
        "booking_start_hour": st.session_state.get("booking_start_hour"),
        "booking_duration": st.session_state.get("booking_duration"),
        "selected_match_id": st.session_state.get("selected_match_id"),
        "selected_category": st.session_state.get("selected_category"),
        "booking_type": st.session_state.get("booking_type"),
        "seat_quantity": st.session_state.get("seat_quantity"),
    }
    
    with st.spinner("Processing..."):
        # Run graph
        result = graph_app.invoke(initial_state)
        
        # Save booking state for continuation
        for key in ['resource_id', 'booking_date', 'booking_start_hour', 
                    'booking_duration', 'selected_match_id', 'selected_category', 'booking_type', 'seat_quantity']:
            if key in result:
                st.session_state[key] = result[key]
        
        # Extract response
        if "messages" in result and result["messages"]:
            response_content = result["messages"][-1].content
        else:
            response_content = "Sorry, I encountered an error."

    # Display assistant response in chat message container
    with st.chat_message("assistant"):
        # Emergency Loop Guard
        if response_content.count("සමග") > 3:
             response_content = response_content.split("සමග")[0] + "... [System truncated repetition]"
        
        st.markdown(response_content)
        
        # QR Display Logic (Ticket)
        if result.get("fan_id"):
            fan_id = result["fan_id"]
            res_id = result.get("resource_id", "VB-01")
            role = result.get("role", "visitor")
            
            # Record Booking in Database (Session State)
            st.session_state.active_bookings[fan_id] = {
                "resource": res_id,
                "role": role,
                "status": "Confirmed"
            }
            
            # Persist latest booking for sidebar display
            st.session_state["fan_id"] = fan_id
            st.session_state["resource_id"] = res_id
            st.session_state["role"] = role
            
            qr_img = generate_ticket_qr(fan_id, res_id, role)
            st.image(qr_img, caption=f"Your Ticket: {fan_id}", width=200)
            st.download_button("Download Ticket", qr_img, file_name=f"ticket_{fan_id}.png", mime="image/png")
            
    st.session_state.messages.append({"role": "assistant", "content": response_content})

# Sidebar for Access Control & Admin
with st.sidebar:
    st.title("🎟️ Access Control")
    uploaded_file = st.file_uploader("Scan Ticket QR", type=["png", "jpg"])

    if uploaded_file:
        # Simulation: In a real app, read QR with opencv
        st.success("✅ QR Verified: Access Granted")
        st.info("Identity: FAN-A1B2 | Role: Player")

    st.divider()
    
    # Persistent Booking Status Indicator (Minimal Frustration UX)
    if st.session_state.get("fan_id"):
        with st.expander("🎫 Your Active Booking", expanded=True):
            st.success(f"**Fan ID:** {st.session_state['fan_id']}")
            st.info(f"**Resource:** {st.session_state.get('resource_id', 'Not Assigned')}")
            st.write(f"**Role:** {st.session_state.get('role', 'Spectator').capitalize()}")
            
            # Optional: Add a quick button to show the QR again
            if st.button("View QR Ticket"):
                st.session_state.show_qr_overlay = True
    
    st.divider()
    
    # Admin Authentication
    if "is_admin" not in st.session_state:
        st.session_state.is_admin = False

    if not st.session_state.is_admin:
        st.subheader("🛡️ Staff Login")
        admin_pass = st.text_input("Enter Password", type="password")
        if admin_pass == "stadium123":
            st.session_state.is_admin = True
            st.rerun()
    else:
        if st.button("Logout Admin"):
            st.session_state.is_admin = False
            st.rerun()
        
        # Admin Mode Toggle (Only visible if logged in)
        admin_mode = st.checkbox("🛠️ Admin Mode", value=True)
        
        # Admin Control Panel (Safety Resolution)
        with st.expander("🛡️ Admin Control Panel"):
            # Global Broadcast Toggle
            critical_active = st.checkbox("🚨 Broadcast Critical Alert (Fire/Evacuate)")
            if critical_active:
                st.session_state["critical_alert"] = True
            else:
                if "critical_alert" in st.session_state:
                    del st.session_state["critical_alert"]
            
            st.subheader("Active Incidents")
            if "active_alerts" in st.session_state and st.session_state["active_alerts"]:
                for i, alert in enumerate(st.session_state["active_alerts"]):
                    st.warning(f"{alert['type']}: {alert['detail'][:20]}...")
                    if st.button(f"Mark as Resolved #{i}"):
                        # Resolve Issue
                        st.session_state["active_alerts"].pop(i)
                        st.session_state["last_resolved_msg"] = "✅ UPDATE: The reported hazard has been cleared. The area is now safe to use."
                        st.rerun()
            else:
                st.success("No active hazards.")
            
            # Juice Bar Stock Management - Per Item
            st.subheader("🍹 Juice Bar Inventory Management")
            
            # Load current facility data
            import json
            facility_file = "facility_map.json"
            try:
                with open(facility_file, 'r', encoding='utf-8') as f:
                    current_facility_data = json.load(f)
                
                # Get current Juice Bar data
                juice_bar = current_facility_data.get('refreshment_services', {}).get('refresh_01', {})
                items = juice_bar.get('items', [])
                operational = juice_bar.get('operational', True)
                threshold = juice_bar.get('stock_alert_threshold', 10)
                
                # Status Overview
                col1, col2, col3 = st.columns(3)
                with col1:
                    total_stock = sum(item.get('stock_level', 0) for item in items)
                    st.metric("Total Items", total_stock)
                with col2:
                    low_stock_items = len([i for i in items if i.get('stock_level', 0) < threshold])
                    st.metric("Low Stock Alerts", low_stock_items, delta=None if low_stock_items == 0 else f"{low_stock_items} items")
                with col3:
                    st.metric("Status", "🟢 Operational" if operational else "🔴 Closed")
                
                # Toggle Operational Status
                new_operational = st.checkbox("Juice Bar Operational", value=operational,
                                             help="Toggle to mark Juice Bar as open or closed")
               
                
                # Display current stock with editable interface
                st.write("**Current Inventory:**")
                
                if items:
                    # Store updated values
                    updated_items = []
                    
                    for idx, item in enumerate(items):
                        with st.expander(f"🧃 {item.get('name', 'Unknown Item')}", expanded=item.get('stock_level', 0) < threshold):
                            col1, col2, col3 = st.columns([2, 1, 1])
                            
                            with col1:
                                st.write(f"**Item:** {item.get('name')}")
                                st.write(f"**Price:** {item.get('price')} LKR")
                            
                            with col2:
                                current_stock = item.get('stock_level', 0)
                                st.metric("Stock", f"{current_stock} {item.get('unit', 'units')}")
                            
                            with col3:
                                if current_stock < threshold:
                                    st.error("⚠️ Low")
                                else:
                                    st.success("✅ OK")
                            
                            # Edit stock
                            new_stock = st.number_input(
                                f"Update Stock ({item.get('unit', 'units')})",
                                min_value=0,
                                max_value=500,
                                value=current_stock,
                                step=1,
                                key=f"stock_{item.get('id')}",
                                help=f"Current: {current_stock} {item.get('unit')}"
                            )
                            
                            # Update item data
                            updated_item = item.copy()
                            updated_item['stock_level'] = new_stock
                            updated_items.append(updated_item)
                    
                    # Update Alert Threshold
                    st.divider()
                    new_threshold = st.slider("Stock Alert Threshold",
                                             min_value=5,
                                             max_value=50,
                                             value=threshold,
                                             step=5,
                                             help="Alert when any item drops below this level")
                    
                    # Save All Changes Button
                    if st.button("💾 Save All Stock Updates", type="primary", use_container_width=True):
                        # Update the facility data
                        if 'refreshment_services' not in current_facility_data:
                            current_facility_data['refreshment_services'] = {}
                        if 'refresh_01' not in current_facility_data['refreshment_services']:
                            current_facility_data['refreshment_services']['refresh_01'] = {}
                        
                        current_facility_data['refreshment_services']['refresh_01']['items'] = updated_items
                        current_facility_data['refreshment_services']['refresh_01']['operational'] = new_operational
                        current_facility_data['refreshment_services']['refresh_01']['stock_alert_threshold'] = new_threshold
                        
                        # Save to file
                        with open(facility_file, 'w', encoding='utf-8') as f:
                            json.dump(current_facility_data, f, indent=2, ensure_ascii=False)
                        
                        # Show alerts for low stock items
                        low_items = [i for i in updated_items if i.get('stock_level', 0) < new_threshold]
                        if low_items:
                            st.warning(f"⚠️ **{len(low_items)} item(s) below threshold:**")
                            for item in low_items:
                                st.write(f"  - {item.get('name')}: {item.get('stock_level')} {item.get('unit')}")
                        
                        st.success("✅ Juice Bar inventory updated successfully!")
                        st.balloons()
                        st.rerun()  # Refresh to show updated values
                    
                    # Quick Stock Summary Table
                    st.divider()
                    st.write("**Quick Summary:**")
                    summary_data = []
                    for item in updated_items:
                        summary_data.append({
                            "Item": item.get('name'),
                            "Stock": f"{item.get('stock_level')} {item.get('unit')}",
                            "Price": f"{item.get('price')} LKR",
                            "Status": "⚠️ Low" if item.get('stock_level', 0) < threshold else "✅ OK"
                        })
                    st.table(pd.DataFrame(summary_data))
                    
                else:
                    st.info("No items found in inventory. Please check facility_map.json configuration.")
                
            except Exception as e:
                st.error(f"Error loading facility data: {str(e)}")

            st.subheader("Semantic Logs (Unanswered)")
            if "missed_queries" in st.session_state and st.session_state["missed_queries"]:
                st.table(pd.DataFrame(st.session_state["missed_queries"]))
            else:
                st.info("No anomalies detected.")

    if st.session_state.get("is_admin") and admin_mode:
         show_admin_dashboard(facility_data, st.session_state.messages)

    st.header("Debug Info")
    if st.button("Clear Chat"):
        st.session_state.messages = []
        st.session_state.active_alerts = []
        # Keep active_bookings (database) but clear current booking flow state
        keys_to_clear = ['resource_id', 'booking_date', 'booking_start_hour', 
                        'booking_duration', 'selected_match_id', 'selected_category', 
                        'booking_type', 'seat_quantity', 'fan_id', 'role']
        for key in keys_to_clear:
            if key in st.session_state:
                del st.session_state[key]
        st.rerun()
