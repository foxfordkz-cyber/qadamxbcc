# Выдача Android со страницы сайта

Основная кнопка и QR ведут на постоянную [страницу Android](https://saq-bol-bcc.zerdeliportald.workers.dev/download/android/). Обновление устанавливается поверх прежнего приложения своего канала. Сайт и кабинеты используют один сервер переводов. Локальные настройки и сеансы Android привязаны к идентификатору приложения.

| Где установлен предыдущий APK | Манифест | Пакет | Предыдущая сборка | Версия 2.9 |
| --- | --- | --- | --- | --- |
| Основная кнопка сайта и Honor | [current.json](../frontend/public/downloads/current.json), [team.json](../frontend/public/downloads/team.json) | `kz.qadamx.bccshield.demo` | Предыдущая командная сборка | Код 26 |
| Ранее установленная версия сайта | [legacy-website-2.9.json](../frontend/public/downloads/legacy-website-2.9.json) | `kz.qadamx.bccshield.website` | Предыдущая версия сайта | Код 16 |

Канонический build 24 с дизайном Айданы собран из `24e51149210c8fd4bc96815b457d2b7d55d7e537`. SHA-256 — `119355ceea55b6087c357006ae14b2f272a72de00538521948d68362ecdfebf1`, размер 10 754 120 байт. Сертификат — `0dd732df01a3c1d98ec7b2ebfbd448b7d783080bfc784845676df8eb10aad0ab`. Повторно проверены подпись, package, manifest, скачанные bytes и 40 файлов UI против исходной ревизии. Подтверждение прежней установки на Honor — историческое evidence; повторную физическую проверку владелец отменил 25 ноября. При наличии прежнего приложения с суффиксом .website командная версия устанавливается рядом с ним. Финальная ветка `integration/final-build24` объединяет исходники и релиз без пересборки неизменённого APK. В main изменения попадут только после review.

С 6 декабря манифесты в репозитории указывают на **build 26** (канал `persistent-demo`), который сайт раздаёт с 27 ноября. Он собран из `904f84e2ec7332a18691cbfbbc4b8d43d544b86d`, SHA-256 `8b7cb7d1c724bf3511c6b2175e30fd1a681bb9a072a09f87055758427241bfb2`, размер 10 760 760 байт, сертификат тот же. Файл взят с опубликованного сайта; перед коммитом проверены байты, подпись, package и versionCode. Сборка обращается к `saq-bol-mobile-staging.onrender.com`. Без этого файла в репозитории проверка перед деплоем сайта отказывала: она не публикует сборку старее опубликованной.

Для установки требуется Android 7.0 (API 24) или новее. Для входа и запросов к серверу нужен обновлённый Android System WebView или Chrome с движком Chromium версии 103 или новее. Сборка с сайта показывает подсказку об обновлении и ссылку на кошелёк в браузере, пока интерфейс не загрузился. На телефоне с более старым WebView командная сборка 14 может открыться без формы входа. В этом случае обновите WebView или откройте [командный веб-кошелёк](https://saq-bol-mobile.onrender.com/wallet/) в актуальном браузере.

Каждый манифест указывает исходную ревизию, сертификат, контрольную сумму и размер APK. Командный файл подписан и собран из указанной там ревизии. Разработчики запускают локальные эксперименты в отдельном приложении `.dev`.

## Сборка и проверка

Интеграция последующих изменений main подготовила отдельный локальный **кандидат
build 25**, source `051a50df2e920f528e96896b0ee8c9fd51ec3310`. Он успешно собран,
подпись и assets проверены, но физическая установка отложена пользователем.
`current.json`, `team.json`, QR и опубликованные bytes остаются на проверенном
build 24. Не заменять ими данные кандидата до его отдельной приёмки.
Метаданные — `evidence/final24/android25-candidate.json`.

25 ноября обнаружено повторное расхождение: deployment Cloudflare в 17:31 UTC
вернул публичный `current.json` на build 22 после подтверждённой публикации build 24
в 16:32 UTC. Инициатор нового deployment по этим данным не устанавливается.
В `npm run deploy:cloudflare` добавлен обязательный predeploy guard: сверяет
current/team, bytes и SHA как в исходных assets, так и в собранном `dist/client`,
проверяет текущий опубликованный номер, package и сертификат. При downgrade,
других bytes с тем же versionCode, несовпадении сборки или недоступности manifest
публикация останавливается. Проверки покрыты четырьмя тестами. Использовать именно
этот npm script; прямой вызов Wrangler не запускает guard.

Сначала `npm run build:cloudflare` и `npm run test:cloudflare`, затем
`npm run deploy:cloudflare -- --keep-vars`. Последний флаг сохраняет действующие
переменные Worker. Публикация сайта не является обновлением Render backend.

В рабочей копии нужного коммита выполните команды под JDK 21. На компьютере сборки требуется сохранённый ключ соответствующего канала.

```powershell
npm.cmd --prefix android-app ci
npm.cmd --prefix android-app run sync
Push-Location android-app/android
.\gradlew.bat assembleShowcase
Pop-Location
$sdkTools = Join-Path $env:ANDROID_HOME 'build-tools/36.0.0'
$source = git rev-parse HEAD
python android-app/scripts/stage-showcase.py android-app/android/app/build/outputs/apk/showcase/app-showcase.apk --channel team --source $source --sdk-tools $sdkTools --date (Get-Date -Format yyyy-MM-dd)
python android-app/scripts/verify-release.py --apksigner (Join-Path $sdkTools 'apksigner.bat')
```

Для командной сборки используйте `assembleShowcase`, `app/build/outputs/apk/showcase/app-showcase.apk` и `--channel team` на компьютере с ключом команды. Для нового APK увеличьте `versionCode`. Скрипт сверяет пакет и подпись с исторической сборкой выбранного канала, проверяет адрес сервера и сравнивает интерфейс APK с указанной ревизией.

После проверки установите APK поверх предыдущей версии через `adb install -r`. Убедитесь, что Android сохранил прежний пакет и открывает обновлённый кошелёк. Опубликуйте файл APK и манифест вместе со статической сборкой сайта. URL файла включает начало его SHA-256. Для возврата ссылок на прежний выпуск восстановите предыдущий deployment Cloudflare. Чтобы обновить уже установленный APK на устройстве, следующий выпуск должен иметь более высокий код версии.
