# Реестр модулей

Встроенные модули регистрируются в oracle_app.intelligence.modules через Module и Registry. Манифест содержит типы объектов, разрешения, схемы входа, результата и конфигурации. Сторонний код автоматически не устанавливается и не запускается.

Настройки включения, таймаута и интервала хранятся в module_settings. Лимит действует на модуль в одном процессе backend. Файлы обрабатываются в отдельных процессах с таймаутом и ограничением параллельности.

## Модули

- domain — DNS, RDAP и Certificate Transparency.
- email — синтаксис, MX, SPF, DMARC, DKIM по селектору, признаки временного домена.
- ip — обратный DNS и RDAP. Страна регистрации не определяет местоположение человека.
- website — HTTP, TLS, заголовки, метаданные, robots.txt и sitemap.xml.
- username — проверка предоставленных ссылок на публичные профили без поиска людей по имени.
- github — публичные сведения, языки, последние коммиты и зависимости из стандартных файлов корня.
- threat — CVE в NVD и CISA KEV, классификация хешей.
- image — размеры, формат, SHA-256, dHash и ограниченные EXIF.
- document — PDF, DOCX, XLSX, PPTX, TXT, JSON, CSV, текст и инфраструктурные индикаторы.

## Область

В поле области дела указывайте разрешённые цели по одной на строку. Примеры формата: example.com, https://example.com/path, owner/repository, CVE-2021-44228. Для email указывается полный адрес, для IP — точный адрес. Для проверки профилей нужны отдельные строки с именем и разрешёнными URL или их узлами.

HTTP-шлюз проверяет все DNS-адреса и закрепляет соединение за публичным IP. TLS проверяет исходное имя. Перенаправления отключены, кроме ограниченного списка узлов RDAP. Запросы ограничены временем и объёмом.

## Источники

- [HTTPX SNI](https://www.python-httpx.org/advanced/extensions/#sni_hostname)
- [dnspython](https://dnspython.readthedocs.io/en/stable/async-resolver-class.html)
- [GitHub REST API](https://docs.github.com/en/rest/repos/repos)
- [NVD](https://nvd.nist.gov/developers/vulnerabilities)
- [Зеркало CISA KEV](https://github.com/cisagov/kev-data)
- [Список временных доменов](https://github.com/disposable-email-domains/disposable-email-domains) используется через пакет disposable-email-domains.

