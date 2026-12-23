# Деплой и релизы

## Как устроено

| Ветка | Куда попадает | Бот | Адрес |
|---|---|---|---|
| `test` | тестовая копия | тестовый | `test.<домен>` |
| `main` | боевая копия | боевой | `app.<домен>` |

У каждой копии своя база и свой бот, данные не пересекаются.

## Обычная работа

1. Изменения пушатся в `test`. CI проверяет их и обновляет тестовую копию.
2. Проверяешь в тестовом боте.
3. Релиз: `gh pr create --base main --head test --title "Release"`, затем слияние этого Pull Request.
4. После слияния CI обновляет боевую копию.

CI собирает образы и кладёт их в GHCR с тегом коммита, сервер их только скачивает.

Прямой пуш в `main` запрещён: попасть туда можно только через Pull Request с зелёными проверками.

## Деплой и откат вручную

На сервере под пользователем `deploy`, в папке нужной копии:

```bash
cd /opt/energy/test
deploy/deploy.sh <полный sha коммита>   # образы этого коммита уже должны быть собраны в CI
deploy/rollback.sh                      # вернуть предыдущую версию, без сборки
cat .deploy/current .deploy/previous    # какая версия работает и куда вернёт откат
```

- Если новая версия не скачалась, упала на миграции или не запустилась, `deploy.sh` сам возвращает прежнюю и завершается с ошибкой.
- Повторный `rollback.sh` возвращает версию, с которой откатились.
- Откат возвращает код, но не базу (для базы — раздел «Бэкапы»). Поэтому миграции должны только добавлять: удалять или переименовывать колонку можно лишь в следующем релизе, когда её уже никто не использует.
- Старые образы занимают диск; убрать неиспользуемые старше 30 дней: `docker image prune -a --filter until=720h`.

## Отклонённые фото

Если фото не принято (слишком большое или это не фото), в таблицу `audit_logs` пишется, кто отправил, когда, в какой объект, имя файла, размер и причина. Последние 20 записей боевой копии (для тестовой — `energy-test-db-1`):

```bash
docker exec -i energy-production-db-1 sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
SELECT a.created_at AT TIME ZONE 'Europe/Kyiv' AS time, u.first_name, u.last_name, u.username, a.deal_id, a.details
FROM audit_logs a JOIN users u ON u.id = a.user_id
WHERE a.action = 'UPLOAD_REJECTED'
ORDER BY a.created_at DESC LIMIT 20;
SQL
```

## Бэкапы

Бэкапы лежат рядом с копиями, в `/opt/energy/backups/<копия>/`:

- `daily-….dump`, `deploy-….dump`, `manual-….dump` — база на момент времени (UTC в имени), дальше в имени — коммит, который тогда работал. Хранятся 14 последних ежедневных и по 5 остальных.
- `files/` — фото и документы, вместе с архивом удалённых. Одна копия на все дампы, она только пополняется.

Когда делаются:

- раз в сутки на боевой копии — по cron, см. настройку сервера ниже;
- перед миграциями каждого деплоя боевой копии (`APP_ENV=production`). Если бэкап не удался, деплой останавливается, продолжает работать прежняя версия;
- вручную: `deploy/backup.sh`.

Проверить, что ежедневный бэкап работает: `ls -l /opt/energy/backups/production`, журнал — `journalctl -t energy-backup`.

> Пока бэкапы лежат на том же диске, что и база. От ошибки или неудачной миграции они спасут, от поломки диска или потери сервера — нет. Внешнее хранилище — в #18.

### Восстановление

```bash
cd /opt/energy/production
ls -l /opt/energy/backups/production
deploy/restore.sh /opt/energy/backups/production/<имя>.dump
```

- Всё, что внесли в базу после этого дампа, в приложении пропадёт, поэтому скрипт просит подтверждение.
- Дамп сначала загружается в новую базу: если он испорчен, рабочая не пострадает. Приложение недоступно только на время замены, обычно меньше минуты.
- Прежняя база не удаляется, а переименовывается в `<база>_before_<время>`. Когда она точно не нужна: `docker exec energy-production-db-1 sh -c 'dropdb -U "$POSTGRES_USER" <имя>'`.
- Если скрипт остановился на миграциях, дамп сделан версией новее работающей: разверните коммит из имени дампа через `deploy/deploy.sh`.

На новом сервере: настроить его по разделу ниже, развернуть коммит из имени дампа, перенести папку `backups/production` целиком (дамп вместе с `files/`) и запустить ту же команду.

## Первичная настройка сервера (один раз)

Нужны Linux-VPS, домен с двумя A-записями (`test` и `app`) на его IP и два бота от @BotFather.

1. Установить Docker и Caddy.
2. Создать пользователя `deploy`, добавить его в группу `docker`.
3. Склонировать код:

   ```bash
   sudo mkdir -p /opt/energy && sudo chown deploy /opt/energy
   git clone -b test https://github.com/Shatilov789/energy-tg-webapp.git /opt/energy/test
   git clone https://github.com/Shatilov789/energy-tg-webapp.git /opt/energy/production
   ```

4. В каждой папке: `cp .env.deploy.example .env.deploy` и заполнить. Для боевой копии `APP_ENV=production`, `WEB_PORT=8080`. `APP_SECRET_KEY` — своя случайная строка для каждой копии (`openssl rand -hex 32`): им подписываются временные ссылки на скачивание файлов; боевая копия с ключом из примера или короче 32 символов не запустится.
5. Прописать домены в `/etc/caddy/Caddyfile` по образцу `deploy/Caddyfile.example`, выполнить `sudo systemctl reload caddy`.
6. Создать ключ только для деплоя: `ssh-keygen -t ed25519 -f deploy_key -N ""`, а `deploy_key.pub` добавить в `~deploy/.ssh/authorized_keys`.

7. Ежедневный бэкап боевой копии: `crontab -e` под пользователем `deploy`, строка

   ```
   0 1 * * * /opt/energy/production/deploy/backup.sh daily 2>&1 | logger -t energy-backup
   ```

## Репетиция на ПК (WSL вместо сервера)

Ubuntu 24.04 в WSL со своим Docker, отдельно от Docker Desktop: `wsl --install Ubuntu-24.04`, дальше пункты 1–4 выше, без Caddy. GitHub до ПК не достучится, поэтому `deploy.sh` запускается вручную.

- WSL выключает Ubuntu, когда в ней нет открытых окон. Пока копия нужна, держать открытым `wsl -d Ubuntu-24.04 -u deploy`; контейнеры поднимутся сами.
- Копия открывается на http://localhost:8081. Войти можно только через Telegram: для этого нужны https-туннель на порт 8081, его адрес в `WEBAPP_URL` и токен тестового бота в `.env.deploy`.

## Настройка GitHub (один раз)

В Settings → Secrets and variables → Actions:

| Тип | Имя | Значение |
|---|---|---|
| Secret | `DEPLOY_HOST` | IP сервера |
| Secret | `DEPLOY_USER` | `deploy` |
| Secret | `DEPLOY_SSH_KEY` | содержимое `deploy_key` |
| Secret | `DEPLOY_KNOWN_HOSTS` | вывод `ssh-keyscan <IP>` |
| Variable | `DEPLOY_ENABLED` | `true` |

До установки `DEPLOY_ENABLED` CI проверяет код и собирает образы, а шаг деплоя пропускается.

Кнопку «Відкрити CRM» в чате бот ставит сам при запуске, адрес берёт из `WEBAPP_URL`. Если в @BotFather у бота задан и URL Mini App, указать там адрес его копии: сам он не обновится.
