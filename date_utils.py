"""
Date parsing utilities for booking system
"""
from datetime import datetime, timedelta
import re


def parse_booking_date(query_text):
    """
    Parse natural language date from query.
    
    Supported formats:
    - "24 january", "january 24"
    - "tomorrow", "today"
    - "24th", "25th"
    - "next week"
    
    Returns:
        tuple: (date_string in 'YYYY-MM-DD', display_string, error_message)
               If parsing fails, returns (None, None, error_message)
    """
    query_lower = query_text.lower()
    now = datetime.now()
    
    try:
        # Handle tomorrow
        if "tomorrow" in query_lower:
            parsed_date = now + timedelta(days=1)
        
        # Handle today
        elif "today" in query_lower:
            parsed_date = now
        
        # Handle next week
        elif "next week" in query_lower:
            parsed_date = now + timedelta(days=7)
        
        else:
            # Try to extract day and month
            day_match = re.search(r'(\d{1,2})(?:st|nd|rd|th)?', query_lower)
            month_match = None
            
            month_names = {
                "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
                "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
                "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9,
                "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12
            }
            
            for month_str, month_num in month_names.items():
                if month_str in query_lower:
                    month_match = month_num
                    break
            
            if day_match and month_match:
                day = int(day_match.group(1))
                year = now.year
                # If date is in the past, assume next year
                try:
                    test_date = datetime(year, month_match, day)
                    if test_date.date() < now.date():
                        year += 1
                    parsed_date = datetime(year, month_match, day)
                except ValueError:
                    return None, None, f"Invalid date: {day}/{month_match}"
            elif day_match:
                # Just day number - assume current month
                day = int(day_match.group(1))
                month = now.month
                year = now.year
                if day < now.day:
                    # Assume next month
                    month += 1
                    if month > 12:
                        month = 1
                        year += 1
                try:
                    parsed_date = datetime(year, month, day)
                except ValueError:
                    return None, None, f"Invalid day: {day}"
            else:
                return None, None, "No date found in query"
        
        # Validate not in the past
        if parsed_date.date() < now.date():
            return None, None, "Cannot book dates in the past"
        
        date_string = parsed_date.strftime("%Y-%m-%d")
        display_string = parsed_date.strftime("%A, %B %d, %Y")
        
        return date_string, display_string, None
        
    except Exception as e:
        return None, None, f"Date parsing error: {str(e)}"


def has_date_keyword(query_text):
    """Check if query contains date-related keywords"""
    query_lower = query_text.lower()
    
    date_keywords = [
        "january", "february", "march", "april", "may", "june", "july", "august", 
        "september", "october", "november", "december", 
        "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "oct", "nov", "dec",
        "tomorrow", "today", "monday", "tuesday", "wednesday", "thursday", 
        "friday", "saturday", "sunday", "next week", "this week"
    ]
    
    return any(keyword in query_lower for keyword in date_keywords)
