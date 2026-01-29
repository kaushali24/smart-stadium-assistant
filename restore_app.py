#!/usr/bin/env python
"""Restore the app definition"""

file_path = 'd:/documents/projects/Indoor_Stadium_Agent/agent_graph.py'

with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Check if app definition exists
if 'app = StateGraph' not in content and 'app.add_node' not in content:
    # Append the app graph definition
    app_definition = '''

# === BUILD THE GRAPH ===
from langgraph.graph import StateGraph, END

# Create the graph
app = StateGraph(AgentState)

# Add nodes
app.add_node("detect_intent", detect_intent)
app.add_node("inquiry", handle_inquiry)
app.add_node("safety", handle_safety)
app.add_node("booking", handle_booking)
app.add_node("handshake", handle_handshake)
app.add_node("out_of_scope", handle_out_of_scope)

# Set entry point
app.set_entry_point("detect_intent")

# Add conditional edges from detect_intent
app.add_conditional_edges(
    "detect_intent",
    lambda state: state["intent"],
    {
        "inquiry": "inquiry",
        "safety": "safety",
        "booking": "booking",
        "handshake": "handshake",
        "out_of_scope": "out_of_scope"
    }
)

# All paths end after their node
app.add_edge("inquiry", END)
app.add_edge("safety", END)
app.add_edge("booking", END)
app.add_edge("handshake", END)
app.add_edge("out_of_scope", END)

# Compile
app = app.compile()
'''
    
    with open(file_path, 'a', encoding='utf-8') as f:
        f.write(app_definition)
    
    print("✅ Restored app graph definition")
else:
    print("ℹ️ App definition already exists")
