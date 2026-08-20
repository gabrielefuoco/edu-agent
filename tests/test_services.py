import os
import pytest
from services.calendar_service import generate_ics_file

def test_generate_ics_file(tmp_path):
    output_file = str(tmp_path / "test_event.ics")
    res_path = generate_ics_file(
        date_str="2026-08-20",
        start_time="15:00",
        end_time="17:00",
        user_name="Marco Rossi",
        location="Biblioteca",
        filename=output_file
    )
    
    assert os.path.exists(res_path)
    with open(res_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    assert "BEGIN:VCALENDAR" in content
    assert "VERSION:2.0" in content
    assert "BEGIN:VEVENT" in content
    assert "Marco Rossi" in content
    assert "Biblioteca" in content
    assert "20260820T150000" in content
    assert "20260820T170000" in content
    assert "END:VEVENT" in content
    assert "END:VCALENDAR" in content
