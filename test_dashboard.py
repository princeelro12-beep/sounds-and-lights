import requests

# Register
resp = requests.post(
    "http://127.0.0.1:8000/api/customer/auth/register",
    json={"username": "testuser", "email": "test@example.com", "password": "password123", "full_name": "Test User"}
)
print("Register:", resp.status_code, resp.json())

# Login
resp = requests.post(
    "http://127.0.0.1:8000/api/customer/auth/login",
    json={"username": "testuser", "password": "password123"}
)
print("Login:", resp.status_code, resp.json())

# Get cookies
cookies = resp.cookies
print("Cookies:", cookies)

# Get dashboard page
resp = requests.get("http://127.0.0.1:8000/customer/dashboard", cookies=cookies)
print("Dashboard:", resp.status_code)
print("Contains dashboard:", "Welcome back" in resp.text)
print("Contains bookings:", "Your Bookings" in resp.text)