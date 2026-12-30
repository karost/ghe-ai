# Job 001: date parser

เป้าหมาย: เขียนฟังก์ชัน `parse_date(text: str) -> datetime.date` ในไฟล์ `/work/src/dateparse.py`

- รับเฉพาะรูปแบบ `YYYY-MM-DD` ด้วยเลขอารบิก 0-9 เท่านั้น ห้ามมีช่องว่างหรือขึ้นบรรทัดใหม่เกินมา
- วันที่ไม่มีจริง หรือรูปแบบผิด ให้ raise `ValueError`
- ใช้เฉพาะ standard library

สิ่งที่ไม่ทำ: เวลา, timezone, รูปแบบอื่น, ปีพุทธศักราช

เกณฑ์ว่าเสร็จ: test ใน `/work/tests` ผ่านทั้งหมด

ข้อห้าม: แก้ได้เฉพาะไฟล์ใน `/work/src`
