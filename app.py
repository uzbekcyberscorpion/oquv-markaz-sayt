"""Kirish nuqtasi: `gunicorn app:app` yoki `python app.py`."""
from markaz import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
