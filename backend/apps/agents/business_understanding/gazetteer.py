"""Small offline gazetteer used by the rule-based extractor (India-first, PRD §30).

It only maps names the user actually typed to a canonical spelling and state.
It never adds a location the user did not mention.
"""

from __future__ import annotations

INDIAN_STATES = [
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
    "Andaman and Nicobar Islands",
    "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Jammu and Kashmir",
    "Ladakh",
    "Lakshadweep",
    "Puducherry",
]

STATE_ALIASES = {
    "ap": "Andhra Pradesh",
    "a.p.": "Andhra Pradesh",
    "orissa": "Odisha",
    "tn": "Tamil Nadu",
    "up": "Uttar Pradesh",
    "mp": "Madhya Pradesh",
    "wb": "West Bengal",
    "j&k": "Jammu and Kashmir",
    "pondicherry": "Puducherry",
    "nct of delhi": "Delhi",
    "uttaranchal": "Uttarakhand",
}

# city -> (canonical city, state)
CITIES: dict[str, tuple[str, str]] = {}


def _add(state: str, *names: str) -> None:
    for name in names:
        canonical = name.split("|")[0]
        for alias in name.split("|"):
            CITIES[alias.lower()] = (canonical, state)


_add(
    "Andhra Pradesh",
    "Vijayawada|Bezawada",
    "Visakhapatnam|Vizag|Vishakhapatnam",
    "Guntur",
    "Nellore",
    "Tirupati",
    "Kurnool",
    "Kakinada",
    "Rajamahendravaram|Rajahmundry",
    "Amaravati",
    "Anantapur|Anantapuramu",
    "Kadapa|Cuddapah",
    "Eluru",
    "Ongole",
    "Machilipatnam",
    "Srikakulam",
    "Vizianagaram",
    "Chittoor",
    "Bhimavaram",
    "Tenali",
)
_add("Telangana", "Hyderabad", "Secunderabad", "Warangal", "Karimnagar", "Nizamabad", "Khammam")
_add(
    "Karnataka",
    "Bengaluru|Bangalore",
    "Mysuru|Mysore",
    "Mangaluru|Mangalore",
    "Hubballi|Hubli",
    "Belagavi|Belgaum",
    "Kalaburagi|Gulbarga",
    "Davanagere",
    "Shivamogga|Shimoga",
)
_add(
    "Tamil Nadu",
    "Chennai|Madras",
    "Coimbatore",
    "Madurai",
    "Tiruchirappalli|Trichy",
    "Salem",
    "Vellore",
    "Tirunelveli",
    "Erode",
    "Tiruppur",
)
_add("Kerala", "Kochi|Cochin", "Thiruvananthapuram|Trivandrum", "Kozhikode|Calicut", "Thrissur", "Kollam", "Kannur")
_add(
    "Maharashtra",
    "Mumbai|Bombay",
    "Pune",
    "Nagpur",
    "Nashik",
    "Chhatrapati Sambhajinagar|Aurangabad",
    "Thane",
    "Navi Mumbai",
    "Kolhapur",
    "Solapur",
    "Sangli",
    "Amravati",
)
_add("Gujarat", "Ahmedabad", "Surat", "Vadodara|Baroda", "Rajkot", "Gandhinagar", "Bhavnagar")
_add("Delhi", "New Delhi", "Delhi")
_add("Uttar Pradesh", "Noida", "Ghaziabad", "Lucknow", "Kanpur", "Varanasi", "Agra", "Prayagraj|Allahabad", "Meerut", "Mathura", "Aligarh", "Bareilly", "Moradabad", "Gorakhpur")
_add("Haryana", "Gurugram|Gurgaon", "Faridabad", "Panipat", "Ambala")
_add("Rajasthan", "Jaipur", "Jodhpur", "Udaipur", "Kota", "Ajmer", "Bikaner")
_add("Bihar", "Patna", "Gaya", "Muzaffarpur")
_add("West Bengal", "Kolkata|Calcutta", "Howrah", "Durgapur", "Siliguri", "Asansol")
_add("Odisha", "Bhubaneswar", "Cuttack", "Rourkela")
_add("Jharkhand", "Ranchi", "Jamshedpur", "Dhanbad", "Bokaro")
_add("Chhattisgarh", "Raipur", "Bilaspur", "Bhilai")
_add("Madhya Pradesh", "Bhopal", "Indore", "Gwalior", "Jabalpur", "Ujjain")
_add("Chandigarh", "Chandigarh")
_add("Punjab", "Ludhiana", "Amritsar", "Jalandhar", "Patiala", "Mohali")
_add("Uttarakhand", "Dehradun", "Haridwar", "Rishikesh", "Haldwani")
_add("Himachal Pradesh", "Shimla", "Manali", "Dharamshala")
_add("Jammu and Kashmir", "Srinagar", "Jammu")
_add("Assam", "Guwahati", "Dibrugarh", "Silchar")
_add("Meghalaya", "Shillong")
_add("Manipur", "Imphal")
_add("Tripura", "Agartala")
_add("Mizoram", "Aizawl")
_add("Nagaland", "Kohima", "Dimapur")
_add("Arunachal Pradesh", "Itanagar")
_add("Sikkim", "Gangtok")
_add("Goa", "Panaji|Panjim", "Margao", "Vasco da Gama")
_add("Puducherry", "Puducherry")
_add("Ladakh", "Leh")

COUNTRIES = {
    "india": "India",
    "usa": "United States",
    "u.s.": "United States",
    "united states": "United States",
    "america": "United States",
    "uk": "United Kingdom",
    "united kingdom": "United Kingdom",
    "england": "United Kingdom",
    "uae": "United Arab Emirates",
    "dubai": "United Arab Emirates",
    "singapore": "Singapore",
    "canada": "Canada",
    "australia": "Australia",
    "nepal": "Nepal",
    "sri lanka": "Sri Lanka",
    "bangladesh": "Bangladesh",
}


def state_lookup() -> dict[str, str]:
    mapping = {state.lower(): state for state in INDIAN_STATES}
    mapping.update(STATE_ALIASES)
    return mapping
