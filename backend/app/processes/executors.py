"""The stage executors: the only names a stage's ``role_owner`` may take.

Roles refer to these names to say whose stages they may complete, so one job title
must have one spelling.
"""

EXECUTORS: tuple[str, ...] = (
    "PM",
    "Sales",
    "СЕО",
    "КПМВ",
    "ВОЕ",
    "Інженер",
    "Проєктант",
    "Кошторисник",
    "Бухгалтер",
    "Фінансист",
    "Менеджер з документообігу",
    "Менеджер з постачання",
    "Менеджер з тендерних закупівель",
    "Завсклад",
    "Працівник складу",
    "Виконавець робіт",
    "Майстер",
    "Замовник",
)
