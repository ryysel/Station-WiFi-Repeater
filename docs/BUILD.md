# Сборка из исходников

На Linux понадобятся Git, Bash, GNU Make, GCC, binutils, pkg-config, autoconf, automake, libtool, flex, bison, gettext, curl, patch, tar, xz, bzip2, zstd, Python 3.11+ с PyYAML, Rust с Cargo и rustup. Добавьте в `PATH` два кросс-комплекта musl с Linux UAPI headers (`aarch64-linux-musl-gcc` и `arm-linux-musleabihf-gcc`, а также соответствующие `ar`, `ranlib`, `strip`). Используйте свежую папку без пробелов. Все команды ниже — на ПК, не на станции.

## 1. Закреплённые версии

```sh
git clone --branch feature/standalone-binary https://github.com/ryysel/Station-WiFi-Repeater.git
cd Station-WiFi-Repeater
mkdir work && cd work
rustup target add aarch64-unknown-linux-musl armv7-unknown-linux-musleabihf
git clone https://github.com/nyakokitsu/yam.git yam
git -C yam checkout --detach 8a23e989bdc3b5d5d98cf88d69ef4572a5210a44
cargo build --locked --manifest-path yam/Cargo.toml --bin yam
export YAM="$PWD/yam/target/debug/yam" YAM_PROFILES="$PWD/yam/platforms"
```

## 2. Собрать пакет

Luna, её исходники и PCM-файлы для сборки не нужны. Версии Rust-библиотек закреплены в `Cargo.lock`. Используйте актуальный стабильный Rust. Скрипт загружает TweetNaCl.js 1.0.3 с проверкой SHA-256 и встраивает его в страницу вместе с `panel/transport.js`. При работе колонки запросов к CDN нет.

```sh
bash ../tools/build.sh
(cd dist && sha256sum -c SHA256SUMS)
```

Скрипт загружает исходники по [списку с SHA-256](../tools/sources.list), собирает статические `iw`, `hostapd`, `hostapd_cli`, `iptables` и BusyBox с `udhcpd` и `timeout`. Динамические библиотеки на станции для них не нужны. Для `mango` используются программы ARMv7, для остальных целей — ARM64. Затем собирает `station-wifi-repeater` и `wifi-command` для обеих архитектур, формирует по одному YAM-архиву на каждую из 12 целей и проверяет все файлы по манифесту. Готовые пакеты лежат в `work/dist/`.

Для отдельных интерфейсов P2P-GO сборка применяет [патч к hostapd 2.11](../tools/hostapd-keep-go.patch). По параметру `station_keep_go=1` он проверяет уже созданную роль вместо переключения в AP. Для обычной точки этот параметр не передаётся. Проверка роли повторяется после запуска, до включения пересылки. Не подменяйте комплектный `hostapd` системным.

Для повторной упаковки используйте новое имя каталога, например `bash ../tools/build.sh dist2`. Если меняли исходники статических утилит или параметры компиляции, начните со свежего `work`. Условия сторонних компонентов смотрите в их исходных деревьях и `share/luna/plugins/station-wifi.engine/licenses` пакета. Для распространения сборок дополнительно учитывайте условия выдачи соответствующих исходников и перелинковки статических библиотек.

[Как установить и вернуться к исходному пакету](INSTALL.md) · [Проверки без колонки](../tests/README.md)

## Диагностика без установки

В `dist/radio-check.tar.gz` лежит автономная диагностика для обеих архитектур. Передайте только проверенный архив и выполните [инструкцию владельца](REPORT.md). Команды `report` и `probe` не требуют установки системных пакетов. В комплекте нет загрузчика экспериментальных модулей.

На канале 44 в режиме GO патч также помещает DS Parameter Set сразу после Supported Rates в заголовок маяка. На физической Мини 2 без него наблюдались `AP-ENABLED` при отказе `WIFI_CMD_START_AP` и отсутствие клиентов. Для W1 DS Parameter Set нужен в хвосте маяка на 5 ГГц. Контроллер на время пробы переключает штатный режим 130 → 6, возвращает 130 и ни при каких условиях не удаляет `p2p0`. Параметры профиля устанавливает сама служба после пассивной сверки радио. Аварийный сброс по аппаратному таймеру из лабораторных испытаний в пакет не входит.
