import streamlit as st
import asyncio
from graph import app as graph_app
from langchain_core.messages import HumanMessage, AIMessage
from utils import generate_ticket_qr, load_facility_data
import pandas as pd

st.set_page_config(page_title="Smart Indoor Stadium Concierge", page_icon="🏟️", layout="wide")

# Load Data
facility_data = load_facility_data()

# Initialize Session State
if "messages" not in st.session_state:
    st.session_state.messages = []
if "active_bookings" not in st.session_state:
    st.session_state.active_bookings = {}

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

st.title("🏟️ Smart Indoor Stadium Assistant")

# CRITICAL BROADCAST BANNER
if "critical_alert" in st.session_state:
    st.error("🚨 EMERGENCY BROADCAST: CRITICAL INCIDENT REPORTED. PLEASE EVACUATE TO THE NEAREST EXIT IMMEDIATELY.")

# Notification: Issue Fixed
if "last_resolved_msg" in st.session_state:
    st.info(st.session_state["last_resolved_msg"])
    # Clear the message after showing it once
    del st.session_state["last_resolved_msg"]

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
    initial_state = {"messages": [HumanMessage(content=prompt)]}
    
    with st.spinner("Processing..."):
        # Run graph
        result = graph_app.invoke(initial_state)
        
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
        st.session_state.active_bookings = {}
        st.session_state.active_alerts = []
        st.rerun()
