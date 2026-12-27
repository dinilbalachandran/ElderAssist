from flask import Flask, jsonify
from database.db import init_db, list_tables

app = Flask(__name__)

# Ensure SQLite tables exist when the app starts
init_db()


@app.route("/")
def home():
    return "ElderAssist is running!"


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "app": "ElderAssist",
        "tables": list_tables(),
    })


if __name__ == "__main__":
    app.run(debug=True)