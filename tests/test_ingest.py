from betting import ingest


def test_only_the_current_season_is_downloaded_again():
    refreshed = {s.path.stem for s in ingest.sources() if s.refresh}
    assert refreshed == {str(ingest.CURRENT_SEASON)}


def test_half_written_files_are_rejected(tmp_path):
    good, bad = tmp_path / "good.parquet", tmp_path / "bad.parquet"
    good.write_bytes(b"PAR1 data PAR1")
    bad.write_bytes(b"PAR1 data")
    assert ingest.looks_complete(good) and not ingest.looks_complete(bad)
