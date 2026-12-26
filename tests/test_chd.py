import hashlib
import pathlib
from subprocess import CompletedProcess
from unittest.mock import patch

import pytest

from verifydump.convert import ConversionException, convert_chd_to_normalized_redump_dump_folder
from verifydump.dat import Dat, Game, ROM
from verifydump.verify import verify_chd

PS2 = "Sony - PlayStation 2"
DVD_INFO = "Metadata:     Tag='DVD '  Index=0  Length=1 bytes\n"


@pytest.mark.parametrize("system", [PS2, "Sony - PlayStation Portable"])
def test_dvd_verified_as_iso(tmp_path, system):
    chd = tmp_path / "Test Game.chd"
    data = b"disc contents"
    dat = Dat(system)
    game = Game(chd.stem, dat)
    rom = ROM("Test Game.iso", len(data), hashlib.sha1(data).hexdigest(), game)
    dat.games.append(game)
    game.roms.append(rom)
    dat.roms_by_sha1hex[rom.sha1hex] = [rom]

    def run(args, **kwargs):
        if args == ["chdman", "info", "--input", str(chd)]:
            return CompletedProcess(args, 0, DVD_INFO)
        assert args[:-1] == ["chdman", "extractdvd", "--input", str(chd), "--output"]
        pathlib.Path(args[-1]).write_bytes(data)
        return CompletedProcess(args, 0)

    with patch("verifydump.convert.subprocess.run", side_effect=run):
        assert verify_chd(chd, dat, show_command_output=False, allow_cue_mismatches=False, extra_cue_source=tmp_path / "unused.zip") is game


def test_ps2_cd_still_uses_bincue(tmp_path):
    chd = tmp_path / "DVD Game.chd"
    info = "Input file: DVD Game.chd\nMetadata: Tag='CHT2' Index=0 Length=90 bytes\n"
    with patch("verifydump.convert.subprocess.run") as run, patch("verifydump.convert.normalize_redump_bincue_dump"):
        run.return_value = CompletedProcess([], 0, info)
        convert_chd_to_normalized_redump_dump_folder(chd, tmp_path, PS2, False)
    assert [call.args[0][:2] for call in run.call_args_list] == [["chdman", "info"], ["chdman", "extractcd"], ["binmerge", "--split"]]


@pytest.mark.parametrize("failure", ["info", "extractdvd"])
def test_chdman_failure_stops_conversion(tmp_path, failure):
    chd = tmp_path / "Game.chd"
    failed = CompletedProcess([], 1, "error")
    results = [failed] if failure == "info" else [CompletedProcess([], 0, DVD_INFO), failed]
    with patch("verifydump.convert.subprocess.run", side_effect=results) as run, pytest.raises(ConversionException) as error:
        convert_chd_to_normalized_redump_dump_folder(chd, tmp_path, PS2, False)
    assert error.value.converted_file_path == chd
    assert run.call_args.args[0][1] == failure
