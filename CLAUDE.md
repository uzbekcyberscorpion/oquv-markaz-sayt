# Loyiha qoidalari

- Flask + toʻgʻridan-toʻgʻri SQL (`markaz/db.py`). SQLite va PostgreSQL ikkalasida ishlashi kerak: `?` belgilaridan foydalaning, `db.insert`/`db.update` yordamchilari bor.
- Sxema `db.SCHEMA` da `CREATE TABLE IF NOT EXISTS` bilan. Mavjud jadvalga ustun qoʻshsangiz, ALTER TABLE migratsiyasini ham yozing.
- Har bir POST formada `{% include "admin/_csrf.html" %}` yoki `csrf` hidden input boʻlishi shart (`/api/` dan tashqari).
- Interfeys matnlari oʻzbek lotin yozuvida, ʻ va ʼ belgilari bilan.
- Testlar: `python -m pytest`.
