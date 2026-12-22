# Сторонние компоненты

Исходный код приложения распространяется под GPL-3.0-or-later. При распространении сборок учитывайте также лицензии зависимостей.

- [PyQt6](https://riverbankcomputing.com/software/pyqt/) распространяется по GPLv3 или коммерческой лицензии. В этой сборке используется свободная редакция.
- [Qt](https://www.qt.io/licensing/open-source-lgpl-obligations) содержит собственные условия лицензирования.
- [FFmpeg](https://ffmpeg.org/legal.html) поставляется через imageio-ffmpeg. Используемая сборка Windows от gyan.dev содержит компоненты GPLv3. Исходники FFmpeg доступны на [странице выпусков](https://ffmpeg.org/releases/), сведения о сборках на [gyan.dev](https://www.gyan.dev/ffmpeg/builds/). Для версии 9.0.2 исходный архив находится [здесь](https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz).
- [Deno](https://github.com/denoland/deno) распространяется по MIT.
- [yt-dlp](https://github.com/yt-dlp/yt-dlp), [NumPy](https://github.com/numpy/numpy), [SciPy](https://github.com/scipy/scipy), [sounddevice](https://github.com/spatialaudio/python-sounddevice) и остальные зависимости сохраняют свои лицензии.

Для самостоятельной сборки установите зависимости из requirements.txt. При распространении бинарных сборок обеспечьте доступ к соответствующим исходникам и уведомлениям всех включённых компонентов.
