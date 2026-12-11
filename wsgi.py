
from app import app, start_services

# Start MQTT and background broadcasting
# when the production WSGI server loads the application.
start_services()
