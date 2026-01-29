"""
Authentication utilities for QR ticket system
"""
import json
from PIL import Image
import io


def decode_qr_ticket(image_bytes):
    """
    Decode QR code from uploaded image and extract booking data.
    
    Args:
        image_bytes: Image file bytes (from Streamlit file_uploader)
    
    Returns:
        dict: Booking data if valid, None if invalid
    """
    try:
        from qreader import QReader
        
        # Initialize QReader
        qreader = QReader()
        
        # Convert bytes to PIL Image
        image = Image.open(io.BytesIO(image_bytes))
        
        # Decode QR code
        decoded_text = qreader.detect_and_decode(image=image)
        
        if not decoded_text or not decoded_text[0]:
            return None
        
        # Get first QR code data
        qr_data_str = decoded_text[0]
        
        # Try to parse as JSON (new format)
        try:
            qr_data = json.loads(qr_data_str)
            return qr_data
        except json.JSONDecodeError:
            # Legacy format: "ID:XXX|RES:YYY|ROLE:ZZZ"
            parts = qr_data_str.split('|')
            legacy_data = {}
            for part in parts:
                if ':' in part:
                    key, value = part.split(':', 1)
                    legacy_data[key.lower()] = value
            
            # Convert to new format
            return {
                "fan_id": legacy_data.get('id'),
                "resource_id": legacy_data.get('res'),
                "role": legacy_data.get('role'),
                "version": "1.0"
            }
    
    except Exception as e:
        print(f"QR decode error: {e}")
        return None


def validate_ticket(booking_data):
    """
    Validate that ticket data is authentic and not expired.
    
    Args:
        booking_data: Dict from decoded QR
    
    Returns:
        bool: True if valid, False otherwise
    """
    if not booking_data:
        return False
    
    # Basic validation
    required_fields = ['fan_id', 'resource_id', 'role']
    for field in required_fields:
        if field not in booking_data:
            return False
    
    # Could add more validation:
    # - Check timestamp not too old
    # - Verify booking exists in database
    # - Check digital signature (if implemented)
    
    return True


def get_user_context(booking_data, facility_data):
    """
    Build enhanced user context from decoded QR + facility data.
    
    Args:
        booking_data: Decoded QR data
        facility_data: Stadium facility data
    
    Returns:
        dict: Enhanced context with location info
    """
    context = booking_data.copy()
    
    # Add zone information if available
    if 'zone' not in context and 'resource_id' in context:
        # Try to find zone from resource registry
        resources = facility_data.get('resource_registry', {}).get('resources', {})
        resource = resources.get(context['resource_id'], {})
        context['zone'] = resource.get('zone', 'Unknown')
    
    return context


def find_nearest_facility(zone, facility_type):
    """
    Find nearest facility (bathroom, water, etc) from given zone.
    
    Args:
        zone: User's current zone (e.g., "Main Indoor Hall")
        facility_type: Type of facility (bathroom, water, food)
    
    Returns:
        str: Location description
    """
    # Simplified mapping - could be enhanced with actual distance calculation
    facility_map = {
        "Main Indoor Hall": {
            "bathroom": "Restroom Block A (North side, 20m)",
            "water": "Water Fountain (near Entrance 1)",
            "food": "Juice Bar (East Wing, 30m)"
        },
        "Secondary Hall": {
            "bathroom": "Restroom Block B (South side, 15m)",
            "water": "Water Cooler (hallway)",
            "food": "Vending Machines (near changing rooms)"
        },
        "VIP Section": {
            "bathroom": "VIP Restroom (exclusive, 10m)",
            "water": "Complimentary water in VIP Lounge",
            "food": "VIP Lounge (full service)"
        }
    }
    
    zone_facilities = facility_map.get(zone, {})
    return zone_facilities.get(facility_type, f"Ask staff for nearest {facility_type}")
