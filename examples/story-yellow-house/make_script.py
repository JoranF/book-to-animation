"""PoC story Short: 'The Yellow House' (Enchiridion: other people's opinions are not up to us)."""
import json
from pathlib import Path

YH = {"type": "house", "pos": [0.6, 4.2], "color": "#ffd23f", "roof": "#c1440e"}
GH = lambda x, y=4.2: {"type": "house", "pos": [x, y], "color": "#9ba1a8", "roof": "#5d636b"}
SNOW_YH = {"type": "house", "pos": [0.6, 4.4], "color": "#ffd23f", "roof": "#f4f7fa"}

def A(who, x, y=0.6, **kw): return {"who": who, "pos": [x, y], **kw}
def C(move="static", **kw): return {"move": move, **kw}
def S(set_, actors=(), props=(), cam=None):
    return {"set": set_, "actors": list(actors), "props": list(props), "camera": cam or C()}
def shot(at, stage): return {"at_word": at, "stage": stage}

scenes = [
 {"speaker": "narrator", "narration": "She painted her house bright yellow. The whole street turned on her.",
  "shots": [
   shot(0, S("grey_street", [A("nia", 1.6, 1.4, face=180, action="paint")], [YH, GH(-3.6), GH(4.8), {"type": "paint_bucket", "pos": [2.3, 1.3]}],
             C("pull_back", target=[0.6, 3.0, 1.6], dist=6.5, height=2.2, angle=-12))),
   shot(6, S("grey_street", [A("hollis", -1.2, 0.3, action="arms_crossed", mood="angry"), A("grey", 0.0, 0.8, action="shake_head"),
                             A("grey", 1.2, 0.4, action="arms_crossed", offset=0.4)], [GH(-3), GH(3.2)],
             C("push_in", target=[0, 0.5, 1.1], dist=5.2, height=1.5))),
  ]},
 {"speaker": "narrator", "narration": "On Elm Lane, every house was the same polite grey.",
  "shots": [
   shot(0, S("grey_street", [], [GH(-2.8, 3.0), GH(0.4, 3.0), GH(3.6, 3.0)], C("track", target=[-3, 2.5, 1.8], track=[5, 0, 0], dist=8, height=2.6))),
   shot(5, S("grey_street", [A("grey", -0.8, 0.6, action="nod"), A("grey", 0.8, 0.6, action="nod", offset=0.3)], [GH(0, 4.0)],
             C("static", target=[0, 0.6, 1.0], dist=4.4, height=1.4))),
  ]},
 {"speaker": "narrator", "narration": "Then Nia moved in. The grey lasted one weekend.",
  "shots": [
   shot(0, S("grey_street", [A("nia", -1.6, 0.6, to=[0.6, 0.6], face=90, action="walk", carry="big_backpack")], [GH(0.6, 4.4)],
             C("track", target=[-1.4, 0.6, 1.0], track=[1.8, 0, 0], dist=4.8, height=1.4))),
   shot(5, S("grey_street", [A("nia", 0.9, 1.5, face=180, action="paint")], [YH, {"type": "paint_bucket", "pos": [1.6, 1.2]}],
             C("push_in", target=[0.7, 2.2, 1.4], dist=4.6, height=1.8, angle=20))),
  ]},
 {"speaker": "narrator", "narration": "Her neighbour, Mr. Hollis, went red.",
  "shots": [
   shot(0, S("grey_street", [A("hollis", 0, 0.4, action="startle", mood="worried")], [GH(0.2, 4.4)],
             C("static", focus="hollis", dist=3.0, angle=-15))),
   shot(4, S("grey_street", [A("hollis", 0, 0.4, action="arms_crossed", mood="angry")], [GH(0.2, 4.4)],
             C("push_in", focus="hollis", dist=2.2, angle=10))),
  ]},
 {"speaker": "narrator", "narration": "\"You're ruining our street,\" he said.",
  "shots": [
   shot(0, S("grey_street", [A("hollis", -0.8, 0.5, action="point", look_at="nia", mood="angry"), A("nia", 0.8, 0.5, action="shrug", look_at="hollis", mood="calm")],
             [YH], C("static", target=[0, 0.5, 0.9], dist=4.4, height=1.3))),
   shot(4, S("grey_street", [A("hollis", -0.8, 0.5, action="talk", look_at="nia", mood="angry"), A("nia", 0.8, 0.5, action="nod", look_at="hollis", mood="calm")],
             [YH], C("push_in", focus="nia", dist=2.4, angle=-25))),
  ]},
 {"speaker": "narrator", "narration": "Angry letters piled up. Nobody waved anymore.",
  "shots": [
   shot(0, S("grey_street", [], [{"type": "paper_tower", "pos": [0, 0.6], "height": 12, "seed": 3}, {"type": "falling_paper", "pos": [0, 0.6], "top": 3.2}, YH],
             C("rise", target=[0, 0.6, 0.6], dist=3.2, height=0.8))),
   shot(4, S("grey_street", [A("nia", -1.4, 0.8, to=[1.2, 0.8], face=90, action="walk"), A("grey", -0.4, 1.8, face=180, action="idle"),
                             A("grey", 1.0, 2.0, face=180, action="idle", offset=0.5)], [GH(0, 4.6)],
             C("track", target=[-1.2, 1.0, 1.0], track=[2.2, 0, 0], dist=5.4, height=1.6))),
  ]},
 {"speaker": "nia", "narration": "What the street thinks is up to the street. My door is up to me.",
  "shots": [
   shot(0, S("grey_street", [A("nia", 0, 0.5, action="talk", mood="calm")],
             [{"type": "floating_head", "who": "stranger", "pos": [-1.3, 1.2, 2.5]}, {"type": "floating_head", "who": "boss", "pos": [1.3, 1.2, 2.6]}, YH],
             C("pull_back", target=[0, 0.5, 1.5], dist=4.2, height=1.6))),
   shot(7, S("grey_street", [A("nia", 0, 0.5, action="point_viewer", mood="happy")], [YH], C("push_in", focus="nia", dist=2.3, angle=20))),
  ]},
 {"speaker": "narrator", "narration": "So she painted the door yellow too.",
  "shots": [
   shot(0, S("grey_street", [A("nia", 0.2, 1.5, face=180, action="paint", mood="happy")], [YH, {"type": "paint_bucket", "pos": [0.9, 1.3]}],
             C("orbit", target=[0.2, 2.2, 1.0], dist=3.6, height=1.4, angle=-30))),
   shot(4, S("grey_street", [A("hollis", 0, 0.4, action="facepalm", mood="angry")], [GH(0.2, 4.4)], C("static", focus="hollis", dist=2.6, angle=-20))),
  ]},
 {"speaker": "narrator", "narration": "Then January came. A blizzard buried Elm Lane.",
  "shots": [
   shot(0, S("snow_street", [], [GH(-3.4, 4.4), GH(3.8, 4.4), {"type": "house", "pos": [0.2, 4.4], "color": "#9aa3ad", "roof": "#eef3f8"}],
             C("pull_back", target=[0, 4, 2.0], dist=8, height=3.2))),
   shot(3, S("snow_street", [], [GH(-1.6, 3.0), GH(1.8, 3.0)], C("rise", target=[0, 2.5, 1.2], dist=6, height=1.0))),
  ]},
 {"speaker": "narrator", "narration": "That night, Mrs. Hollis couldn't breathe.",
  "shots": [
   shot(0, S("bedroom_night", [A("hollis", 0.6, 0.6, action="startle", mood="worried", look_at=[-1, 2])], [{"type": "bed", "pos": [-1.0, 2.2]}],
             C("push_in", target=[0, 1.0, 0.9], dist=4.6, height=1.5))),
   shot(3, S("bedroom_night", [A("hollis", 0, 0.4, action="look_around", mood="worried")], [], C("push_in", focus="hollis", dist=2.2, angle=15))),
  ]},
 {"speaker": "narrator", "narration": "The ambulance got lost. Every grey house looked the same.",
  "shots": [
   shot(0, S("snow_street", [], [{"type": "ambulance", "pos": [-1.0, 1.2]}, GH(-3, 4.6), GH(2.8, 4.6)],
             C("track", target=[-2.0, 1.2, 1.0], track=[2.0, 0, 0], dist=6.2, height=1.6, angle=-15))),
   shot(4, S("snow_street", [], [GH(-3.2, 3.6), GH(0.2, 3.6), GH(3.6, 3.6)], C("orbit", target=[0, 3.4, 1.6], dist=7, height=2.0))),
  ]},
 {"speaker": "narrator", "narration": "Then the driver saw it. One yellow house, glowing in the snow.",
  "shots": [
   shot(0, S("snow_street", [], [{"type": "ambulance", "pos": [0.4, 1.4]}, GH(-3.4, 4.6), GH(3.4, 4.6)], C("push_in", target=[-1.6, 1.4, 1.3], dist=5.2, height=1.6, angle=-35))),
   shot(5, S("snow_street", [], [SNOW_YH, GH(-3.2, 4.6), GH(4.2, 4.6)], C("push_in", target=[0.6, 4.4, 1.6], dist=9, height=2.0))),
  ]},
 {"speaker": "narrator", "narration": "Hollis had said: two doors past the yellow one. They made it.",
  "shots": [
   shot(0, S("snow_street", [A("hollis", 0.8, 0.6, action="point", sweep=-40, mood="worried")], [SNOW_YH, {"type": "ambulance", "pos": [-2.4, 1.6]}],
             C("static", target=[-0.4, 1.2, 1.1], dist=6.0, height=1.6))),
   shot(9, S("snow_street", [A("hollis", 0, 0.5, action="arms_up", mood="happy")], [GH(0, 4.6)], C("push_in", focus="hollis", dist=2.6, angle=-15))),
  ]},
 {"speaker": "narrator", "narration": "That spring, Mr. Hollis painted his house yellow.",
  "shots": [
   shot(0, S("grey_street", [A("hollis", -0.4, 1.4, face=180, action="paint", mood="smirk"), A("nia", 1.3, 0.6, action="laugh", look_at="hollis")],
             [{"type": "house", "pos": [-0.4, 3.6], "color": "#ffd23f", "roof": "#5d636b"}, {"type": "paint_bucket", "pos": [0.3, 1.1]}], C("push_in", target=[0.4, 1.2, 1.0], dist=5.4, height=1.6, angle=8))),
   shot(6, S("grey_street", [], [{"type": "house", "pos": [1.6, 4.2], "color": "#ffd23f", "roof": "#c1440e"}, {"type": "house", "pos": [-1.6, 4.2], "color": "#ffd23f", "roof": "#5d636b"}],
             C("pull_back", target=[0, 3.6, 1.8], dist=8.5, height=2.6))),
  ]},
 {"speaker": "narrator", "narration": "So whose opinion are you still living for?",
  "shots": [
   shot(0, S("grey_street", [A("nia", 0, 0.5, action="point_viewer", mood="smirk")], [YH], C("push_in", focus="nia", dist=2.4, angle=-10))),
  ]},
]

script = {
  "title": "She Painted Her House Yellow. The Street Hated Her.",
  "hook": scenes[0]["narration"], "hook_type": "conflict",
  "description": "A whole street turned against one yellow house, until the night it mattered. #stoicism #epictetus",
  "hashtags": ["#shorts", "#stoicism", "#epictetus", "#story"],
  "idea": "What other people think of you is up to them; what you do is up to you.",
  "music_mood": None,
  "scenes": scenes,
}
json.dump(script, open(Path(__file__).resolve().parent / "script.json", "w"), indent=1)
print(sum(len(s["narration"].split()) for s in scenes), "words,", sum(len(s["shots"]) for s in scenes), "shots")
