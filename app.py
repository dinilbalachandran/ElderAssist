from flask import Flask, jsonify

app = Flask(__name__)


@app.route("/")
def home():
    return "ElderAssist is running!"


@app.route("/health")
def health():
    return jsonify({"status": "ok", "app": "ElderAssist"})


if __name__ == "__main__":
    app.run(debug=True)