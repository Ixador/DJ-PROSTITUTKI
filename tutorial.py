from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                             QProgressBar)


LESSONS = (
    ("Музыкальная библиотека", "Нажмите «Папка с музыкой» и выберите корневую папку. "
     "Поиск фильтрует треки. Перетащите файл из списка на деку или в очередь.", "Пульт диджея", 0),
    ("Две деки", "Загрузите по треку на каждую деку. Кнопка ▶ запускает и ставит на паузу. "
     "Перетаскивайте пластинку для скретча и перемотки. Нажатие на волну меняет позицию.", "Пульт диджея", 0),
    ("Плавный переход", "Кроссфейдер смешивает деки. Громкость, усиление и эквалайзер "
     "помогают выровнять уровни. «Синхр.» подгоняет темп в пределах диапазона слайдера.", "Пульт диджея", 0),
    ("Пэды", "Выберите режим над пэдами. Метки сохраняются первым нажатием, "
     "повторное нажатие переносит к метке. ПКМ по сэмплу выбирает звуковой файл. "
     "Петли и скретч работают во время воспроизведения.", "Пульт диджея", 0),
    ("Инструменты", "В меню «Инструменты» доступны эффекты, запись микса в WAV, "
     "выбор аудиоустройства, настройка BPM и локальное разделение на ударные, центр "
     "и боковые каналы. Разделение приблизительное.", "Открыть инструменты", 3),
    ("Автомикс", "Откройте «Автомикс». Перетащите треки из библиотеки в очередь, "
     "измените их порядок, выберите длительность перехода и запустите очередь.", "Автомикс", 1),
    ("Поиск и загрузка", "В разделе загрузки выберите поиск по названию и площадку. "
     "Выберите результат, формат и папку. Доступность зависит от площадки. "
     "Скачивайте материалы, на которые у вас есть права.", "Загрузка", 2),
)


class Tutorial(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.index = 0
        self.setWindowTitle("Обучение · DJ PROSTITUTKI")
        self.resize(490, 260)
        layout = QVBoxLayout(self)
        self.step = QLabel()
        self.step.setStyleSheet("color:#27c6d9;font-weight:600;")
        layout.addWidget(self.step)
        self.title = QLabel()
        self.title.setStyleSheet("font-size:21px;font-weight:700;")
        layout.addWidget(self.title)
        self.body = QLabel()
        self.body.setWordWrap(True)
        layout.addWidget(self.body, 1)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, len(LESSONS))
        layout.addWidget(self.progress)
        row = QHBoxLayout()
        self.back = QPushButton("← Назад")
        self.back.clicked.connect(lambda: self.move(-1))
        self.open = QPushButton()
        self.open.clicked.connect(self.open_section)
        self.next = QPushButton()
        self.next.clicked.connect(self.advance)
        for b in (self.back, self.open, self.next):
            row.addWidget(b)
        layout.addLayout(row)
        self.refresh()

    def move(self, delta):
        self.index = max(0, min(len(LESSONS)-1, self.index+delta))
        self.refresh()

    def advance(self):
        if self.index == len(LESSONS)-1:
            self.accept()
        else:
            self.move(1)

    def refresh(self):
        title, body, action, _ = LESSONS[self.index]
        self.step.setText(f"УРОК {self.index+1} / {len(LESSONS)}")
        self.title.setText(title)
        self.body.setText(body)
        self.open.setText(action)
        self.back.setEnabled(self.index > 0)
        self.next.setText("Готово" if self.index == len(LESSONS)-1 else "Далее →")
        self.progress.setValue(self.index+1)

    def open_section(self):
        section = LESSONS[self.index][3]
        if section == 3:
            self.window.open_tools(0)
        else:
            self.window.switch(section)
