from app.main import out,Project,Scene
def test_serialization():
    p=Project(id="test",topic="Nalanda",title="Nalanda",duration=40)
    p.scenes=[Scene(id="scene1",number=1,duration=40,narration="Test",visual_prompt="library",motion_prompt="zoom",characters="[]")]
    data=out(p)
    assert data["duration"]==40
    assert data["scenes"][0]["number"]==1
