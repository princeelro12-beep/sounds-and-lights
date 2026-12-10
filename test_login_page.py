import requests
s = requests.Session()
resp = s.get('http://127.0.0.1:8000/admin/')
print('Status:', resp.status_code)
print('URL:', resp.url)
print('Has login form:', 'login-form' in resp.text)
print('Has username input:', 'id="username"' in resp.text)
print('Has password input:', 'id="password"' in resp.text)
print('Has submit:', 'Sign in' in resp.text)