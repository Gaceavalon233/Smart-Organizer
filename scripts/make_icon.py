"""由 ``assets/app_icon.jpg`` 生成应用图标（PNG + ICO）。

用法（仓库根目录）::

    .venv\\Scripts\\python.exe scripts\\make_icon.py

产物：

``assets/app_icon.png``
    1024×1024，圆角外透明。窗口图标用这个（Qt 直接读，无缩放损失）。
``assets/app_icon.ico``
    含 16/24/32/48/64/128/256 七种尺寸，PyInstaller ``--icon`` 用这个。
    任务栏、Alt+Tab、资源管理器缩略图各自取不同尺寸，少一个就会糊。

原图是微信发来的 JPG：**没有透明通道**，四角是白底（254,254,254）。
直接转 ICO 的话，深色任务栏上会看到一个白方块。所以这里从四角做洪水填充，
把图标圆角外的白底抠成透明，再向内收 1px 去掉白边。
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "app_icon.jpg"
PNG_OUT = ROOT / "assets" / "app_icon.png"
ICO_OUT = ROOT / "assets" / "app_icon.ico"

# 洪水填充的容差：白底 JPEG 有压缩噪点，容差太小会抠不干净。
# 40 只吃得掉纯白，图标外圈那 20 多像素的浅蓝过渡带会留下来变成白边；
# 140 刚好吃到深蓝边界为止（实测前景 bbox 变成 1102×1101 的正方形，
# 说明边界一致，没有渗进图标内部的白色元素）。
FILL_THRESH = 140
ICO_SIZES = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]


def _strip_white_background(img: Image.Image) -> Image.Image:
    """把四角连通的白色区域抠成透明，保留图标内部的白色元素。"""
    img = img.convert("RGB")
    w, h = img.size

    marker = (255, 0, 255)  # 洋红做标记色，图标里没有这个颜色
    work = img.copy()
    for seed in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        ImageDraw.floodfill(work, seed, marker, thresh=FILL_THRESH)

    # 标记色 == 背景 → alpha 0
    solid = Image.new("RGB", img.size, marker)
    diff = ImageChops.difference(work, solid).convert("L")
    alpha = diff.point(lambda v: 0 if v == 0 else 255)

    # 内收 3px 再轻微羽化：JPG 边缘有 3~4px 的半透明白边，只收 1px 会留一圈灰线
    alpha = alpha.filter(ImageFilter.MinFilter(7)).filter(ImageFilter.GaussianBlur(1.2))

    out = img.convert("RGBA")
    out.putalpha(alpha)
    return out


def main() -> int:
    if not SRC.exists():
        print(f"找不到源图：{SRC}")
        return 1

    icon = _strip_white_background(Image.open(SRC))

    big = icon.resize((1024, 1024), Image.LANCZOS)
    big.save(PNG_OUT, format="PNG", optimize=True)
    print(f"已生成 {PNG_OUT.relative_to(ROOT)}  {big.size[0]}x{big.size[1]}")

    # ICO 各尺寸单独重采样，比让 PIL 从一张图缩下去更清晰
    frames = [big.resize(size, Image.LANCZOS) for size in ICO_SIZES]
    frames[-1].save(
        ICO_OUT,
        format="ICO",
        sizes=ICO_SIZES,
        append_images=frames[:-1],
    )
    print(f"已生成 {ICO_OUT.relative_to(ROOT)}  尺寸 {[s[0] for s in ICO_SIZES]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
