"""Detailed props: concept image + image-to-3D on fal.ai (faked), built in Blender (real)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from b2a import assets, config, llm, meshgen

ROOT = Path(__file__).resolve().parents[1]

MAKE_GLB = """
import sys, bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
img = bpy.data.images.new("tex", 64, 64)
img.pixels = [v for i in range(64 * 64) for v in ((0.7, 0.4, 0.1, 1) if (i // 8) % 2 else (0.3, 0.2, 0.1, 1))]
mat = bpy.data.materials.new("wood"); mat.use_nodes = True
tex = mat.node_tree.nodes.new("ShaderNodeTexImage"); tex.image = img
mat.node_tree.links.new(tex.outputs["Color"], mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
bpy.ops.mesh.primitive_cube_add(size=1, location=(5, 3, 2))
obj = bpy.context.object; obj.scale = (10, 5, 6); obj.data.materials.append(mat)
bpy.ops.export_scene.gltf(filepath=sys.argv[-1], export_format="GLB")
"""


@pytest.fixture(scope="module")
def glb(tmp_path_factory):
    folder = tmp_path_factory.mktemp("glb")
    (folder / "make.py").write_text(MAKE_GLB)
    out = folder / "model.glb"
    subprocess.run([sys.executable, str(folder / "make.py"), str(out)], check=True, capture_output=True)
    return out.read_bytes()


class FakeFal:
    """Answers the fal queue: submit, status, result, and the GLB download."""

    def __init__(self, glb, fail=False):
        self.glb, self.fail, self.sent = glb, fail, []

    def post(self, url, json=None, headers=None, timeout=None):
        endpoint = url.split("queue.fal.run/")[1]
        self.sent.append((endpoint, json, headers))
        rid = f"r{len(self.sent)}"
        return Answer({"request_id": rid, "status_url": f"https://queue.fal.run/{endpoint}/requests/{rid}/status",
                       "response_url": f"https://queue.fal.run/{endpoint}/requests/{rid}"})

    def get(self, url, headers=None, timeout=None):
        if url.endswith("/status"):
            return Answer({"status": "COMPLETED"})
        if url.endswith(".glb"):
            return Answer(None, self.glb)
        if "nano-banana" in url:
            return Answer({"images": [{"url": "https://fal.media/concept.png"}]})
        if self.fail:
            return Answer({"detail": "no"})
        return Answer({"model_mesh": {"url": "https://fal.media/model.glb"}})


class Answer:
    def __init__(self, data, content=b""):
        self.data, self.content, self.text = data, content, json.dumps(data)

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


@pytest.fixture
def fal(monkeypatch, tmp_path, glb):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setenv("ASSET_PREVIEWS", "0")
    monkeypatch.setenv("FAL_KEY", "test-key")
    fake = FakeFal(glb)
    monkeypatch.setattr(meshgen, "requests", fake)
    return fake


DRUM = {"description": "a red drum", "tags": ["drum"], "recipe": {"parts": [
    {"shape": "tube", "color": "#cc2222", "size": [0.5, 0.5, 0.4], "at": [0, 0, 0.2]}]}}


def fake_designer(answers):
    def ask(system, messages, max_tokens=16000, model=None, effort=None, step="script"):
        llm.record(step, model, 1, 1)
        return json.dumps(answers.pop(0))
    return ask


def test_a_new_prop_gets_a_model_made_once_with_the_chosen_models(fal, monkeypatch):
    monkeypatch.setattr(llm, "ask", fake_designer([DRUM]))
    asset = assets.create("prop", "drum", "a red drum")
    mesh = asset["recipe"]["mesh"]
    assert mesh["file"] == "meshes/prop-drum-v1.glb" and mesh["height"] == 0.4
    assert asset["recipe"]["parts"]                         # the simple version stays as fallback
    assert (assets.root() / mesh["file"]).read_bytes().startswith(b"glTF")
    image, to3d = fal.sent
    assert image[0] == "fal-ai/nano-banana-pro" and "red drum" in image[1]["prompt"]
    assert "PS1" in image[1]["prompt"] and image[1]["aspect_ratio"] == "1:1"
    assert to3d[0] == "tripo3d/p2/image-to-3d" and to3d[1] == {"image_url": "https://fal.media/concept.png",
                                                                 "face_limit": 3000, "texture": True, "pbr": False}
    assert image[2]["Authorization"] == "Key test-key"
    # reused: the next Short asks fal nothing
    assets.ensure("prop", "drum")
    assert len(fal.sent) == 2
    ready = assets.prepare([{"set": "study", "props": [{"type": "drum"}], "actors": []}])
    assert Path(ready["drum"]["recipe"]["mesh"]["path"]).exists()


def test_no_key_moving_props_and_fal_failures_keep_the_simple_version(fal, monkeypatch):
    moving = {**DRUM, "recipe": {**DRUM["recipe"], "motion": {"type": "spin"}}}
    monkeypatch.setattr(llm, "ask", fake_designer([moving, DRUM, DRUM]))
    assert "mesh" not in assets.create("prop", "fan")["recipe"]
    fal.fail = True
    assert "mesh" not in assets.create("prop", "drum")["recipe"]
    monkeypatch.delenv("FAL_KEY")
    assert "mesh" not in assets.create("prop", "bell")["recipe"]


def test_a_builtin_prop_is_upgraded_and_used_inside_the_builtin_sets(fal):
    asset = assets.upgrade("bookshelf")
    assert asset["source"] == "generated" and asset["recipe"]["mesh"]["size"] == [1.5, 0.35, 2.6]
    listed = {a["name"]: a for a in assets.catalog() if a["kind"] == "prop"}
    assert listed["bookshelf"]["has_model"] and listed["desk"]["can_get_model"] and not listed["desk"]["has_model"]
    # the study places bookshelves itself, so the model is sent with every scene
    stage = {"set": "study", "props": [], "actors": []}
    ready = assets.prepare([stage])
    assert "bookshelf" in assets.for_stage(stage, ready)
    assert "bookshelf" not in assets.library_guide()        # it is still "bookshelf" from the kit
    with pytest.raises(ValueError):
        assets.upgrade("door")                              # animated: stays code
    assets.reset("prop", "bookshelf")
    assert assets.get("prop", "bookshelf")["source"] == "builtin"


def test_a_model_whose_file_is_gone_falls_back(fal):
    asset = assets.upgrade("desk")
    (assets.root() / asset["recipe"]["mesh"]["file"]).unlink()
    ready = assets.prepare([{"set": "study", "props": [{"type": "desk"}], "actors": []}])
    assert "mesh" not in ready["desk"]["recipe"]


def test_sets_can_place_library_props(fal, monkeypatch):
    shop = {"description": "a music shop", "tags": ["shop"], "recipe": {
        "sky": "#bfe6ff", "room": {"floor": "#c7b48c", "floor2": "#b8a57c", "wall": "#e9edc9"},
        "props": [{"type": "drum", "pos": [2, 3.5]}, {"type": "desk", "pos": [-2, 3.5]}]}}
    designer = fake_designer([DRUM, shop])
    monkeypatch.setattr(llm, "ask", designer)
    assets.create("prop", "drum")
    assets.create("set", "music_shop")
    stage = {"set": "music_shop", "props": [], "actors": []}
    ready = assets.prepare([stage])
    assert set(assets.for_stage(stage, ready)) == {"music_shop", "drum"}


def test_blender_builds_the_model_at_the_right_size(glb, tmp_path):
    """Real Blender: the model stands on the floor at pos, as tall as asked, with a pixelated texture."""
    path = tmp_path / "m.glb"
    path.write_bytes(glb)
    probe = f"""
import json, bpy
from mathutils import Vector
from b2a import world
mesh = {{"path": {str(path)!r}, "height": 0.66, "size": [1.3, 0.6, 0.66]}}
world.build_scene({{"set": "study", "props": [{{"type": "desk", "pos": [1, 2]}}], "actors": [],
                    "assets": {{"desk": {{"kind": "prop", "recipe": {{"builtin": "desk", "mesh": mesh}}}}}}}})
bpy.context.view_layer.update()
obj = next(o for o in bpy.data.objects if o.type == "MESH" and o.parent and o.parent.name.startswith("mesh_inner"))
pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
tex = [n for n in obj.material_slots[0].material.node_tree.nodes if n.type == "TEX_IMAGE"][0]
print("RESULT", json.dumps({{"min": [min(p[i] for p in pts) for i in range(3)], "max": [max(p[i] for p in pts) for i in range(3)],
                            "interp": tex.interpolation}}))
"""
    out = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, cwd=ROOT, check=True).stdout
    got = json.loads(out.split("RESULT ", 1)[1].splitlines()[0])
    assert got["min"][2] == pytest.approx(0, abs=1e-3) and got["max"][2] == pytest.approx(0.66, abs=1e-3)
    assert (got["min"][0] + got["max"][0]) / 2 == pytest.approx(1, abs=1e-3)
    assert (got["min"][1] + got["max"][1]) / 2 == pytest.approx(2, abs=1e-3)
    assert got["interp"] == "Closest"


def test_model_api(fal, monkeypatch):
    from fastapi.testclient import TestClient
    from b2a import server

    monkeypatch.setenv("APP_PASSWORD", "secret")
    started = []
    monkeypatch.setattr(server, "_asset_job", lambda key, work: started.append(key))
    client = TestClient(server.app)
    me = ("me", "secret")
    assert client.post("/api/assets/prop/door/model", auth=me, json={}).status_code == 409
    assert client.post("/api/assets/prop/desk/model", auth=me, json={"note": "darker wood"}).status_code == 200
    assert client.post("/api/assets/models", auth=me).status_code == 200
    assert started == ["prop/desk", "models"]
    assert "Make 3D model" in client.get("/", auth=me).text
    monkeypatch.delenv("FAL_KEY")
    assert client.post("/api/assets/models", auth=me).status_code == 409
