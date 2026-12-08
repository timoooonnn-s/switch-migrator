"""Named scenario profiles: file round-trip and session application."""

from pathlib import Path

import pytest

from switch_migrator import profiles as P


def test_missing_file_means_no_profiles(tmp_path):
    assert P.load_profiles(tmp_path / "profiles.yaml") == {}


def test_save_then_load_round_trip(tmp_path):
    path = tmp_path / "profiles.yaml"
    P.save_profile("site-a", {
        "inventory": Path("inventories/site-a.yaml"),
        "output_dir": Path("output/site-a"),
        "new_switch": "leaf-a-01",
        "save_raw": True,
        "split_by_location": True,
        "location_groups": {"Frankfurt": ["gx-11", "gx-12"]},
    }, path)
    profiles = P.load_profiles(path)
    assert set(profiles) == {"site-a"}
    prof = profiles["site-a"]
    # the file stores them as written; loading resolves them against the
    # profiles file, so a profile means the same from any working directory
    assert prof["inventory"] == tmp_path / "inventories/site-a.yaml"
    assert prof["output_dir"] == tmp_path / "output/site-a"
    assert "inventory: inventories/site-a.yaml" in path.read_text()
    assert prof["new_switch"] == "leaf-a-01"
    assert prof["save_raw"] is True
    assert prof["location_groups"] == {"Frankfurt": ["gx-11", "gx-12"]}


def test_saving_a_second_profile_keeps_the_first(tmp_path):
    path = tmp_path / "profiles.yaml"
    P.save_profile("a", {"new_switch": "one"}, path)
    P.save_profile("b", {"new_switch": "two"}, path)
    profiles = P.load_profiles(path)
    assert set(profiles) == {"a", "b"}
    assert profiles["a"]["new_switch"] == "one"


def test_a_typoed_key_is_an_error_not_a_silent_drop(tmp_path):
    path = tmp_path / "profiles.yaml"
    path.write_text("profiles:\n  a:\n    new_swich: leaf-01\n")
    with pytest.raises(P.ProfileError, match="new_swich"):
        P.load_profiles(path)


# --- the audit of this module's own promise (D47) ------------------------------

def test_a_key_the_reader_refuses_is_never_written(tmp_path):
    """The writer used to accept anything. `load_profiles` refuses the whole
    FILE on an unknown key, so one bad write took every other profile in it
    down - write-then-never-load-again, and the profile that broke it is the
    one you cannot see because the error is about the file."""
    path = tmp_path / "profiles.yaml"
    P.save_profile("good", {"new_switch": "leaf-a-01"}, path)

    with pytest.raises(P.ProfileError) as exc:
        P.save_profile("typo", {"new_swith": "leaf-a-02"}, path)

    assert "new_swith" in str(exc.value)
    # nothing written, so the profile that was fine is still loadable
    assert sorted(P.load_profiles(path)) == ["good"]


def test_a_credential_cannot_be_written_into_a_profile(tmp_path):
    """The promise at the top of profiles.py. It was true because the one
    caller happened to build the right dict - and that caller builds it from a
    Session that holds a `Credentials` object two lines away
    (`menu._default_creds`). The file is plain YAML in the tool's home
    directory, meant to be diffed and handed around."""
    for key in ("password", "username", "enable_password", "creds", "secret"):
        with pytest.raises(P.ProfileError):
            P.save_profile("site-a", {"new_switch": "leaf-a-01", key: "hunter2"},
                           tmp_path / "profiles.yaml")

    assert not (tmp_path / "profiles.yaml").exists()


def test_everything_the_writer_takes_the_reader_gives_back(tmp_path):
    """One list for both ends, so the two cannot drift again: every key this
    module knows, written and read back."""
    path = tmp_path / "profiles.yaml"
    every = {
        "new_switch": "leaf-a-01",
        "save_raw": True, "manifest": True,
        "auto_snapshot": True, "split_by_location": True,
        "inventory": tmp_path / "inv.yaml",
        "output_dir": tmp_path / "out",
        "offline": tmp_path / "raw",
        "location_groups": {"Frankfurt": ["gx-11", "gx-12"]},
    }
    assert set(every) == P.KNOWN_KEYS, "a new key needs a line in this test"

    P.save_profile("all", every, path)

    assert set(P.load_profiles(path)["all"]) == P.KNOWN_KEYS
