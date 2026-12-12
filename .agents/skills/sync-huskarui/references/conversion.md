# C++ -> PySide6 移植指南

配套 `SKILL.md` 使用。只处理 `src/cpp` 与 `gallery/cpp` 中需要移植的变更；QML/资源/主题/着色器已经由同步脚本复制。

## 1. 先判断文件要不要移植

| 上游文件 | 处理方式 |
| --- | --- |
| `src/cpp/husapp.{h,cpp}` | 移植到 `pyhuskarui/src/pyhuskarui/husapp.py` |
| `src/cpp/controls/husiconfont.*` | `controls/husiconfont.py` |
| `src/cpp/controls/husqrcode.*` | `controls/husqrcode.py`（二维码算法在 `controls/qrcodegen.py`） |
| `src/cpp/controls/huswatermark.*` | `controls/huswatermark.py` |
| `src/cpp/items/husborder.*` | `items/husborder.py` |
| `src/cpp/items/husradius.*` | `items/husradius.py` |
| `src/cpp/items/husrectangle.*` | `items/husrectangle.py` |
| `src/cpp/theme/huscolorgenerator.*` | `theme/huscolorgenerator.py` |
| `src/cpp/theme/husradiusgenerator.*` | `theme/husradiusgenerator.py` |
| `src/cpp/theme/hussizegenerator.*` | `theme/hussizegenerator.py` |
| `src/cpp/theme/hussystemthemehelper.*` | `theme/hussystemthemehelper.py` |
| `src/cpp/theme/hustheme.*` | `theme/hustheme.py` |
| `src/cpp/theme/husthemefunctions.*` | `theme/husthemefunctions.py` |
| `src/cpp/utils/husapi.*` | `utils/husapi.py` |
| `src/cpp/utils/husasynchasher.*` | `utils/husasynchasher.py` |
| `src/cpp/utils/husrouter.*` | `utils/husrouter.py` |
| `src/cpp/models/*` | **跳过**：`QQmlTreeModel` 等由新版 PySide6 / Qt 提供 |
| `src/cpp/controls/qquick*` | **跳过**：低版本 Qt 的 SpinBox 兼容实现 |
| `src/cpp/husglobal.h`、`husdefinitions.h`、`huskaruiplugin.cpp` | **跳过**：构建胶水 |
| `*_p.h` 私有头 | **跳过**：实现细节，除非 Python 侧也需要同样的私有结构 |
| `src_impl/**` | **跳过**：`HusWindowAgent` 无法机械转换为 PySide6；本地已有手写实现，不要因同步去改它 |
| `gallery/cpp/main.cpp` | `gallery/main.py` |
| `gallery/cpp/customtheme.*` | `gallery/customtheme.py` |
| `gallery/cpp/themeswitchitem.*` | `gallery/themeswitchitem.py` |
| `gallery/cpp/creator.*`、`datagenerator.*` | 本地尚未移植，保持现状，除非用户明确要求 |

判断“新组件”的最快方式：同步脚本的“需要人工处理的移植项”会列出没有 Python 对应文件的 C++ 模块；再加上 changelog 里提到的组件名，两者求并集。

## 2. PySide6 绑定惯例

每个 Python 模块顶部：

```python
from PySide6.QtCore import QObject, Property, Signal, Slot
from PySide6.QtQml import QmlElement

QML_IMPORT_NAME = "HuskarUI.Basic"
QML_IMPORT_MAJOR_VERSION = 1
```

Gallery 模块的 `QML_IMPORT_NAME` 是 `"Gallery"`，`HusWindowAgent` 是 `"HuskarUI.Impl"`（但本指南不处理后者）。

### 属性与信号

C++：

```cpp
Q_PROPERTY(int count READ count WRITE setCount NOTIFY countChanged FINAL)
signals:
    void countChanged();
```

Python：

```python
@QmlElement
class HusThing(QObject):
    countChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._count = 0

    @Property(int, notify=countChanged)
    def count(self) -> int:
        return self._count

    @count.setter
    def count(self, value: int):
        if self._count == value:
            return
        self._count = value
        self.countChanged.emit()
```

规则：

- 信号是类属性，必须在 `__init__` 之前声明。
- getter 与 setter 使用同一个方法名；setter 用 `@属性名.setter`。
- setter 里先比较再赋值、比较通过后发信号，保持与 C++ 一致。
- `qreal` -> `float`，`int`/`uint8_t` -> `int`，`QString` -> `str`，`QUrl` -> `QUrl`，`QColor` -> `QColor`，`QVariantMap` -> `dict`，`QStringList` -> `list`。
- 只读指针属性：`@Property(HusIconSettings, constant=True)`。
- `Q_ENUM` 子类型：在类内定义 `class Kind(Enum): ...`，再在类体内调用 `QEnum(Kind)`；对 QML 暴露为 `int` 时使用 `@Property(int, ...)`。

### 可调用函数

`Q_INVOKABLE` / `public slots` 改为 `@Slot(...)`：

```python
@Slot(result=dict)
def getQueryParams(self) -> dict: ...

@Slot(str, result=bool)
def setText(self, text: str) -> bool: ...
```

返回 `QVariantMap` 用 `result=dict`，返回 `QVariantList` 用 `result=list`；参数类型按 Python 类型写。

### 单例

C++：

```cpp
QML_SINGLETON
QML_NAMED_ELEMENT(DataGenerator)
```

Python：

```python
@QmlElement
@QmlSingleton
class DataGenerator(QObject):
    @staticmethod
    def create(engine: QQmlEngine) -> "DataGenerator":
        return DataGenerator()
```

- 无初始化逻辑时可以省略 `create`，直接使用默认构造函数（参考 `HusTheme`）。
- PySide6 没有 `QML_NAMED_ELEMENT`；**Python 类名就是 QML 类型名**，所以类名必须与 C++ 的 `QML_NAMED_ELEMENT` 完全一致。
- 不可创建的类型用 `@QmlUncreatable("...")`（参考 `HusRouterHistory`）。

### 注册

新模块必须在 `pyhuskarui/src/pyhuskarui/husapp.py` 中 import：

```python
from .items.husnewthing import *
```

`@QmlElement` 在模块被 import 时完成注册。漏掉这一步的典型症状是 QML 报 `HusNewThing is not a type`。

Gallery 的 Python 类在 `gallery/main.py` 中 import（现有 `customtheme`、`themeswitchitem` 就是如此）。

## 3. 新增组件检查清单

每新增一个组件，按顺序确认：

1. **Python 实现**（如果它有 C++ 后端）：放到 `controls/`、`items/`、`theme/` 或 `utils/`，带 Apache 许可证头，类名与 QML 类型名一致。
2. **注册**：在 `husapp.py` import；Gallery 类在 `gallery/main.py` import。
3. **文档源**：在 `utils/src/utils/extract_docs.py` 的 `sources_table` 加键。纯 QML 组件指向它的 QML 文件；C++ 组件指向 Python 实现文件（可参考 `HusBorder`、`HusTheme` 的写法）。
4. **主题**（如果组件有 `<Component>.json`）：在 `theme/hustheme.py` 补三处：
   - `Component` 枚举成员；
   - 类体内的 `HusXxxChanged = Signal()`；
   - `@Property(dict, notify=HusXxxChanged)` 的 getter（初始化循环会自动创建 `_HusXxx` 字典）。
5. **QML / 资源 / 着色器 / 设计器 / 示例页**：同步脚本已复制，不需要手工登记 qrc；`init` 会重建 `qmldir`、`.qrc`、`*_rc.py`。
6. **Gallery 页面**：新 `Exp*.qml` 随 `gallery/ui` 复制；`Global.qml` 的 `galleryModel` 也随复制更新。若页面引用了新的 C++ 单例，补 Python 实现并在 `gallery/main.py` import。

## 4. 已验证的转换示例

`HusBorder` 的 C++ 基类是 `QQuickPen`，Python 侧没有直接对应，所以用 `QObject` + 同名属性 + `isValid()`：

```python
@QmlElement
class HusBorder(QObject):
    widthChanged = Signal()
    colorChanged = Signal()
    styleChanged = Signal()
    pixelAlignedChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self._width = 1.0
        self._color = QColor(Qt.GlobalColor.transparent.value)
        self._style = int(Qt.PenStyle.SolidLine.value)
        self._pixelAligned = True
```

注意：现有 `items/husborder.py` 里 `_style` 的初始化写成了 `QColor(Qt.PenStyle.SolidLine.value)`，而属性声明是 `@Property(int)`，二者不一致。移植或校对时以 C++ 的 `int` 语义为准，不要照抄这个写法。

对照文件：

- `F:/program/Git_Project/HuskarUI/src/cpp/items/husborder.h`
- `pyhuskarui/src/pyhuskarui/items/husborder.py`

移植时优先找“上游同类组件的现有 Python 实现”当模板：`QQuickPaintedItem` 看 `husqrcode.py`，单例看 `hustheme.py` / `husapp.py`，纯数据对象看 `husborder.py` / `husradius.py`。

## 5. 移植后的自检

1. 属性、信号、函数名与 C++ 头文件逐个对照，QML 侧调用不能改名。
2. `python -c "import pyhuskarui.husapp"`（或直接跑 `uv run init`）没有导入错误。
3. `uv run init` 的 `stubgen` 成功生成 `.pyi`；如果新模块有语法错误，这一步会暴露。
4. 在 QML 示例页里实际使用一次，确认运行时不报类型或属性错误。
5. 如果改了主题组件，运行 Gallery 切换主题，确认新 token 的 `HusXxxChanged` 能触发刷新。
