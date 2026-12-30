# This file looks for new folders inside user_uploads and converts them to reels if they are not already converted
import os
import subprocess
import time
from text_to_audio import text_to_speech_file

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
USER_UPLOADS_DIR = os.path.join(BASE_DIR, "user_uploads")
DONE_FILE = os.path.join(BASE_DIR, "done.txt")
REELS_DIR = os.path.join(BASE_DIR, "template", "static", "reels")


def read_text_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        with open(path, "r", encoding="cp1252", errors="replace") as f:
            return f.read()


def text_to_audio(folder):
    folder_path = os.path.join(USER_UPLOADS_DIR, folder)
    audio_path = os.path.join(folder_path, "audio.mp3")
    if os.path.exists(audio_path) and os.path.getsize(audio_path) > 0:
        print("TTA (cached) - ", folder)
        return

    print("TTA - ", folder)
    desc_path = os.path.join(folder_path, "desc.txt")
    text = read_text_file(desc_path).strip()
    if not text:
        raise ValueError(f"desc.txt is empty in {folder}")
    print(text, folder)
    text_to_speech_file(text, folder)


def get_audio_duration(audio_path):
    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            audio_path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def parse_image_paths(folder, input_txt):
    """Extract ordered, deduplicated-tail image paths from input.txt."""
    folder_path = os.path.join(USER_UPLOADS_DIR, folder)
    names = []
    with open(input_txt, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line.startswith("file "):
                continue
            name = line[5:].strip()
            if name.startswith("'") and name.endswith("'"):
                name = name[1:-1].replace(r"'\''", "'")
            names.append(name)

    if not names:
        raise ValueError(f"No image entries found in {input_txt}")

    # Remove trailing duplicate entry added for FFmpeg concat demuxer
    if len(names) >= 2 and names[-1] == names[-2]:
        names = names[:-1]

    paths = []
    for name in names:
        full_path = os.path.join(folder_path, name)
        if not os.path.exists(full_path):
            raise FileNotFoundError(f"Missing uploaded image: {full_path}")
        paths.append(full_path)
    return paths


def create_reel(folder):
    os.makedirs(REELS_DIR, exist_ok=True)
    input_txt = os.path.join(USER_UPLOADS_DIR, folder, "input.txt")
    audio_mp3 = os.path.join(USER_UPLOADS_DIR, folder, "audio.mp3")
    output_mp4 = os.path.join(REELS_DIR, f"{folder}.mp4")

    if not os.path.exists(audio_mp3) or os.path.getsize(audio_mp3) == 0:
        raise ValueError(f"audio.mp3 is missing or empty in {folder}")

    audio_duration = get_audio_duration(audio_mp3)
    image_paths = parse_image_paths(folder, input_txt)
    fps = 30
    total_frames = max(int(round(audio_duration * fps)), len(image_paths))
    base_frames, remainder = divmod(total_frames, len(image_paths))

    command = ["ffmpeg", "-y"]
    for img_path in image_paths:
        command.extend(["-i", img_path])
    command.extend(["-i", audio_mp3])

    audio_index = len(image_paths)
    filter_parts = []
    for idx in range(len(image_paths)):
        img_frames = base_frames + (1 if idx < remainder else 0)
        filter_parts.append(
            f"[{idx}:v]"
            "scale=1080:1920:force_original_aspect_ratio=decrease,"
            "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,"
            "setsar=1,format=yuv420p,"
            f"loop=loop={img_frames - 1}:size=1:start=0,"
            f"setpts=N/({fps}*TB),fps={fps}"
            f"[v{idx}]"
        )
    concat_inputs = "".join(f"[v{idx}]" for idx in range(len(image_paths)))
    filter_parts.append(f"{concat_inputs}concat=n={len(image_paths)}:v=1:a=0[v]")
    filter_parts.append(f"[{audio_index}:a]aresample=async=1:first_pts=0[a]")
    filter_complex = ";".join(filter_parts)

    command.extend([
        "-filter_complex", filter_complex,
        "-map", "[v]",
        "-map", "[a]",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-color_range", "tv",
        "-colorspace", "bt709",
        "-color_primaries", "bt709",
        "-color_trc", "bt709",
        "-r", str(fps),
        "-c:a", "aac",
        "-ar", "44100",
        "-ac", "2",
        "-b:a", "128k",
        "-t", f"{audio_duration:.3f}",
        "-movflags", "+faststart",
        output_mp4,
    ])
    subprocess.run(command, check=True)
    print("CR - ", folder, f"({audio_duration:.2f}s, {len(image_paths)} imgs) ->", output_mp4)


def ensure_paths():
    os.makedirs(USER_UPLOADS_DIR, exist_ok=True)
    os.makedirs(REELS_DIR, exist_ok=True)
    if not os.path.exists(DONE_FILE):
        with open(DONE_FILE, "w", encoding="utf-8") as f:
            f.write("")


def process_once():
    ensure_paths()
    with open(DONE_FILE, "r", encoding="utf-8") as f:
        done_folders = {line.strip() for line in f if line.strip()}

    for folder in os.listdir(USER_UPLOADS_DIR):
        folder_path = os.path.join(USER_UPLOADS_DIR, folder)
        if not os.path.isdir(folder_path) or folder in done_folders:
            continue

        desc_path = os.path.join(folder_path, "desc.txt")
        input_path = os.path.join(folder_path, "input.txt")
        if not (os.path.exists(desc_path) and os.path.exists(input_path)):
            continue

        try:
            text_to_audio(folder)  # Generate audio.mp3 from desc.txt
            create_reel(folder)    # Convert images and audio.mp3 to a reel
            with open(DONE_FILE, "a", encoding="utf-8") as f:
                f.write(folder + "\n")
            done_folders.add(folder)
        except Exception as exc:
            print(f"ERROR processing {folder}: {exc}")


if __name__ == "__main__":
    while True:
        print("Processing queue...")
        process_once()
        time.sleep(4)
