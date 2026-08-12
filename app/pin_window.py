import copy
import math
import os
import time

from PySide6.QtCore import (
    QPointF,
    QRectF,
    QSizeF,
    QStandardPaths,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QMenu,
    QMessageBox,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

_TOOLS = [
    ("text", "文字"),
    ("line", "直线"),
    ("arrow", "箭头"),
    ("circle", "圆"),
    ("rect", "矩形"),
    ("pen", "涂鸦"),
    ("eraser", "橡皮擦"),
]

_BRUSH_SIZES = [("小", 2.0), ("中", 4.0), ("大", 8.0)]    # 线/箭头/圆/涂鸦 描边宽度 (屏幕px)
_FONT_SIZES = [("小", 16.0), ("中", 24.0), ("大", 36.0)]   # 文字字号
_ERASER_SIZES = [("小", 6), ("中", 12), ("大", 24)]        # 橡皮擦半径 (屏幕px)
_COLORS = [("白", QColor("#ffffff")), ("红", QColor("#e74c3c")),
           ("黄", QColor("#f1c40f")), ("蓝", QColor("#3498db")),
           ("绿", QColor("#2ecc71")), ("黑", QColor("#1e1e1e"))]
_HANDLE = 5
_MIN_SIZE = 40


def _draw_arrow(p: QPainter, a: QPointF, b: QPointF):
    angle = math.atan2(b.y() - a.y(), b.x() - a.x())
    head = 14.0
    spread = math.radians(22)
    p.drawLine(a, b)
    p.drawLine(b, QPointF(b.x() - head * math.cos(angle - spread),
                          b.y() - head * math.sin(angle - spread)))
    p.drawLine(b, QPointF(b.x() - head * math.cos(angle + spread),
                          b.y() - head * math.sin(angle + spread)))


def _dist_point_segment(pt: QPointF, a: QPointF, b: QPointF) -> float:
    dx, dy = b.x() - a.x(), b.y() - a.y()
    if dx == 0 and dy == 0:
        return math.hypot(pt.x() - a.x(), pt.y() - a.y())
    t = ((pt.x() - a.x()) * dx + (pt.y() - a.y()) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    px, py = a.x() + t * dx, a.y() + t * dy
    return math.hypot(pt.x() - px, pt.y() - py)


def _dist_segment_segment(a1: QPointF, a2: QPointF, b1: QPointF, b2: QPointF) -> float:
    return min(_dist_point_segment(b1, a1, a2), _dist_point_segment(b2, a1, a2),
               _dist_point_segment(a1, b1, b2), _dist_point_segment(a2, b1, b2))


def _sample_ellipse(rect: QRectF, n: int = 48) -> list:
    cx, cy = rect.center().x(), rect.center().y()
    rx, ry = rect.width() / 2, rect.height() / 2
    return [QPointF(cx + rx * math.cos(2 * math.pi * i / n),
                    cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _sample_rect(rect: QRectF, n: int = 48) -> list:
    pts = []
    x1, y1 = rect.left(), rect.top()
    x2, y2 = rect.right(), rect.bottom()
    for i in range(n):
        t = i / n
        if t < 0.25:
            pts.append(QPointF(x1 + (x2 - x1) * t * 4, y1))
        elif t < 0.5:
            pts.append(QPointF(x2, y1 + (y2 - y1) * (t - 0.25) * 4))
        elif t < 0.75:
            pts.append(QPointF(x2 - (x2 - x1) * (t - 0.5) * 4, y2))
        else:
            pts.append(QPointF(x1, y2 - (y2 - y1) * (t - 0.75) * 4))
    return pts


def _dist_segment_rect(a: QPointF, b: QPointF, rect: QRectF) -> float:
    if rect.contains(a) or rect.contains(b):
        return 0.0
    corners = [rect.topLeft(), rect.topRight(),
               rect.bottomRight(), rect.bottomLeft()]
    return min(_dist_segment_segment(a, b, corners[i], corners[(i + 1) % 4])
               for i in range(4))


def _proj_t(pt: QPointF, a: QPointF, d: QPointF, l2: float) -> float:
    return ((pt.x() - a.x()) * d.x() + (pt.y() - a.y()) * d.y()) / l2


def _split_points(pts: list, a: QPointF, b: QPointF, tol: float, min_count: int = 2):
    """按橡皮擦线段裁剪点列, 保留未被擦到的连续段。"""
    runs, cur = [], []
    for p in pts:
        if _dist_point_segment(p, a, b) > tol:
            cur.append(p)
        elif cur:
            if len(cur) >= min_count:
                runs.append(cur)
            cur = []
    if len(cur) >= min_count:
        runs.append(cur)
    return runs


def _split_line_ann(ann: dict, a: QPointF, b: QPointF, tol: float, min_len: float):
    """直线/箭头沿橡皮擦线段截断, 返回 0~2 段。"""
    A, B = ann["a"], ann["b"]
    if _dist_segment_segment(a, b, A, B) > tol:
        return ann
    d = B - A
    l2 = d.x() * d.x() + d.y() * d.y()
    if l2 <= 0:
        return [] if _dist_point_segment(A, a, b) <= tol else ann
    dl = math.sqrt(l2)
    t_a, t_b = _proj_t(a, A, d, l2), _proj_t(b, A, d, l2)
    t1 = max(0.0, min(t_a, t_b) - tol / dl)
    t2 = min(1.0, max(t_a, t_b) + tol / dl)
    if t1 <= 0 and t2 >= 1:
        return []
    out = []
    if t1 > 0:
        out.append({"type": "line", "a": A, "b": A + d * t1,
                    "w": ann.get("w"), "c": ann.get("c")})
    if t2 < 1:
        p = A + d * t2
        out.append({"type": "arrow" if ann["type"] == "arrow" else "line",
                    "a": p, "b": B, "w": ann.get("w"), "c": ann.get("c")})
    return [o for o in out if (o["b"] - o["a"]).manhattanLength() >= min_len]


def _split_ann(canvas, ann: dict, a: QPointF, b: QPointF, tol: float, min_len: float):
    """橡皮擦局部擦除标注: 命中处截断, 未命中原样返回。"""
    t = ann["type"]
    if t == "text":
        fm = QFontMetricsF(QFont("Microsoft YaHei",
                                 ann.get("fs", canvas._font_size / canvas.scale)))
        rect = QRectF(ann["pos"], QSizeF(fm.horizontalAdvance(ann["text"]), fm.height()))
        if _dist_segment_rect(a, b, rect) <= tol:
            return []
        return ann
    if t == "pen":
        pts = ann["points"]
        if not any(_dist_point_segment(p, a, b) <= tol for p in pts):
            return ann
        return [{"type": "pen", "points": run, "w": ann.get("w"), "c": ann.get("c")}
                for run in _split_points(pts, a, b, tol)]
    if t in ("line", "arrow"):
        return _split_line_ann(ann, a, b, tol, min_len)
    if t in ("circle", "rect"):
        pts = _sample_ellipse(ann["rect"], 96) if t == "circle" else _sample_rect(ann["rect"], 96)
        if not any(_dist_point_segment(p, a, b) <= tol for p in pts):
            return ann
        return [{"type": "pen", "points": run, "w": ann.get("w"), "c": ann.get("c")}
                for run in _split_points(pts, a, b, tol)]
    return ann


def _ann_origin(ann: dict) -> QPointF:
    t = ann["type"]
    if t == "text":
        return ann["pos"]
    if t in ("line", "arrow"):
        return ann["a"]
    if t in ("circle", "rect"):
        return ann["rect"].topLeft()
    return ann["points"][0]


def _translate_ann(ann: dict, dx: float, dy: float):
    t = ann["type"]
    if t == "text":
        ann["pos"] = QPointF(ann["pos"].x() + dx, ann["pos"].y() + dy)
    elif t in ("line", "arrow"):
        ann["a"] = QPointF(ann["a"].x() + dx, ann["a"].y() + dy)
        ann["b"] = QPointF(ann["b"].x() + dx, ann["b"].y() + dy)
    elif t in ("circle", "rect"):
        ann["rect"] = ann["rect"].translated(dx, dy)
    else:
        ann["points"] = [QPointF(p.x() + dx, p.y() + dy) for p in ann["points"]]


class _Canvas(QWidget):
    """画布: 显示截图与标注, 支持四角缩放和文字/直线/箭头/圆/涂鸦绘制。"""

    edit_requested = Signal()
    exit_edit_requested = Signal()
    close_requested = Signal()
    resize_requested = Signal(int, int)
    tool_changed = Signal(str)

    def __init__(self, image: QImage, parent=None):
        super().__init__(parent)
        self._image = image
        self._editing = False
        self._tool = "move"
        self._color_index = 1  # 默认红色
        self._annotations = []
        self._draft = None
        self._moving = None      # (annotation, grab点)
        self._resize = None      # (corner, 起始尺寸, 起始全局点)
        self._win_drag = None    # (起始全局点, 起始窗口位置)
        self._size_index = 0
        self._last_erase = None
        self._cursor_img = None
        self._undo_stack = []      # 每步为操作前标注快照
        self._undo_snapshot = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    @property
    def scale(self) -> float:
        if self._image.width() > 0:
            return self.width() / self._image.width()
        return 1.0

    def _to_img(self, pos: QPointF) -> QPointF:
        s = self.scale
        return QPointF(pos.x() / s, pos.y() / s)

    def set_editing(self, editing: bool):
        self._editing = editing
        self._draft = None
        self._resize = None
        self._moving = None
        self.set_tool("move")
        self.update()

    def set_tool(self, tool: str):
        tool = (
            tool
            if tool in ("move", "text", "line", "arrow", "circle", "rect", "pen", "eraser")
            else "move"
        )
        if tool == self._tool:
            return
        self._tool = tool
        self._draft = None
        self._cursor_img = None
        self.update()
        self.tool_changed.emit(tool)

    def cycle_brush_size(self) -> str:
        """循环切换笔刷大小 (小/中/大), 返回新档位名称。"""
        self._size_index = (self._size_index + 1) % len(_BRUSH_SIZES)
        return _BRUSH_SIZES[self._size_index][0]

    @property
    def _stroke_width(self) -> float:
        return _BRUSH_SIZES[self._size_index][1]

    @property
    def _font_size(self) -> float:
        return _FONT_SIZES[self._size_index][1]

    @property
    def _eraser_radius(self) -> int:
        return _ERASER_SIZES[self._size_index][1]

    def _corner_at(self, pos: QPointF):
        if not self._editing:
            return None
        w, h = self.width(), self.height()
        for name, c in (("tl", QPointF(0, 0)), ("tr", QPointF(w, 0)),
                        ("bl", QPointF(0, h)), ("br", QPointF(w, h))):
            if abs(pos.x() - c.x()) <= _HANDLE + 3 and abs(pos.y() - c.y()) <= _HANDLE + 3:
                return name
        return None

    def _annotation_at(self, img: QPointF):
        tol = 6.0 / self.scale
        for ann in reversed(self._annotations):
            t = ann["type"]
            if t == "text":
                fm = QFontMetricsF(QFont("Microsoft YaHei",
                                         ann.get("fs", self._font_size / self.scale)))
                rect = QRectF(ann["pos"], QSizeF(fm.horizontalAdvance(ann["text"]), fm.height()))
                rect = rect.adjusted(-tol, -tol, tol, tol)
                if rect.contains(img):
                    return ann
            elif t == "circle":
                if ann["rect"].adjusted(-tol, -tol, tol, tol).contains(img):
                    return ann
            elif t == "rect":
                if ann["rect"].adjusted(-tol, -tol, tol, tol).contains(img):
                    return ann
            elif t == "pen":
                bbox = QPolygonF(ann["points"]).boundingRect()
                if bbox.adjusted(-tol, -tol, tol, tol).contains(img):
                    return ann
            elif t in ("line", "arrow"):
                if _dist_point_segment(img, ann["a"], ann["b"]) <= tol:
                    return ann
        return None

    def _erase_stroke(self, a: QPointF, b: QPointF):
        """橡皮擦划过线段 a→b: 局部擦除标注, 不修改图片本身。"""
        tol = (self._eraser_radius + 3.0) / self.scale
        min_len = 3.0 / self.scale
        kept, changed = [], False
        for ann in self._annotations:
            res = _split_ann(self, ann, a, b, tol, min_len)
            if res is ann:
                kept.append(ann)
            else:
                changed = True
                kept.extend(res)
        if changed:
            self._annotations = kept
            self.update()

    @property
    def _color(self) -> QColor:
        return _COLORS[self._color_index][1]

    def cycle_color(self) -> str:
        """循环切换画笔颜色 (白/红/黄/蓝/绿/黑), 返回新颜色名称。"""
        self._color_index = (self._color_index + 1) % len(_COLORS)
        return _COLORS[self._color_index][0]

    def _make_ann(self, t: str, **kw) -> dict:
        """创建标注并固化当前笔刷宽度/字号/颜色 (绘制后不再受档位调节影响)。"""
        ann = {"type": t, "c": self._color.name(), **kw}
        if t == "text":
            ann["fs"] = self._font_size / self.scale
        else:
            ann["w"] = self._stroke_width / self.scale
        return ann

    def _valid_ann(self, ann: dict) -> bool:
        t = ann["type"]
        if t in ("line", "arrow"):
            return (ann["b"] - ann["a"]).manhattanLength() > 2 / self.scale
        if t in ("circle", "rect"):
            return ann["rect"].width() > 2 / self.scale or ann["rect"].height() > 2 / self.scale
        return True

    # ------------------------------------------------------------ 绘制

    def _render(self, p: QPainter, with_ui: bool = True):
        p.fillRect(QRectF(0, 0, self.width(), self.height()), QColor("#ffffff"))
        if self._image.isNull():
            return
        scaled = self._image.scaled(
            self.size(),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        p.drawImage(0, 0, scaled)

        s = self.scale
        p.scale(s, s)
        for ann in self._annotations:
            self._draw_annotation(p, ann)
        if self._draft is not None:
            self._draw_annotation(p, self._draft)

        if self._editing and with_ui:
            p.resetTransform()
            p.setPen(QPen(QColor("#2e86de"), 1.5))
            p.setBrush(QColor("#ffffff"))
            w, h = self.width(), self.height()
            for c in (QPointF(0, 0), QPointF(w, 0), QPointF(0, h), QPointF(w, h)):
                p.drawRect(QRectF(c.x() - _HANDLE, c.y() - _HANDLE,
                                  _HANDLE * 2, _HANDLE * 2))
            if self._tool == "eraser" and self._cursor_img is not None:
                r = self._eraser_radius
                p.setPen(QPen(QColor("#2e86de"), 1, Qt.PenStyle.DashLine))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(self._cursor_img * self.scale, r, r)

    def paintEvent(self, event):
        p = QPainter(self)
        self._render(p)

    def _draw_annotation(self, p: QPainter, ann: dict):
        color = QColor(ann.get("c", self._color.name()))
        t = ann["type"]
        if t == "text":
            font = QFont("Microsoft YaHei", ann.get("fs", self._font_size / self.scale))
            p.setFont(font)
            p.setPen(color)
            fm = QFontMetricsF(font)
            p.drawText(
                ann["pos"] + QPointF(0, fm.ascent()), ann["text"]
            )
            return
        pen = QPen(color, ann.get("w", self._stroke_width / self.scale))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        if t == "line":
            p.drawLine(ann["a"], ann["b"])
        elif t == "arrow":
            _draw_arrow(p, ann["a"], ann["b"])
        elif t == "circle":
            p.drawEllipse(ann["rect"])
        elif t == "rect":
            p.drawRect(ann["rect"])
        elif t == "pen":
            pts = ann["points"]
            if len(pts) >= 2:
                path = QPainterPath(pts[0])
                for pt in pts[1:]:
                    path.lineTo(pt)
                p.drawPath(path)

    # ------------------------------------------------------------ 鼠标

    def mousePressEvent(self, event):
        self.setFocus()
        pos = event.position()
        if not self._editing:
            if event.button() == Qt.MouseButton.LeftButton:
                self._win_drag = (event.globalPosition().toPoint(), self.window().pos())
            return
        if event.button() == Qt.MouseButton.RightButton:
            self._draft = None
            self.update()
            return
        corner = self._corner_at(pos)
        if corner:
            self._resize = (corner, (self.width(), self.height()),
                            event.globalPosition().toPoint())
            return
        img = self._to_img(pos)
        if self._tool == "eraser":
            self._undo_snapshot = copy.deepcopy(self._annotations)
            self._last_erase = img
            self._erase_stroke(img, img)
            return
        if self._tool == "move":
            ann = self._annotation_at(img)
            if ann is not None:
                self._undo_snapshot = copy.deepcopy(self._annotations)
                self._moving = (ann, img - _ann_origin(ann))
            else:
                self._undo_snapshot = None
                self._win_drag = (event.globalPosition().toPoint(), self.window().pos())
        elif self._tool in ("line", "arrow", "circle", "rect", "pen"):
            self._undo_snapshot = copy.deepcopy(self._annotations)
            if self._tool == "line":
                self._draft = self._make_ann("line", a=img, b=img)
            elif self._tool == "arrow":
                self._draft = self._make_ann("arrow", a=img, b=img)
            elif self._tool == "circle":
                self._draft = self._make_ann("circle", rect=QRectF(img, img))
            elif self._tool == "rect":
                self._draft = self._make_ann("rect", rect=QRectF(img, img))
            elif self._tool == "pen":
                self._draft = self._make_ann("pen", points=[img])

    def mouseMoveEvent(self, event):
        pos = event.position()
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            self._resize = None
            self._moving = None
            self._draft = None
            self._win_drag = None
        if self._editing and self._tool == "eraser":
            img = self._to_img(pos)
            if event.buttons() & Qt.MouseButton.LeftButton:
                self._cursor_img = None
                self._erase_stroke(self._last_erase, img)
                self._last_erase = img
            else:
                self._cursor_img = img
                self.update()
            return
        if self._resize:
            corner, (sw, sh), start = self._resize
            g = event.globalPosition().toPoint()
            dx, dy = g.x() - start.x(), g.y() - start.y()
            w = sw + dx if corner in ("tr", "br") else sw - dx
            w = max(_MIN_SIZE, int(round(w)))
            h = max(_MIN_SIZE, int(round(w * self._image.height() / self._image.width())))
            self.resize_requested.emit(w, h)
            return
        if self._moving is not None:
            ann, grab = self._moving
            origin = self._to_img(pos) - grab
            delta = origin - _ann_origin(ann)
            _translate_ann(ann, delta.x(), delta.y())
            self.update()
            return
        if self._draft is not None:
            img = self._to_img(pos)
            t = self._draft["type"]
            if t in ("line", "arrow"):
                self._draft["b"] = img
            elif t == "circle":
                a = self._draft["rect"].topLeft()
                self._draft["rect"] = QRectF(a, img).normalized()
            elif t == "rect":
                a = self._draft["rect"].topLeft()
                self._draft["rect"] = QRectF(a, img).normalized()
            elif t == "pen":
                self._draft["points"].append(img)
            self.update()
            return
        if self._win_drag is not None:
            g = event.globalPosition().toPoint()
            self.window().move(self._win_drag[1] + g - self._win_drag[0])
            return
        corner = self._corner_at(pos)
        if corner in ("tl", "br"):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif corner in ("tr", "bl"):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif self._editing and self._tool == "move" and self._annotation_at(self._to_img(pos)):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.unsetCursor()

    def mouseReleaseEvent(self, event):
        pos = event.position()
        if self._tool == "eraser" and self._editing:
            self._last_erase = None
            self._cursor_img = None
            self._push_undo()
            self.update()
            return
        if self._resize:
            self._resize = None
            self._undo_snapshot = None
            return
        if self._moving is not None:
            self._moving = None
            self._push_undo()
            return
        if self._draft is not None:
            ann = self._draft
            self._draft = None
            if self._valid_ann(ann):
                self._push_undo()
                self._annotations.append(ann)
            else:
                self._undo_snapshot = None
            self.set_tool("move")
            return
        if self._win_drag is not None:
            moved = event.globalPosition().toPoint() - self._win_drag[0]
            self._win_drag = None
            if not self._editing and moved.manhattanLength() <= 5:
                self.edit_requested.emit()
            return
        if self._editing and self._tool == "text":
            text, ok = QInputDialog.getText(self, "添加文字", "文字内容:")
            if ok and text.strip():
                self._push_undo()
                self._annotations.append(
                    self._make_ann("text", pos=self._to_img(pos), text=text.strip())
                )
            self.set_tool("move")
            self.update()

    def _push_undo(self):
        """把按下时记录的操作前快照压入撤销栈 (无快照则跳过)。"""
        if self._undo_snapshot is None:
            return
        if len(self._undo_stack) >= 50:
            self._undo_stack.pop(0)
        self._undo_stack.append(self._undo_snapshot)
        self._undo_snapshot = None

    def undo(self):
        """返回上一步操作 (撤销最近一次绘制/擦除/移动/添加文字)。"""
        if not self._undo_stack:
            return
        self._annotations = self._undo_stack.pop()
        self._draft = None
        self._moving = None
        self._undo_snapshot = None
        self.update()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        act_save = menu.addAction("另存为图片")
        act_undo = menu.addAction("返回上一步操作")
        act_undo.setEnabled(bool(self._undo_stack))
        act = menu.exec(event.globalPos())
        if act is act_save:
            self._save_as_image()
        elif act is act_undo:
            self.undo()

    def _save_as_image(self):
        default_dir = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.PicturesLocation
        ) or os.path.expanduser("~")
        name = time.strftime("贴图_%Y%m%d_%H%M%S.png")
        path, _ = QFileDialog.getSaveFileName(
            self, "另存为图片", os.path.join(default_dir, name),
            "PNG 图片 (*.png);;JPEG 图片 (*.jpg)",
        )
        if not path:
            return
        image = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.white)
        p = QPainter(image)
        self._render(p, with_ui=False)
        p.end()
        if not image.save(path):
            QMessageBox.warning(self, "贴图", "保存图片失败")

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self._editing:
                self.exit_edit_requested.emit()
            else:
                self.close_requested.emit()
        else:
            super().keyPressEvent(event)


class PinWindow(QWidget):
    """贴图窗口: 无边框置顶, 单击图片进入编辑 (缩放/文字/直线/箭头/圆/涂鸦/橡皮擦),
    查看模式左键拖动移动, Esc 关闭; 工具栏为独立悬浮窗口 (含编辑/关闭按钮),
    不遮挡图片, 随贴图窗口移动。"""

    def __init__(self, image: QImage, parent=None):
        super().__init__(parent)
        self.setWindowTitle("贴图")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        self._canvas = _Canvas(image)
        self._canvas.edit_requested.connect(self._enter_edit)
        self._canvas.exit_edit_requested.connect(self._finish_edit)
        self._canvas.close_requested.connect(self.close)
        self._canvas.resize_requested.connect(self._resize_pin)
        self._canvas.tool_changed.connect(self._set_tool)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._canvas)

        self._toolbar = self._build_toolbar()
        self._toolbar.show()
        self._place_toolbar()

        self.resize(image.width(), image.height())

    def _build_toolbar(self):
        bar = QWidget(None)
        bar.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        bar.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(4)

        self._btn_edit = QToolButton()
        self._btn_edit.setText("编辑")
        self._btn_edit.setCheckable(True)
        self._btn_edit.toggled.connect(self._on_edit_toggled)
        lay.addWidget(self._btn_edit)

        self._tool_buttons = {}
        for key, name in _TOOLS:
            btn = QToolButton()
            btn.setText(name)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, k=key: self._set_tool(k))
            lay.addWidget(btn)
            self._tool_buttons[key] = btn

        self._btn_size = QPushButton("笔刷:小")
        self._btn_size.setToolTip("切换笔刷大小 (小/中/大), 适用于文字/线/箭头/圆/涂鸦/橡皮擦")
        self._btn_size.clicked.connect(self._cycle_brush_size)
        lay.addWidget(self._btn_size)

        self._btn_color = QPushButton("颜色:红")
        self._btn_color.setToolTip("切换画笔颜色 (白/红/黄/蓝/绿/黑), 适用于文字/线/箭头/圆/矩形/涂鸦")
        self._btn_color.clicked.connect(self._cycle_color)
        lay.addWidget(self._btn_color)

        self._btn_done = QPushButton("完成")
        self._btn_done.clicked.connect(self._finish_edit)
        lay.addWidget(self._btn_done)

        self._btn_copy = QPushButton("复制")
        self._btn_copy.clicked.connect(self._copy_image)
        lay.addWidget(self._btn_copy)

        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.close)
        lay.addWidget(btn_close)

        self._toolbar = bar
        self._update_toolbar_state()
        return bar

    def _update_toolbar_state(self):
        editing = self._canvas._editing
        self._btn_edit.blockSignals(True)
        self._btn_edit.setChecked(editing)
        self._btn_edit.blockSignals(False)
        self._btn_done.setVisible(editing)
        self._btn_size.setVisible(editing)
        self._btn_color.setVisible(editing)
        for btn in self._tool_buttons.values():
            btn.setVisible(editing)
        self._place_toolbar()

    def _cycle_brush_size(self):
        name = self._canvas.cycle_brush_size()
        self._btn_size.setText("笔刷:" + name)

    def _cycle_color(self):
        name = self._canvas.cycle_color()
        self._btn_color.setText("颜色:" + name)

    def _on_edit_toggled(self, checked: bool):
        if checked:
            self._enter_edit()
        else:
            self._finish_edit()

    def _place_toolbar(self):
        tb = self._toolbar
        tb.adjustSize()
        x = self.x() + (self.width() - tb.width()) // 2
        y = self.y() - tb.height() - 6
        if y < 0:
            y = self.y() + self.height() + 6
        tb.move(x, y)

    def showEvent(self, event):
        super().showEvent(event)
        self._place_toolbar()

    def moveEvent(self, event):
        super().moveEvent(event)
        self._place_toolbar()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_toolbar()

    def closeEvent(self, event):
        self._toolbar.close()
        super().closeEvent(event)

    def _set_tool(self, tool: str):
        self._canvas.set_tool(tool)
        for key, btn in self._tool_buttons.items():
            btn.setChecked(key == tool)

    def _copy_image(self):
        image = QImage(self._canvas.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.white)
        p = QPainter(image)
        self._canvas._render(p, with_ui=False)
        p.end()
        QApplication.clipboard().setImage(image)
        self._btn_copy.setText("已复制")
        QTimer.singleShot(1200, lambda: self._btn_copy.setText("复制"))

    def _enter_edit(self):
        if self._canvas._editing:
            return
        self._canvas.set_editing(True)
        self._set_tool("move")
        self.raise_()
        self.activateWindow()
        self._canvas.setFocus()
        self._update_toolbar_state()

    def _finish_edit(self):
        if not self._canvas._editing:
            return
        self._canvas.set_editing(False)
        self._update_toolbar_state()

    def _resize_pin(self, w: int, h: int):
        self.resize(w, h)
