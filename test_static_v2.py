import requests
resp = requests.get('http://127.0.0.1:8000/static/js/app.js?v=2')
print('Has credentials include:', 'credentials: "include"' in resp.text)
print('Status:', resp.status_code)