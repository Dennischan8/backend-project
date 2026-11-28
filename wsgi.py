import os

from backend_project import create_app

app = create_app(os.environ.get("APP_ENV", "production"))