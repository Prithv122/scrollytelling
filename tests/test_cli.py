from storydata import cli


def test_no_story_argument_means_all_stories(monkeypatch):
    seen = []
    monkeypatch.setattr(cli, "cmd_build", lambda args: seen.extend(args.stories) or 0)
    monkeypatch.setattr(cli, "cmd_fetch", lambda args: seen.extend(args.stories) or 0)
    assert cli.main(["build"]) == 0
    assert cli.main(["fetch", "heat"]) == 0
    assert seen == [*cli.STORIES, "heat"]
