# Сведения о сборке 5.0.0

Сборка выполнена для Windows x64. Список версий пакетов сохранён в [requirements-build-lock.txt](requirements-build-lock.txt). Для воспроизведения установите эти пакеты в виртуальное окружение и выполните build.ps1.

## Исходники компонентов

- [PyQt6 6.12.2](https://pypi.org/project/PyQt6/6.12.2/#files) и [Qt 6](https://download.qt.io/official_releases/qt/) доступны на сайтах поставщиков.
- [FFmpeg 9.0.2](https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz) поставляется через imageio-ffmpeg. [Сборка gyan.dev](https://github.com/GyanD/codexffmpeg/releases/tag/9.0.2) использует статические библиотеки. Их перечень выводится командой ffmpeg -version.
- [Deno 2.9.9](https://github.com/denoland/deno/tree/v2.9.9) используется для обработки запросов YouTube.
- Исходники остальных пакетов доступны по ссылкам на их страницы в PyPI. Условия распространения перечислены в [THIRD_PARTY.md](THIRD_PARTY.md).

Для распространения сборок проверьте условия лицензий включённых библиотек и предоставьте соответствующие исходники и уведомления.
