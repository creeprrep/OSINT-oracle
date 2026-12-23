# API

Префикс /api/v1. Интерактивная документация доступна на /docs.

## Состояние

- GET /health — состояние процесса.
- GET /ready — проверка ревизии базы, при сбое 503.

## Расследования

- GET, POST /cases — список и создание.
- GET, PUT, DELETE /cases/{case_id} — чтение, полное обновление и удаление дела.
- GET /cases/{case_id}/summary — статистика.
- GET, POST /cases/{case_id}/{entities|relations|notes} — список и создание.
- GET, PUT, DELETE /cases/{case_id}/{entities|relations|notes}/{record_id} — операции с записью.
- GET /cases/{case_id}/events — журнал.
- GET /cases/{case_id}/entities/{record_id}/duplicates — возможные дубликаты по типу и значению.
- POST /cases/{case_id}/entities/{record_id}/merge — ручное объединение в target_id.

Списки принимают limit (1–200) и offset. Список объектов также принимает q и entity_type. Поиск подстроки учитывает регистр SQLite. PUT заменяет редактируемые поля целиком. Удаление дела удаляет связанные записи. Удаление объекта удаляет его связи.

При объединении исходные поля сохраняются в заметке, связи переносятся к целевому объекту. Связи с самим собой удаляются. Поля целевого объекта остаются без изменений. Автоматического объединения нет.

Ошибки API содержат error.code и error.message. Доступ к записям проверяется по case_id.


## Исследования

- GET /intelligence/modules — реестр модулей и настройки.
- PATCH /intelligence/modules/{name} — изменить настройки модуля.
- GET /cases/{case_id}/observations — история с параметрами limit, offset и q.
- POST /cases/{case_id}/intelligence/{name} — запустить сетевой модуль.
- POST /cases/{case_id}/intelligence/{name}/file — обработать файл.

Для сетевых модулей цель должна входить в область дела. Форматы целей и ограничения описаны в [реестре](plugins.md).
## Граф

- GET /cases/{case_id}/graph — объекты, связи, последняя версия раскладки.
- POST /cases/{case_id}/graph/layouts — сохранить positions, viewport и expected_revision. Конфликт версии возвращает 409.
- GET /cases/{case_id}/graph/layouts — список версий с limit и offset.
- GET /cases/{case_id}/graph/layouts/{revision} — координаты и область просмотра версии.
- GET /cases/{case_id}/graph/events — журнал объектов, связей и раскладок с limit и offset.

Координаты привязаны к объектам текущего дела. Удалённые объекты нельзя сохранить в новой раскладке. Граф ограничен 2000 объектами и 5000 связями.

## Задачи исследований

- POST /cases/{case_id}/tasks — поставить сетевую проверку в очередь.
- POST /cases/{case_id}/tasks/file/{module}?filename=... — поставить обработку файла в очередь, тело запроса содержит файл.
- GET /cases/{case_id}/tasks — последние 100 задач дела.
- POST /cases/{case_id}/tasks/{task_id}/cancel — отменить задачу.
- POST /cases/{case_id}/tasks/{task_id}/retry — повторить неуспешную, отменённую или прерванную задачу.
- GET /cases/{case_id}/tasks/{task_id}/logs — журнал задачи.
- WebSocket /cases/{case_id}/tasks/stream — изменения списка задач. Origin должен быть разрешён в конфигурации.

Состояние очереди и ограничения хранения описаны в [отчёте Phase 5](phase-5-report.md).
