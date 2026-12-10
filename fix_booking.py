from app.core.database import session_scope
from sqlalchemy import text

with session_scope() as db:
    db.execute(text("UPDATE bookings SET source = 'web' WHERE source = 'WEB'"))
    db.commit()
    print("Fixed booking source enum")