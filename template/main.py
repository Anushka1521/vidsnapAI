from flask import Flask, render_template, request
import os
import uuid
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BASE_DIR)

UPLOAD_FOLDER = os.path.join(PROJECT_ROOT, "user_uploads")
REELS_DIR = os.path.join(BASE_DIR, "static", "reels")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/create", methods=["GET", "POST"])
def create():
    myid = str(uuid.uuid1())
    message = None
    error = None

    if request.method == "POST":
        raw_id = request.form.get("uuid") or myid
        rec_id = secure_filename(raw_id) or myid
        desc = (request.form.get("text") or "").strip()

        input_files = []
        upload_path = os.path.join(app.config["UPLOAD_FOLDER"], rec_id)

        if not desc:
            error = "Please enter the narration text for your reel."
        else:
            for key in request.files:
                file = request.files[key]
                if not file or not file.filename:
                    continue
                if not allowed_file(file.filename):
                    error = f"Unsupported file type: {file.filename}. Please upload PNG, JPG, or JPEG images."
                    continue
                filename = secure_filename(file.filename)
                if not filename:
                    continue
                os.makedirs(upload_path, exist_ok=True)
                file.save(os.path.join(upload_path, filename))
                input_files.append(filename)

            if not input_files:
                if not error:
                    error = "Please upload at least one image file (PNG, JPG, or JPEG)."
            else:
                os.makedirs(upload_path, exist_ok=True)
                with open(os.path.join(upload_path, "desc.txt"), "w", encoding="utf-8") as f:
                    f.write(desc)

                with open(os.path.join(upload_path, "input.txt"), "w", encoding="utf-8") as f:
                    for fl in input_files:
                        safe_name = fl.replace("'", r"'\''")
                        f.write(f"file '{safe_name}'\nduration 1\n")
                    # FFmpeg concat demuxer ignores the final duration unless the last file is repeated
                    last_safe = input_files[-1].replace("'", r"'\''")
                    f.write(f"file '{last_safe}'\n")

                message = "Your reel has been queued! Keep generate_process.py running and check the Gallery shortly."
                error = None

    return render_template("create.html", myid=myid, message=message, error=error)


@app.route("/gallery")
def gallery():
    os.makedirs(REELS_DIR, exist_ok=True)
    reel_files = [
        f for f in os.listdir(REELS_DIR)
        if f.lower().endswith(".mp4") and os.path.isfile(os.path.join(REELS_DIR, f))
    ]
    reel_files.sort(key=lambda name: os.path.getmtime(os.path.join(REELS_DIR, name)), reverse=True)
    reels = [
        {"name": name, "v": int(os.path.getmtime(os.path.join(REELS_DIR, name)))}
        for name in reel_files
    ]
    return render_template("gallery.html", reels=reels)


if __name__ == "__main__":
    app.run(debug=True)
