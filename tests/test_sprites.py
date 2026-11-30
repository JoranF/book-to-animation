"""Sprite sheets: cutting a fal.ai sheet into poses (no network)."""
from io import BytesIO

from PIL import Image, ImageDraw

from b2a import sprites


def _figure(d: ImageDraw.ImageDraw, x: int, y: int, arm: int = 0) -> None:
    """A little outlined cartoon person with white eyes; arm=-1 points left."""
    d.ellipse((x - 40, y, x + 40, y + 80), fill="#f2c39a", outline="black", width=5)      # head
    d.ellipse((x - 18, y + 30, x - 6, y + 42), fill="white", outline="black", width=2)    # eye (white inside)
    d.rectangle((x - 45, y + 85, x + 45, y + 220), fill="#7b4fa3", outline="black", width=5)
    d.rectangle((x - 40, y + 225, x + 40, y + 340), fill="#888888", outline="black", width=5)
    if arm:
        d.rectangle((x + arm * 45, y + 100, x + arm * 150, y + 125) if arm > 0 else (x - 150, y + 100, x - 45, y + 125),
                    fill="#7b4fa3", outline="black", width=5)


def make_sheet() -> bytes:
    img = Image.new("RGB", (1600, 900), "white")
    d = ImageDraw.Draw(img)
    for i in range(8):
        col, row = i % 4, i // 4
        _figure(d, 200 + col * 400, 40 + row * 450, arm=-1 if sprites.POSES[i] == "point" else 0)
    out = BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def test_sheet_is_cut_into_eight_poses(tmp_path):
    entry = sprites.save_sheet("tester", make_sheet(), tmp_path)
    assert entry and list(entry["poses"]) == sprites.POSES
    assert entry["dirs"].get("point") == -1          # the arm on the sheet points left
    point = Image.open(tmp_path / "point.png")
    idle = Image.open(tmp_path / "idle.png")
    assert point.width > idle.width
    assert entry["poses"]["idle"]["rel"] == 1.0


def test_background_goes_but_white_inside_the_outline_stays(tmp_path):
    sprites.save_sheet("tester", make_sheet(), tmp_path)
    idle = Image.open(tmp_path / "idle.png")
    assert idle.mode == "RGBA"
    assert idle.getpixel((1, 1))[3] == 0                         # corner: transparent
    cx = idle.width // 2
    eye = idle.getpixel((cx - 12, 2 + 36))                       # white eye inside the head
    assert eye[3] == 255 and eye[0] > 240


def test_bad_sheet_is_refused(tmp_path):
    img = Image.new("RGB", (800, 400), "white")
    ImageDraw.Draw(img).ellipse((100, 100, 300, 300), fill="red", outline="black", width=4)
    out = BytesIO()
    img.save(out, "PNG")
    assert sprites.save_sheet("one", out.getvalue(), tmp_path) is None


def test_off_without_fal_key(monkeypatch, tmp_path):
    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.setattr(sprites.config, "DATA_DIR", tmp_path)
    assert not sprites.enabled()
    assert sprites.character("nobody", "x") is None
    assert sprites.for_stage({"actors": [{"who": "youth"}], "set": "town"}) == {}


def test_prompts_name_every_pose_and_keep_it_original():
    text = sprites.sheet_prompt("nia", "a young woman in a purple hoodie")
    assert "4 columns" in text and "2 rows" in text and "white background" in text
    assert text.count(")") >= len(sprites.POSES)
    assert "no people" in sprites.plate_prompt("a street").lower()
