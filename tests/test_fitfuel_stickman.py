from fitfuel_stickman import render_frame, pick_scene, list_scenes


def test_all_scenes_render():
    for sid in list_scenes():
        assert render_frame(sid, "test caption", 0.5, 2.0).size == (1080, 1920)


def test_pick_scene():
    assert pick_scene("muscle grows while you sleep") == "s3"
    assert pick_scene("zzz") == "s6"
