"""Неблокирующая загрузка фотографий с ограничением размера ответа."""

from collections import OrderedDict, deque

from PyQt6.QtCore import QBuffer, QByteArray, QFileInfo, QIODevice, QObject, QSize, Qt, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QImageReader, QPixmap
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt6.QtWidgets import QLabel

from forms.ui import icon


class PhotoLoader(QObject):
    ready = pyqtSignal(str)
    MAX_BYTES = 5 * 1024 * 1024
    MAX_PIXELS = 20_000_000

    def __init__(self, parent=None):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.cache = OrderedDict()
        self.pending = {}
        self.queue = deque()

    def request(self, source):
        if source in self.cache:
            self.cache.move_to_end(source)
            return self.cache[source]
        url = QUrl(source)
        if url.scheme() not in {"https", "http"}:
            value = self._read(QImageReader(source)) if QFileInfo(source).size() <= 10 * 1024 * 1024 else QPixmap()
            self._cache(source, value)
            return self.cache[source]
        if url.userInfo() or not url.host():
            return QPixmap()
        if source not in self.pending and source not in self.queue and len(self.queue) < 96:
            self.queue.append(source)
            self._start()
        return QPixmap()

    def _start(self):
        while self.queue and len(self.pending) < 6:
            source = self.queue.popleft()
            request = QNetworkRequest(QUrl(source))
            request.setTransferTimeout(8000)
            request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                                 QNetworkRequest.RedirectPolicy.SameOriginRedirectPolicy)
            reply = self.network.get(request)
            reply.setReadBufferSize(128 * 1024)
            data = QByteArray()
            self.pending[source] = reply
            reply.readyRead.connect(lambda r=reply, d=data: self._append(r, d))
            reply.finished.connect(lambda s=source, r=reply, d=data: self._finish(s, r, d))

    def _append(self, reply, data):
        if reply.isOpen():
            data.append(reply.readAll())
            if data.size() > self.MAX_BYTES:
                reply.abort()

    def _finish(self, source, reply, data):
        self.pending.pop(source, None)
        pixmap = QPixmap()
        if reply.error() == QNetworkReply.NetworkError.NoError:
            self._append(reply, data)
            if data.size() <= self.MAX_BYTES:
                buffer = QBuffer()
                buffer.setData(data)
                buffer.open(QIODevice.OpenModeFlag.ReadOnly)
                pixmap = self._read(QImageReader(buffer))
        self._cache(source, pixmap)
        reply.deleteLater()
        self.ready.emit(source)
        self._start()

    def _cache(self, source, pixmap):
        self.cache[source] = pixmap
        if len(self.cache) > 160:
            self.cache.popitem(last=False)

    @classmethod
    def _read(cls, reader):
        reader.setDecideFormatFromContent(True)
        if bytes(reader.format()).lower() not in {b"bmp", b"gif", b"jpeg", b"jpg", b"png", b"webp"}:
            return QPixmap()
        dimensions = reader.size()
        if not dimensions.isValid() or dimensions.width() * dimensions.height() > cls.MAX_PIXELS:
            return QPixmap()
        dimensions.scale(QSize(420, 420), Qt.AspectRatioMode.KeepAspectRatio)
        reader.setScaledSize(dimensions)
        reader.setAutoTransform(True)
        return QPixmap.fromImage(reader.read())


class ProductPhoto(QLabel):
    def __init__(self, product, loader, theme, width, height):
        super().__init__()
        self.loader = loader
        self.theme = theme
        self.source = product.image_source
        self.photo_size = QSize(width or 192, height - 8)
        self.setProperty("role", "photo")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if width:
            self.setFixedWidth(width)
        else:
            self.setMinimumWidth(48)
        self.setFixedHeight(height)
        self.setToolTip("Фото товара" if self.source else "Фотография отсутствует")
        if self.source and QUrl(self.source).scheme() in {"http", "https"}:
            loader.ready.connect(self.source_ready)
        theme.changed.connect(self.render)
        self.render()

    @pyqtSlot(str)
    def source_ready(self, source):
        if source == self.source:
            self.render()

    @pyqtSlot()
    def render(self):
        image = self.loader.request(self.source) if self.source else QPixmap()
        if image.isNull():
            image = icon("photo", self.theme.colors.muted).pixmap(20, 20)
        else:
            image = image.scaled(self.photo_size, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        self.setPixmap(image)

