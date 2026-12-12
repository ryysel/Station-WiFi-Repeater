# Сборка из исходников

На Linux понадобятся Git, Bash, GNU Make, GCC, binutils, pkg-config, autoconf, automake, libtool, flex, bison, gettext, curl, tar, xz, bzip2, zstd, Python 3.11+ с PyYAML, Rust с Cargo и rustup. Добавьте в `PATH` два кросс-комплекта musl с Linux UAPI headers (`aarch64-linux-musl-gcc` и `arm-linux-musleabihf-gcc`, а также соответствующие `ar`, `ranlib`, `strip`). Используйте свежую папку без пробелов. Все команды ниже — на ПК, не на станции.

## 1. Закреплённые версии

```sh
git clone https://github.com/ryysel/Station-WiFi-Repeater.git
cd Station-WiFi-Repeater
mkdir work && cd work
rustup target add aarch64-unknown-linux-musl armv7-unknown-linux-musleabihf
git clone https://github.com/nyakokitsu/luna.git luna
git -C luna checkout --detach 0b3d809a66c9f26d2ee4a1ff53f5b9638dccb865
git -C luna apply --check "$PWD/../luna-0.2.43.patch"
git -C luna apply "$PWD/../luna-0.2.43.patch"
git clone https://github.com/nyakokitsu/yam.git yam
git -C yam checkout --detach 8a23e989bdc3b5d5d98cf88d69ef4572a5210a44
cargo build --locked --manifest-path yam/Cargo.toml --bin yam
export YAM="$PWD/yam/target/debug/yam" YAM_PROFILES="$PWD/yam/platforms"
```

## 2. Два помощника PCM из Luna 0.2.43

Нужны штатные `luna-pcm-armhf` и `luna-pcm-arm64`, чтобы сохранить возможности Luna. Возьмите их из установленного YAM-пакета `yam/luna` 0.2.43 (`/data/yam/pkgs/yam/luna/current/share/luna/`) и положите на ПК в `work/pcm/`. Либо извлеките **только эти два файла** из имеющегося исходного `yam/luna` 0.2.43 в формате YAM (пример ниже). Это пользовательские программы Luna, не дамп прошивки. Файл `luna-…` без расширения из GitHub Releases — не YAM-архив.

```sh
mkdir -p pcm
for arch in arm64 armhf; do
  tar --zstd -xOf original-luna.yampkg "files/share/luna/luna-pcm-$arch" > "pcm/luna-pcm-$arch"
done
sha256sum pcm/*
```

[Упаковщик](../tools/pack.py) сверяет SHA-256 обоих помощников с проверенной парой 0.2.43. При несовпадении убедитесь, что взяли файлы той же версии. Исходная реализация находится в `media-output/pcm/` проекта Luna.

## 3. Сборка

```sh
bash ../tools/build.sh
(cd dist && sha256sum -c SHA256SUMS)
```

Скрипт загружает исходники по [списку с SHA-256](../tools/sources.list), собирает статические `iw`, `hostapd`, `hostapd_cli`, `iptables` и BusyBox с `udhcpd` и `timeout`. Динамические библиотеки на станции для них не нужны. Для `mango` используются программы ARMv7, для остальных целей — ARM64. Затем собирает модельные варианты Luna, формирует по два архива на каждую из 12 целей и проверяет каждый файл по манифесту. Готовые пакеты лежат в `work/dist/`.

Для повторной упаковки используйте новое имя каталога, например `bash ../tools/build.sh dist2`. Если меняли исходники статических утилит или параметры компиляции, начните со свежего `work`. Условия сторонних компонентов смотрите в их исходных деревьях и `share/luna/licenses` пакета. Для распространения сборок дополнительно учитывайте условия выдачи соответствующих исходников и перелинковки статических библиотек.

[Как установить и вернуться к исходному пакету](INSTALL.md) · [Проверки без колонки](../tests/README.md)

## Диагностика без установки

В `dist/radio-check.tar.gz` лежит автономная диагностика для обеих архитектур. Передайте только проверенный архив и выполните [инструкцию владельца](REPORT.md). Команды `report` и `probe` не требуют установки системных пакетов. В комплекте нет загрузчика экспериментальных модулей.
