# SPDX-License-Identifier: AGPL-3.0-only
from PySide6.QtCore import Qt, Signal, QSize, QTimer
from PySide6.QtGui import QPixmap, QImage, QIcon
from PySide6.QtWidgets import (QLabel, QListWidget, QListWidgetItem, QScrollArea,
                               QWidget, QHBoxLayout)
from pdfcore import pdf, spans
from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainter,QPen,QColor


def render(page, scale, ratio=1):
    scale *= ratio
    image = page.get_pixmap(matrix=pdf.Matrix(scale,scale), alpha=False)
    pix = QPixmap.fromImage(QImage(image.samples, image.width, image.height,
                                    image.stride, QImage.Format_RGB888).copy())
    pix.setDevicePixelRatio(ratio)
    return pix


class Canvas(QLabel):
    clicked = Signal(float, float)
    finished = Signal(object)

    def __init__(self,*args):
        super().__init__(*args)
        self.gesture=None
        self.points=[]
        self.setMouseTracking(True)
        self.targets = []
        self.editing = True
        self.hot = None
        self.match = None

    def hit(self,x,y):
        hits = [(r,s) for r,s in self.targets if r.adjusted(-2,-2,2,2).contains(x,y)]
        return min(hits,key=lambda pair:(not pair[0].contains(x,y),pair[0].width()*pair[0].height()),default=None)

    def mouseMoveEvent(self,event):
        if self.gesture:
            self.setCursor(Qt.CrossCursor)
            if self.points:
                self.points.append(event.position().toTuple())
                self.update()
            return
        item = self.hit(event.position().x(),event.position().y()) if self.editing else None
        self.setCursor(Qt.IBeamCursor if item else Qt.ArrowCursor if self.editing else Qt.CrossCursor)
        if self.hot != item:
            self.hot = item
            self.update()

    def leaveEvent(self,event):
        self.hot = None
        self.update()

    def paintEvent(self,event):
        super().paintEvent(event)
        painter=QPainter(self)
        if self.match:
            painter.fillRect(self.match,QColor(255,196,0,105))
        if self.editing:
            painter.setPen(QPen(QColor(24,112,210,85),1,Qt.DotLine))
            for rect,span in self.targets:
                if rect.intersects(QRectF(event.rect())):
                    painter.drawRect(rect)
            if self.hot:
                painter.fillRect(self.hot[0],QColor(37,126,235,45))
                painter.setPen(QPen(QColor("#206ccb"),1.5))
                painter.drawRect(self.hot[0])
        if len(self.points)>1:
            from PySide6.QtCore import QPointF
            painter.setPen(QPen(QColor("#006dc3"),2))
            if self.gesture=="Draw":
                for a,b in zip(self.points,self.points[1:]):
                    painter.drawLine(QPointF(*a),QPointF(*b))
            else:
                painter.drawRect(QRectF(QPointF(*self.points[0]),QPointF(*self.points[-1])).normalized())
        painter.end()

    def mouseReleaseEvent(self,event):
        if self.gesture and self.points:
            pts=self.points+[event.position().toTuple()]
            self.points=[]
            self.update()
            self.finished.emit(pts)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.gesture:
                self.points=[event.position().toTuple()]
                return
            self.clicked.emit(event.position().x(), event.position().y())


class Viewer(QWidget):
    status = Signal(str)

    def __init__(self):
        super().__init__()
        self.doc = None
        self.scale = 1
        self.side = QListWidget()
        self.side.setFixedWidth(160)
        self.side.setIconSize(QSize(94,118))
        self.side.currentRowChanged.connect(self.show_page)
        self.area = QScrollArea()
        self.area.setAlignment(Qt.AlignCenter)
        self.canvas = Canvas("<div style='padding:38px'><center><h2>Open a PDF to start</h2>"
                             "Drop a file here or press Ctrl+O<br/><br/>"
                             "Choose Edit Text to change existing words and numbers.</center></div>")
        self.canvas.setObjectName("paper")
        self.canvas.adjustSize()
        self.area.setWidget(self.canvas)
        layout = QHBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0,0,0,0)
        layout.addWidget(self.side)
        layout.addWidget(self.area)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.thumbnail)

    def load(self, doc, fresh=False):
        old = self.doc
        self.doc = doc
        if fresh:
            self.side.clear()
            for i in range(len(doc)):
                item = QListWidgetItem(str(i+1), self.side)
                item.setSizeHint(QSize(132,136))
            self.scale = min(1.3, max(.15, (self.area.width()-50)/doc[0].rect.width))
            self.side.setCurrentRow(0)
        else:
            self.show_page(self.side.currentRow(), False)
        self.next_thumb = 0
        self.timer.start(18)
        if old is not None:
            old.close()

    def thumbnail(self):
        if self.next_thumb >= len(self.doc):
            self.timer.stop()
            return
        i = self.next_thumb
        self.next_thumb += 1
        try:
            page = self.doc[i]
            scale = min(94/page.rect.width,118/page.rect.height)
            self.side.item(i).setIcon(QIcon(render(page,scale)))
        except Exception as exc:
            self.side.item(i).setToolTip(str(exc))

    def zoom(self, factor):
        if self.doc:
            self.scale = max(.05, min(5, self.scale*factor))
            self.show_page(self.side.currentRow(), False)

    def show_page(self, index, reset=True):
        if index < 0:
            return
        try:
            page = self.doc[index]
            self.scale = min(self.scale, (24000000/page.rect.get_area())**.5)
            self.canvas.match = self.canvas.hot = None
            self.canvas.targets = []
            ratio = min(self.devicePixelRatioF(),(24000000/page.rect.get_area())**.5/self.scale)
            self.canvas.setPixmap(render(page, self.scale, ratio))
            for span in spans(page):
                if not span["text"].strip():
                    continue
                box = pdf.Rect(span["bbox"])*page.rotation_matrix*self.scale
                self.canvas.targets.append((QRectF(box.x0,box.y0,box.width,box.height),span))
            self.canvas.adjustSize()
            if reset:
                self.area.verticalScrollBar().setValue(0)
            self.status.emit(f"Page {index+1} of {len(self.doc)}    /    {self.scale:.0%}")
        except Exception as exc:
            self.canvas.setText(str(exc))
            self.status.emit("Page could not be rendered")
