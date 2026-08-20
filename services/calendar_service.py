def generate_ics_file(date_str: str, start_time: str, end_time: str, user_name: str, location: str, filename="evento.ics") -> str:
    clean_date = date_str.replace("-", "")
    st = (start_time or "00:00").replace(":", "")
    et = (end_time or "23:59").replace(":", "")
    if len(st) == 4:
        st += "00"
    if len(et) == 4:
        et += "00"
        
    dt_start = f"{clean_date}T{st}"
    dt_end = f"{clean_date}T{et}"
    
    ics_content = (
        "BEGIN:VCALENDAR\r\n"
        "VERSION:2.0\r\n"
        "PRODID:-//EduAgent//IT\r\n"
        "BEGIN:VEVENT\r\n"
        f"SUMMARY:Sessione Edu: {user_name}\r\n"
        f"DTSTART:{dt_start}\r\n"
        f"DTEND:{dt_end}\r\n"
        f"LOCATION:{location or ''}\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )
    with open(filename, "w", encoding="utf-8") as f:
        f.write(ics_content)
    return filename
