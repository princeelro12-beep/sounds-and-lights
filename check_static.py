import os
stat = os.stat('static/js/app.js')
print('File size:', stat.st_size)
print('Modified:', stat.st_mtime)
with open('static/js/app.js', 'r') as f:
    content = f.read()
print('Has credentials include:', 'credentials: "include"' in content)