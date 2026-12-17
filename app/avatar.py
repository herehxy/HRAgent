"""从简历原件里抽证件照（v2.0.4）。

**为什么是启发式、不是人脸检测**：本机 OpenCV 是 5.0，`CascadeClassifier`（Haar）已被移除；
只剩 `FaceDetectorYN`，而它要额外下一个 `.onnx` 模型 —— 部署环境（代理/内网）未必拿得到。
所以这里用最稳的一条：**挑「竖构图 + 够大 + 面积最大」的那张图**。

实测 94 份真实简历原件：**54% 能抽到候选**，抽出来的基本是蓝底证件照；
剩下抽不到的（纯文字/表格简历、扫描件整页图、图片型简历）本来就没有"单独那张人脸"。

抽错是真实风险（logo / 组织架构图 / 签名 / 整页缩略图），所以这个模块**只负责抽**，
  "能不能用"由调用方决定：结果落 `data/avatars/<id>.jpg`，可删可重抽；
  卡片上的照片只是叠加层，抽不到就自动回落到"姓首字"。

`candidates.avatar_path` 三态（见 db 的 `_ADD`）：
  NULL  = 还没试过 → 首次渲染懒抽一次
  "-"   = 试过，没有可用照片 → 不再重复尝试
  其他  = 相对 BASE 的图片路径（如 `data/avatars/12.jpg`）
"""
from __future__ import annotations

import io
import os
import queue
import sys
import threading
import zipfile

from PIL import Image, ImageOps

#: 抽取算法版本。升级后启动时会把旧版本留下的「没抽到」再试一次，
#: 避免历史失败记录永久挡住新的抽取能力；同时重置旧算法自动抽取的已有头像
#: （不含人工上传/人工去掉），让倒置/翻转修正对存量头像也生效。
EXTRACT_VERSION = "4"

#: 存盘尺寸（正方形）。头像圆是 44px，2 倍图给 88 够用；留 256 是为了将来放大或导出。
AVATAR_SIZE = 256
#: 超过这个大小的原件不做抽取（扫描件动辄几十 MB，抽出来的也是整页）
MAX_BYTES = 40 * 1024 * 1024
#: 明确没有照片的哨兵值
NONE_MARK = "-"
#: 嵌入图主要看第 1 页：业务方口径是「简历一定是第一个」。
#: 只有整页都没有可用的嵌入图时，才渲染前几页做一次人脸定位兜底
#: （应对扫描件 / 封面页在前 / 图片型简历），避免把证书页的人像误当简历照片。
MAX_PAGES = 1
MAX_FACE_PAGES = 3
#: 一份简历最多解码几张（按声明面积从大到小取前 N）——**先按声明尺寸筛，再解码**，
#: 这是关键：不解码 4000×6000 的扫描页，单份耗时从 13 秒降到几十毫秒（实测）。
MAX_DECODE = 4
#: 参与候选的最大像素边长。证件照常以 300dpi 原图嵌入（3000×4200 很常见），
#: 只要在页面上的占位面积很小，就仍是证件照，不能按原始像素一刀切。
MAX_SIDE = 5000
#: PDF 页面上的最小占位比例。小于 0.003 基本是页眉图标；证件照常见 0.008~0.06。
MIN_PAGE_RATIO = 0.003
#: docx 里最多检查多少张 embedding（word/media 下可能混着图标/公式/二维码）
MAX_DOCX_IMAGES = 30
#: 解码前按像素总数拦截，防止小体积压缩炸弹把内存打满
MAX_IMAGE_PIXELS = 20_000_000
#: 启动补扫用于判断“新算法是否已完成重试”的设置键
BACKFILL_VERSION_KEY = "avatar_extract_version"
#: 可作为头像来源的原件类型（图片型简历也允许直接作为候选，但仍要过 _score）
AVATAR_SOURCE_EXTS = (".pdf", ".docx", ".jpg", ".jpeg", ".png", ".webp", ".bmp")
#: OpenCV Zoo 的轻量人脸检测模型（YuNet，约 230KB），打包时随 app/models 一起带入。
FACE_MODEL_NAME = "face_detection_yunet_2023mar.onnx"


def _photo_stats(im: Image.Image) -> tuple[float, float, float]:
    """返回 (皮肤色占比, 灰度标准差, 平均亮度)，用于区分证件照与文档/logo。

    不引入人脸检测模型：部署环境不一定有 FaceDetectorYN 的 onnx。这里只用
    RGB 肤色规则做“像不像人像”的弱信号；它的作用是**降低误抽**，不是替代人脸检测。
    """
    try:
        import numpy as np

        small = im.convert("RGB").resize((64, 64))
        a = np.asarray(small).astype(np.int16)
        r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
        mx, mn = a.max(axis=2), a.min(axis=2)
        skin_rgb = ((r > 95) & (g > 40) & (b > 20)
                    & ((mx - mn) > 15) & (np.abs(r - g) > 15)
                    & (r > g) & (r > b))
        # 加一路 YCbCr 肤色规则：偏暗/偏黄光线下 RGB 规则容易漏，证件照本身是
        # 蓝/白/红底，这两个底色不会同时落进 Cb/Cr 区间。
        cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
        cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
        # 饱和度下限排除米色/奶油色纸张背景：纸张 R/G/B 接近、饱和度低，
        # 不排除的话无 OpenCV 的启发式路径会把整页米色简历当成人像。
        sat_ok = (mx - mn) >= 0.18 * np.maximum(mx, 1)
        skin_ycc = ((cr >= 133) & (cr <= 175) & (cb >= 80) & (cb <= 130)
                    & (r > 60) & sat_ok)
        skin = skin_rgb | skin_ycc
        gray = (0.299 * r + 0.587 * g + 0.114 * b)
        return float(skin.mean()), float(gray.std()), float(gray.mean())
    except Exception:                                    # noqa: BLE001
        return 0.0, 0.0, 0.0


def _score(im: Image.Image) -> float:
    """给候选图打分：像证件照的分高，明显不像的给 0（宁缺勿滥）。

    证件照的共同点：**竖构图**（高/宽 1.15~1.5 最常见）、最短边不至于太小。
    排除项：超宽长条（横幅/签名）、很扁的（图标）、很小的（水印/logo）。

    2026-11-16 增补：加入**肤色占比/亮度/对比度**弱信号。
    整页扫描件和纯文字文档通常“高亮度 + 低方差 + 皮肤色极少”，
    以前会因为面积大、竖构图而被误抽；现在这类直接判 0。
    """
    w, h = im.size
    if min(w, h) < 60 or max(w, h) < 120:
        return 0.0
    if w * h > MAX_IMAGE_PIXELS:
        return 0.0
    ar = h / w
    if not (0.9 <= ar <= 1.8):
        return 0.0
    skin, gray_std, bright = _photo_stats(im)
    # 纯白/近白的文档页、几乎无纹理的 logo
    if gray_std < 8:
        return 0.0
    if skin < 0.01 and bright > 185 and gray_std < 42:
        return 0.0
    # 整页简历截图/扫描页：高亮、低对比、人脸只占极小面积（肤色占比很低）。
    # 这种图即使带一张小证件照也不该把整页当头像，交给下面的人脸定位裁剪。
    if bright > 190 and gray_std < 35:
        return 0.0
    if bright > 190 and gray_std < 48 and skin < 0.03:
        return 0.0
    s = float(min(w * h, 400 * 400))       # 超过 400x400 不再加分，避免被大图通吃
    if not (1.15 <= ar <= 1.5):
        s *= 0.6                            # 比例不太像证件照，降权但不直接排除
    # 有肤色像素的图更像人像；没有也不直接判死（黑白证件照），但降权
    if skin >= 0.02:
        s *= 1.0 + min(skin, 0.45) * 3.0
    else:
        s *= 0.55
    return s


def _square(im: Image.Image, size: int) -> Image.Image:
    """裁成正方形。**从顶部偏下一点起裁**，不是居中裁 ——
    证件照的人头在上半部，居中裁会把下巴/脖子切掉，44px 圆里只剩一张脸的上半截。"""
    w, h = im.size
    side = min(w, h)
    top = max(0, int((h - side) * 0.08))
    left = (w - side) // 2
    return im.crop((left, top, left + side, top + side)).resize((size, size), Image.LANCZOS)


def _jpeg(im: Image.Image, size: int) -> bytes:
    im = _ensure_upright(im)
    buf = io.BytesIO()
    _square(im, size).save(buf, "JPEG", quality=88, optimize=True)
    return buf.getvalue()


def _declared_size(doc, xref: int) -> tuple[int, int] | None:
    """读图片的**声明尺寸**，不解码。PyMuPDF 的 `xref_get_key` 只查对象字典，很便宜。

    为什么必须先做这一步：扫描件 PDF 里每一页都是一张 4000×6000 的大图，
    无条件 `Pixmap(doc, xref)` 会真去解码它 —— 实测单份能拖到 **13 秒**，
    而这活是在请求线程里跑的，直接把整页接口堵死。
    """
    try:
        w = doc.xref_get_key(xref, "Width")
        h = doc.xref_get_key(xref, "Height")
        if not w or not h or w[0] != "int" or h[0] != "int":
            return None
        return int(w[1]), int(h[1])
    except Exception:                                    # noqa: BLE001
        return None


def pdf_images(path: str) -> list[bytes]:
    """PDF 里可能像证件照的**嵌入图**（先按声明尺寸筛，再解码）。"""
    import pymupdf

    picked: list[tuple] = []                             # (面积, xref, 页序, Rect, Matrix)
    with pymupdf.open(path) as doc:
        for pno, page in enumerate(doc):
            if pno >= MAX_PAGES:
                break
            for info in page.get_images(full=True):
                xref = info[0]
                size = _declared_size(doc, xref)
                if not size:
                    continue
                w, h = size
                if not (60 <= min(w, h) and max(w, h) <= MAX_SIDE):
                    continue                             # 太小=图标；太大=整页扫描
                if w * h > MAX_IMAGE_PIXELS:
                    continue                             # 解码前先按像素面积拦掉超大图
                ar = h / w
                if not (0.9 <= ar <= 1.8):
                    continue                             # 横构图/长条：不是证件照
                # 图片在页面上的实际占位：整页扫描/背景图通常 >60%，小图标 <1%。
                # 证件照一般只占页面的一小块；这个信号能挡住“最大的整页图”。
                try:
                    rect_mats = page.get_image_rects(xref, transform=True)
                    page_area = max(1.0, page.rect.width * page.rect.height)
                    best_rm = max(
                        rect_mats,
                        key=lambda rm: rm[0].width * rm[0].height,
                        default=None,
                    )
                    if not best_rm:
                        continue
                    best_rect, best_mat = best_rm
                    area_on_page = best_rect.width * best_rect.height
                    ratio = area_on_page / page_area
                    if ratio > 0.60 or ratio < MIN_PAGE_RATIO:
                        continue
                except Exception:                        # noqa: BLE001
                    continue
                picked.append((w * h, xref, pno, best_rect, best_mat))

        picked.sort(key=lambda x: x[0], reverse=True)    # 面积大的优先，但**不重复解同一张**
        seen: set[int] = set()
        out: list[bytes] = []
        for _area, xref, pno, best_rect, best_mat in picked:
            if xref in seen or len(out) >= MAX_DECODE:
                break
            seen.add(xref)
            try:
                # 若 PDF 嵌入图带有翻转/旋转变换矩阵（Word/WPS/Canva 导出常见），
                # 直接按页面真实呈现区域渲染，避免原始 XObject 位图倒置或镜像。
                needs_render = (
                    best_mat is not None and (
                        best_mat.a < 0 or best_mat.d < 0
                        or abs(best_mat.b) > 0.1 or abs(best_mat.c) > 0.1
                    )
                )
                if needs_render and best_rect is not None and best_rect.width > 10 and best_rect.height > 10:
                    page_obj = doc[pno]
                    scale = min(4.0, max(2.0, 360.0 / max(best_rect.width, best_rect.height)))
                    pix = page_obj.get_pixmap(
                        clip=best_rect,
                        matrix=pymupdf.Matrix(scale, scale),
                        colorspace=pymupdf.csRGB,
                        alpha=False,
                    )
                    out.append(pix.tobytes("png"))
                else:
                    pix = pymupdf.Pixmap(doc, xref)
                    if pix.n - pix.alpha > 3:            # CMYK 之类要转 RGB 才能存
                        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                    out.append(pix.tobytes("png"))
            except Exception:                            # noqa: BLE001 - 单张坏了不该中断整份
                continue
    return out


def docx_images(path: str) -> list[bytes]:
    """docx 里的图片：`word/media/` 下按文件体积从大到小取，限制数量与总解压体积。

    先取大图：小图标/公式/二维码通常只有几 KB，证件照/整页截图一般几十 KB 以上；
    老实现按 zip 顺序取前 30 张，图片多的简历容易只看到一堆小图标。
    """
    out: list[bytes] = []
    total = 0
    with zipfile.ZipFile(path) as z:
        media: list[tuple[int, str]] = []
        for name in z.namelist():
            low = name.lower()
            if not (name.startswith("word/media/")
                    and low.endswith((".png", ".jpg", ".jpeg", ".bmp"))):
                continue
            try:
                info = z.getinfo(name)
            except KeyError:
                continue
            if info.file_size > 10 * 1024 * 1024:
                continue
            media.append((int(info.file_size or 0), name))
        media.sort(reverse=True)
        for size, name in media:
            if len(out) >= MAX_DOCX_IMAGES or total >= MAX_BYTES:
                break
            total += size
            if total > MAX_BYTES:
                break
            try:
                out.append(z.read(name))
            except Exception:                            # noqa: BLE001
                continue
    return out


_FACE_LOCK = threading.Lock()
_FACE_DETECTOR = None
_FACE_DETECTOR_FAILED = False


def _face_model_path() -> str | None:
    """定位随包携带的 YuNet 模型（源码态 / PyInstaller 打包态）。"""
    candidates: list[str] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates += [
            os.path.join(meipass, "app", "models", FACE_MODEL_NAME),
            os.path.join(meipass, "models", FACE_MODEL_NAME),
        ]
    here = os.path.dirname(os.path.abspath(__file__))
    candidates += [
        os.path.join(here, "models", FACE_MODEL_NAME),
        os.path.join(os.path.dirname(here), "app", "models", FACE_MODEL_NAME),
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


def _face_detector():
    """懒加载人脸检测器；模型/OpenCV 缺失时返回 None（退化为原来的启发式）。"""
    global _FACE_DETECTOR, _FACE_DETECTOR_FAILED
    with _FACE_LOCK:
        if _FACE_DETECTOR is not None or _FACE_DETECTOR_FAILED:
            return _FACE_DETECTOR
        model = _face_model_path()
        if not model:
            _FACE_DETECTOR_FAILED = True
            return None
        try:
            import cv2  # noqa: PLC0415 — 仅在真正需要兜底时才加载
            _FACE_DETECTOR = cv2.FaceDetectorYN.create(
                model, "", (320, 320), score_threshold=0.8,
                nms_threshold=0.3, top_k=2000)
        except Exception:                                # noqa: BLE001
            _FACE_DETECTOR_FAILED = True
            _FACE_DETECTOR = None
        return _FACE_DETECTOR


def _detect_faces(im: Image.Image) -> list[tuple[float, float, float, float, float]]:
    """返回 [(x, y, w, h, score)]，坐标为原图像素。检测失败/不可用返回空列表。"""
    det = _face_detector()
    if det is None:
        return []
    try:
        import cv2
        import numpy as np
        bgr = cv2.cvtColor(np.asarray(im.convert("RGB")), cv2.COLOR_RGB2BGR)
        h, w = bgr.shape[:2]
        scale = 1.0
        max_side = 1800
        if max(w, h) > max_side:
            scale = max_side / float(max(w, h))
            bgr = cv2.resize(bgr, (max(1, int(w * scale)), max(1, int(h * scale))))
        h2, w2 = bgr.shape[:2]
        with _FACE_LOCK:
            det.setInputSize((w2, h2))
            _ret, faces = det.detect(bgr)
        out: list[tuple[float, float, float, float, float]] = []
        if faces is not None:
            for f in faces:
                x, y, fw, fh = (float(f[0]), float(f[1]), float(f[2]), float(f[3]))
                score = float(f[-1])
                if fw / scale < 18 or fh / scale < 22:
                    continue                             # 太小：多半是图标/缩略图
                out.append((x / scale, y / scale, fw / scale, fh / scale, score))
        return out
    except Exception:                                    # noqa: BLE001
        return []


def _crop_face_photo(im: Image.Image,
                     face: tuple[float, float, float, float, float]) -> Image.Image | None:
    """按人脸框裁出证件照区域：宽度约 2.6 倍脸宽、高宽比 1.32，头顶留少量余量。"""
    x, y, fw, fh, _score_v = face
    W, H = im.size
    if W < 80 or H < 100 or fw <= 0 or fh <= 0:
        return None
    cw = max(80.0, fw * 2.6)
    ch = cw * 1.32
    if cw > W:
        cw = float(W)
        ch = cw * 1.32
    if ch > H:
        ch = float(H)
        cw = ch / 1.32
    if cw < 60 or ch < 80:
        return None
    cx = x + fw / 2.0
    top = y - fh * 0.55
    left_i = int(round(max(0.0, min(W - cw, cx - cw / 2.0))))
    top_i = int(round(max(0.0, min(H - ch, top))))
    right_i = min(W, int(round(left_i + cw)))
    bottom_i = min(H, int(round(top_i + ch)))
    if right_i - left_i < 60 or bottom_i - top_i < 80:
        return None
    return im.crop((left_i, top_i, right_i, bottom_i)).convert("RGB")


def _face_photo_from_image(im: Image.Image) -> Image.Image | None:
    faces = _detect_faces(im)
    if not faces:
        return None
    # 证件照通常是页面里最大且最清晰的人脸；优先面积，再比置信度。
    face = max(faces, key=lambda f: (f[2] * f[3] * f[4], f[4]))
    return _crop_face_photo(im, face)


def _face_photo_from_pdf(path: str) -> Image.Image | None:
    """扫描件 / 整页图片型 PDF 的兜底：渲染前几页，找最大的人脸并裁剪。

    只对「首页本身像封面/扫描件」（正文极少但有整页图）才继续看第 2–3 页：
    普通文字简历首页已有明确内容但没有照片时，直接停止，避免把后面的
    成绩单/证书页上的人像误当简历照片（保持“只认简历首页”的业务口径）。
    """
    try:
        import pymupdf
        with pymupdf.open(path) as doc:
            for pno, page in enumerate(doc):
                if pno >= MAX_FACE_PAGES:
                    break
                rect = page.rect
                scale = min(120.0 / 72.0, 1400.0 / max(rect.width, rect.height, 1.0))
                if scale <= 0:
                    continue
                pix = page.get_pixmap(
                    matrix=pymupdf.Matrix(scale, scale),
                    colorspace=pymupdf.csRGB, alpha=False)
                page_im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                crop = _face_photo_from_image(page_im)
                if crop is not None:
                    return crop
                if pno == 0:
                    text_len = len((page.get_text("text") or "").strip())
                    has_imgs = bool(page.get_images(full=True))
                    if text_len >= 120 or not has_imgs:
                        break
    except Exception:                                    # noqa: BLE001
        return None
    return None


def _ensure_upright(im: Image.Image) -> Image.Image:
    """用轻量人脸检测校正倒置/横置证件照（0° 没检测到正脸而 180°/90°/270° 明确检出时自动转正）。"""
    try:
        base_faces = _detect_faces(im)
        base_score = max((f[4] for f in base_faces), default=0.0)
        if base_score >= 0.65:
            return im
        best_im = im
        best_score = base_score
        for angle in (180, 90, 270):
            rot = im.rotate(angle, expand=True)
            faces = _detect_faces(rot)
            sc = max((f[4] for f in faces), default=0.0)
            if sc >= 0.70 and sc > best_score + 0.12:
                best_score = sc
                best_im = rot
        return best_im
    except Exception:                                    # noqa: BLE001
        return im


def _open_rgb(blob: bytes) -> Image.Image | None:
    try:
        im = Image.open(io.BytesIO(blob))
        if im.width * im.height > MAX_IMAGE_PIXELS:
            return None
        # 自动处理 JPEG/DOCX 照片里的 EXIF Orientation 标签（3=180° 倒置、6/8=90°/270°）
        im = ImageOps.exif_transpose(im)
        return im.convert("RGB")
    except Exception:                                    # noqa: BLE001
        return None


def _pick_from_images(blobs: list[bytes], size: int) -> bytes | None:
    """从图片里选证件照。

    有 YuNet 时优先验证「图里确实有脸」：竖版照片人脸占比够大就保留原图，
    整页截图/扫描页/复杂排版则按人脸框裁剪；奖杯、logo、图表没有脸会被拒绝。
    没有 OpenCV/模型时退化为原来的肤色+构图打分，保证功能不中断。

    内存控制：逐张解码、打分后立即释放；只保留通过打分的原始压缩字节，
    需要人脸验证时再一张一张重新打开，避免 docx 多图把内存撑爆。
    """
    scored: list[tuple[float, bytes]] = []
    zero_blobs: list[bytes] = []
    for blob in blobs:
        im = _open_rgb(blob)
        if im is None:
            continue
        s = _score(im)
        if s > 0:
            scored.append((s, blob))
        elif len(zero_blobs) < MAX_DECODE:
            zero_blobs.append(blob)
        del im
    scored.sort(key=lambda t: -t[0])

    def _encode(img: Image.Image) -> bytes | None:
        try:
            return _jpeg(img, size)
        except Exception:                                # noqa: BLE001
            return None

    if _face_detector() is not None:
        for _s, blob in scored[:8]:
            im = _open_rgb(blob)
            if im is None:
                continue
            faces = _detect_faces(im)
            if not faces:
                continue
            face = max(faces, key=lambda f: (f[2] * f[3] * f[4], f[4]))
            ar = im.height / max(1, im.width)
            # 图本身就是一张构图完整的竖版证件照（脸占图高 10% 以上）→ 保留整张，
            # 避免二次裁剪把留白/构图切没；否则按人脸裁出局部。
            if 0.9 <= ar <= 1.8 and face[3] / max(1, im.height) >= 0.10:
                out = _encode(im)
            else:
                crop = _crop_face_photo(im, face)
                out = _encode(crop) if crop is not None else None
            if out is not None:
                return out
        for blob in zero_blobs:
            im = _open_rgb(blob)
            if im is None:
                continue
            crop = _face_photo_from_image(im)
            if crop is not None:
                out = _encode(crop)
                if out is not None:
                    return out
        # YuNet 偶尔会漏掉低清/遮挡/手绘风格的真实照片：只有一张图、且启发式
        # 判断为典型竖版人像时才保留旧行为；QR 码/logo/证书（无肤色或比例异常）
        # 一律拒绝，不能把非人像当证件照。
        if len(blobs) == 1 and scored:
            im = _open_rgb(scored[0][1])
            if im is not None:
                skin, gray_std, _bright = _photo_stats(im)
                ar = im.height / max(1, im.width)
                if skin >= 0.05 and gray_std >= 25 and 1.15 <= ar <= 1.5:
                    return _encode(im)
        return None
    if scored:
        im = _open_rgb(scored[0][1])
        return _encode(im) if im is not None else None
    for blob in zero_blobs:
        im = _open_rgb(blob)
        if im is None:
            continue
        crop = _face_photo_from_image(im)
        if crop is not None:
            return _encode(crop)
    return None


def extract(path: str, *, size: int = AVATAR_SIZE) -> bytes | None:
    """从一份原件里抽一张证件照（JPEG 字节）。抽不到返回 None。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        blobs: list[bytes] = []
        try:
            blobs = pdf_images(path)
        except Exception:                                # noqa: BLE001
            blobs = []
        data = _pick_from_images(blobs, size) if blobs else None
        if data:
            return data
        # 扫描件 / 整页图片型简历：嵌入图只有整页一张，上面已按页面占比过滤掉；
        # 这里渲染前几页做人脸定位裁剪，明显不是人像的页面不会被误选。
        crop = _face_photo_from_pdf(path)
        if crop is not None:
            try:
                return _jpeg(crop, size)
            except Exception:                            # noqa: BLE001
                return None
        return None
    if ext == ".docx":
        try:
            blobs = docx_images(path)
        except Exception:                                # noqa: BLE001
            return None
        return _pick_from_images(blobs, size)
    if ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
        try:
            with open(path, "rb") as fh:
                blobs = [fh.read()]
        except Exception:                                # noqa: BLE001
            return None
        # 图片型简历：独立证件照走 _score；整页截图/扫描照片则识别人脸后裁剪
        return _pick_from_images(blobs, size)
    # .txt / .doc：没有"嵌入图"这回事（.doc 的 OLE 结构要另找库，先不支持）
    return None


_NON_RESUME_HINTS = (
    "成绩单", "证书", "专利", "论文", "证明", "受理", "通知", "报告",
    "发票", "检索", "荣誉", "奖状", "获奖", "学位证", "毕业证", "学籍",
    "学历", "在读", "transcript", "certificate", "patent", "thesis",
)
_RESUME_HINTS = ("简历", "resume", "cv")


def _resume_docs(conn, cid: int) -> list[str]:
    """按优先级返回可抽取头像的原件路径列表。

    旧实现只看「最新一条任何类型附件」：成绩单/专利/证书/QR 图后上传时，
    头像就会抽成 logo、二维码或印章。现在：
      1. 先试简历类附件（kind != other），新的在前；
      2. 再试 kind=other 中文件名不像成绩单/证书/专利的附件
         （有些实际简历被分到 other，文件名仍是岗位/姓名格式）；
      3. 明确是成绩单/证书/专利/论文等的非简历附件直接跳过。
    """
    out: list[str] = []
    other: list[str] = []
    seen: set[str] = set()
    for row in conn.execute(
            "SELECT kind, file_path, archived_path FROM documents "
            "WHERE candidate_id = ? ORDER BY id DESC", (cid,)):
        path = ""
        for p in (row["archived_path"], row["file_path"]):
            if p and os.path.splitext(p)[1].lower() in AVATAR_SOURCE_EXTS:
                path = p
                break
        if not path or path in seen:
            continue
        seen.add(path)
        kind = str(row["kind"] or "resume").strip().lower()
        if kind != "other":
            out.append(path)
            continue
        base = os.path.basename(path).lower()
        if any(h in base for h in _NON_RESUME_HINTS) and not any(
                h in base for h in _RESUME_HINTS):
            continue
        other.append(path)
    out.extend(other)
    return out[:12]


def _resume_doc(conn, cid: int) -> str | None:
    """兼容旧调用：返回优先级最高的一份原件路径。"""
    docs = _resume_docs(conn, cid)
    return docs[0] if docs else None


def _abs(rel: str) -> str:
    from .paths import resolve_data_path

    return resolve_data_path(rel)


_EXTRACTING: set[int] = set()
_EXTRACTING_LOCK = threading.Lock()


def ensure(conn, cid: int, avatars_dir: str, *, size: int = AVATAR_SIZE) -> str | None:
    """确保这个人的头像已经**尝试过**抽取。返回 avatar_path 的当前值。

    - 已经是具体路径或 `"-"` → 直接返回，**不重复抽**（这是懒抽不能变成每次都抽的关键）
    - NULL → 抽一次：抽到就存盘并写路径；抽不到写 `"-"`
    """
    row = conn.execute("SELECT avatar_path FROM candidates WHERE id = ?", (cid,)).fetchone()
    if row is None:
        return None
    cur = row["avatar_path"]
    if cur is not None:
        return cur

    # 后台懒抽队列与历史补扫是两条线程：同一个人同时进来只让一个抽，
    # 避免两份图片互相覆盖、以及先抽到的人被后写入的 "-" 覆盖掉。
    with _EXTRACTING_LOCK:
        if cid in _EXTRACTING:
            return None
        _EXTRACTING.add(cid)
    try:
        data: bytes | None = None
        # 按优先级尝试多份附件：最新简历没有照片时，可能上一版简历有；
        # 或实际简历被分到 other 但文件名不是成绩单/证书。
        for doc in _resume_docs(conn, cid):
            full = _abs(doc)
            try:
                if not os.path.isfile(full) or os.path.getsize(full) > MAX_BYTES:
                    continue
                data = extract(full, size=size)
            except Exception:                            # noqa: BLE001
                data = None
            if data:
                break

        if not data:
            conn.execute(
                "UPDATE candidates SET avatar_path = ? WHERE id = ? AND avatar_path IS NULL",
                (NONE_MARK, cid))
            conn.commit()
            row = conn.execute("SELECT avatar_path FROM candidates WHERE id = ?",
                               (cid,)).fetchone()
            return row["avatar_path"] if row else NONE_MARK

        os.makedirs(avatars_dir, exist_ok=True)
        # 自动抽取用独立文件名，避免和人工上传的 {cid}.jpg 互相覆盖。
        fn = f"{cid}_auto.jpg"
        target = os.path.join(avatars_dir, fn)
        rel = f"data/avatars/{fn}"
        # 临时文件带进程/线程号：即使异常并发也不会互相覆盖。
        tmp = os.path.join(avatars_dir,
                           f"{cid}.{os.getpid()}.{threading.get_ident()}.part")
        try:
            with open(tmp, "wb") as fh:
                fh.write(data)
            # 先抢占 DB 的 NULL 槽位（人工上传/清空已改过就放弃），再落盘。
            cur_db = conn.execute(
                "UPDATE candidates SET avatar_path = ? WHERE id = ? AND avatar_path IS NULL",
                (rel, cid))
            conn.commit()
            if cur_db.rowcount != 1:
                row = conn.execute("SELECT avatar_path FROM candidates WHERE id = ?",
                                   (cid,)).fetchone()
                return row["avatar_path"] if row else None
            try:
                os.replace(tmp, target)                  # 原子替换：渲染读不到半张图
            except Exception:
                # 落盘失败把 DB 还回 NULL，避免指向不存在的文件。
                conn.execute(
                    "UPDATE candidates SET avatar_path = NULL "
                    "WHERE id = ? AND avatar_path = ?", (cid, rel))
                conn.commit()
                raise
            return rel
        finally:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass
    finally:
        with _EXTRACTING_LOCK:
            _EXTRACTING.discard(cid)


def clear(conn, cid: int) -> None:
    """去掉照片（记 `"-"`，不重抽）。文件留着不管 —— 下次重抽会覆盖同一个文件名。"""
    conn.execute("UPDATE candidates SET avatar_path = ? WHERE id = ?", (NONE_MARK, cid))
    conn.commit()


def reset(conn, cid: int) -> None:
    """重新抽取：先清成 NULL 让 `ensure` 再跑一次。"""
    conn.execute("UPDATE candidates SET avatar_path = NULL WHERE id = ?", (cid,))
    conn.commit()


# ---------------------------------------------------------------- 后台队列
# 为什么必须有这一层：抽图是 **CPU 活**（PyMuPDF 解码 + PIL 缩放），而 FastAPI 的同步端点
# 跑在线程池里、受 GIL 串行。实测「页面上 9 张卡片同时请求头像」时，抽图把线程占满，
# `/api/candidates` 被挤到 **9.3 秒**才返回 —— 卡片根本出不来。
# 所以：**请求线程只读缓存，抽图排进单线程队列在后台做**；抽完前返回 404，
# 卡片先显示"姓首字"，客户端隔 2 秒重试几次，照片就"长"出来了，页面本身不卡。

_QUEUE: "queue.Queue[tuple[str, int, str]]" = queue.Queue()
_SEEN: set[int] = set()
_LOCK = threading.Lock()
_WORKER: threading.Thread | None = None

#: 历史头像补扫状态。只在用户显式触发时运行；不会在升级启动时自动扫全库。
_BACKFILL_LOCK = threading.Lock()
_BACKFILL_THREAD: threading.Thread | None = None
_BACKFILL_STOP = threading.Event()
_BACKFILL: dict = {
    "running": False, "stopping": False, "total": 0, "done": 0,
    "found": 0, "none": 0, "failed": 0, "skipped": 0, "retried_failed": 0,
    "reset_wrong_source": 0, "reset_auto_avatars": 0,
    "started_at": None, "finished_at": None, "last_candidate_id": None,
}


def _loop() -> None:
    from . import db as db_mod

    while True:
        db_path, cid, avatars_dir = _QUEUE.get()
        try:
            conn = db_mod.connect(db_path)
            try:
                value = ensure(conn, cid, avatars_dir)
            finally:
                conn.close()
            if value is None:
                # 另一个人正在抽（或 DB 行不存在）：移出去重，下一次页面请求还能重排。
                with _LOCK:
                    _SEEN.discard(cid)
        except Exception as exc:                         # noqa: BLE001 - 后台失败不该拖垮服务
            # **不能静默**：这里一旦吞掉，症状是"照片文件在、数据库没写、卡片永远没头像"，
            # 极难自查（实测踩过：文件写出来了、avatar_path 还是 NULL）。
            # 失败要把 id 从去重集合里摘掉，否则这个人到进程重启前都不会再试。
            import sys
            import traceback

            print(f"[avatar] 抽取失败 cid={cid}: {type(exc).__name__}: {exc}", file=sys.stderr)
            traceback.print_exc()
            with _LOCK:
                _SEEN.discard(cid)
        finally:
            _QUEUE.task_done()


def _spawn() -> None:
    global _WORKER
    with _LOCK:
        if _WORKER is None or not _WORKER.is_alive():
            _WORKER = threading.Thread(target=_loop, daemon=True, name="avatar-extract")
            _WORKER.start()


def enqueue(db_path: str, cid: int, avatars_dir: str) -> None:
    """把「给这个人抽照片」排进后台队列。同一个 id 只排一次（进程内去重）。"""
    with _LOCK:
        dup = cid in _SEEN
        if not dup:
            _SEEN.add(cid)
    if not dup:
        _QUEUE.put((db_path, cid, avatars_dir))
    _spawn()                                             # 注意在锁外调用，Lock 不可重入


def backfill_status() -> dict:
    with _BACKFILL_LOCK:
        return dict(_BACKFILL)


def stop_backfill() -> dict:
    with _BACKFILL_LOCK:
        if _BACKFILL.get("running"):
            _BACKFILL["stopping"] = True
            _BACKFILL_STOP.set()
        return dict(_BACKFILL)


def _backfill_loop(db_path: str, avatars_dir: str, ids: list[int],
                   retry_ids: set[int] | None = None,
                   retry_failed: bool = False) -> None:
    """串行补齐历史头像。默认保留 `"-"`，按版本重试失败记录时只重跑
    未被人工「去掉证件照」的 `"-"`。绝不覆盖已有人工确认的结果。"""
    from . import db as db_mod

    retry_set = set(retry_ids or ())
    try:
        for cid in ids:
            if _BACKFILL_STOP.is_set():
                break
            found = False
            try:
                conn = db_mod.connect(db_path)
                try:
                    row = conn.execute(
                        "SELECT avatar_path FROM candidates WHERE id = ?", (cid,)
                    ).fetchone()
                    if (cid in retry_set and row is not None
                            and row["avatar_path"] == NONE_MARK):
                        # 旧算法留下的失败记录：用单条条件 SQL 重开（循环内再次检查
                        # audit_log，期间人工点过「去掉证件照」的不会被覆盖）。
                        cur = conn.execute(
                            """UPDATE candidates SET avatar_path = NULL
                                WHERE id = ? AND avatar_path = ?
                                  AND NOT EXISTS (
                                      SELECT 1 FROM audit_log a
                                       WHERE a.entity = 'candidate'
                                         AND a.entity_id = CAST(? AS TEXT)
                                         AND a.action = 'avatar_clear')""",
                            (cid, NONE_MARK, str(cid)))
                        conn.commit()
                        row = conn.execute(
                            "SELECT avatar_path FROM candidates WHERE id = ?", (cid,)
                        ).fetchone()
                        if cur.rowcount != 1:
                            row = row or {"avatar_path": NONE_MARK}
                    if row is None or row["avatar_path"] is not None:
                        with _BACKFILL_LOCK:
                            _BACKFILL["skipped"] += 1
                    else:
                        value = ensure(conn, cid, avatars_dir)
                        found = bool(value) and value != NONE_MARK
                        with _BACKFILL_LOCK:
                            if found:
                                _BACKFILL["found"] += 1
                            else:
                                _BACKFILL["none"] += 1
                finally:
                    conn.close()
            except Exception as exc:                       # noqa: BLE001
                print(f"[avatar-backfill] cid={cid}: {type(exc).__name__}: {exc}",
                      file=sys.stderr)
                with _BACKFILL_LOCK:
                    _BACKFILL["failed"] += 1
            with _BACKFILL_LOCK:
                _BACKFILL["done"] += 1
                _BACKFILL["last_candidate_id"] = cid
    finally:
        stopped = _BACKFILL_STOP.is_set()
        from datetime import datetime
        with _BACKFILL_LOCK:
            _BACKFILL["running"] = False
            _BACKFILL["stopping"] = False
            _BACKFILL["finished_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        _BACKFILL_STOP.clear()
        # 只有完整跑完（不是被停止）的版本重试成功，才记下算法版本；
        # 中断/失败下次启动还会继续重试旧失败记录。
        if retry_failed and not stopped:
            try:
                conn = db_mod.connect(db_path)
                try:
                    db_mod.set_setting(conn, BACKFILL_VERSION_KEY, EXTRACT_VERSION)
                finally:
                    conn.close()
            except Exception:                              # noqa: BLE001
                pass


def _reset_wrong_source_avatars(conn) -> int:
    """把「旧算法优先取了非简历附件」的自动头像重置为 NULL，等待按简历重抽。

    只处理最新可抽取附件是 kind=other、且另有简历附件的候选人；
    人工上传（avatar_upload）或人工去掉（avatar_clear）的候选人不碰。
    """
    manual: set[int] = set()
    try:
        for r in conn.execute(
                "SELECT entity_id, action FROM audit_log "
                "WHERE entity='candidate' AND action IN ('avatar_upload','avatar_clear')"):
            try:
                manual.add(int(str(r["entity_id"])))
            except (TypeError, ValueError):
                continue
    except Exception:  # noqa: BLE001
        pass
    latest_any: dict[int, str] = {}
    latest_resume: dict[int, str] = {}
    try:
        rows = conn.execute(
            "SELECT candidate_id, kind, file_path, archived_path FROM documents "
            "WHERE candidate_id IS NOT NULL ORDER BY candidate_id, id DESC").fetchall()
    except Exception:  # noqa: BLE001
        return 0
    for row in rows:
        cid = int(row["candidate_id"])
        path = ""
        for p in (row["archived_path"], row["file_path"]):
            if p and os.path.splitext(p)[1].lower() in AVATAR_SOURCE_EXTS:
                path = p
                break
        if not path:
            continue
        kind = str(row["kind"] or "resume").strip().lower()
        if cid not in latest_any:
            latest_any[cid] = kind
        if kind != "other" and cid not in latest_resume:
            latest_resume[cid] = kind
    suspects = [cid for cid, kind in latest_any.items()
                if kind == "other" and cid in latest_resume and cid not in manual]
    if not suspects:
        return 0
    changed = 0
    for start in range(0, len(suspects), 400):
        chunk = suspects[start:start + 400]
        marks = ",".join("?" * len(chunk))
        cur = conn.execute(
            f"UPDATE candidates SET avatar_path = NULL "
            f"WHERE id IN ({marks}) AND avatar_path IS NOT NULL", chunk)
        changed += cur.rowcount
    conn.commit()
    return changed


def _reset_auto_avatars(conn) -> int:
    """算法版本升级时把非人工的已有头像重置为 NULL，等待按新算法重抽。

    只处理有具体头像路径的候选人（NULL 已经是待抽状态，`"-"` 走失败重试逻辑）；
    人工上传（`avatar_upload`）与人工去掉（`avatar_clear`）过的候选人不碰。
    """
    try:
        cur = conn.execute(
            """UPDATE candidates SET avatar_path = NULL
                WHERE merged_into IS NULL
                  AND avatar_path IS NOT NULL
                  AND avatar_path != ?
                  AND NOT EXISTS (
                      SELECT 1 FROM audit_log a
                       WHERE a.entity = 'candidate'
                         AND a.entity_id = CAST(candidates.id AS TEXT)
                         AND a.action IN ('avatar_upload', 'avatar_clear')
                  )""", (NONE_MARK,))
        conn.commit()
        return int(cur.rowcount or 0)
    except Exception:                                    # noqa: BLE001
        try:
            conn.rollback()
        except Exception:                                # noqa: BLE001
            pass
        return 0


def start_backfill(db_path: str, avatars_dir: str, *,
                   retry_failed: bool = False) -> dict:
    """启动一次历史头像补扫；已在运行则返回当前进度。

    `retry_failed=True` 时额外重试历史上自动抽取失败留下的 `"-"`，
    但跳过人工点过「去掉证件照」的候选人（audit_log avatar_clear）；
    同时修正旧算法误用非简历附件抽出的错误头像，并重置旧算法自动抽取的
    已有头像（排除人工上传/人工去掉）以便新算法（EXIF/翻转修正）重抽。
    """
    global _BACKFILL_THREAD
    from datetime import datetime

    with _BACKFILL_LOCK:
        if _BACKFILL.get("running"):
            return dict(_BACKFILL)
        from . import db as db_mod

        conn = db_mod.connect(db_path)
        try:
            reset_wrong = 0
            reset_auto = 0
            if retry_failed:
                reset_wrong = _reset_wrong_source_avatars(conn)
                reset_auto = _reset_auto_avatars(conn)
            rows = conn.execute(
                "SELECT id FROM candidates "
                "WHERE merged_into IS NULL AND avatar_path IS NULL ORDER BY id"
            ).fetchall()
            retry_ids: set[int] = set()
            if retry_failed:
                fail_rows = conn.execute(
                    """SELECT c.id FROM candidates c
                        WHERE c.merged_into IS NULL AND c.avatar_path = ?
                          AND NOT EXISTS (
                              SELECT 1 FROM audit_log a
                               WHERE a.entity = 'candidate'
                                 AND a.entity_id = CAST(c.id AS TEXT)
                                 AND a.action = 'avatar_clear')
                        ORDER BY c.id""", (NONE_MARK,)).fetchall()
                retry_ids = {int(r["id"]) for r in fail_rows}
        finally:
            conn.close()
        ids = [int(r["id"]) for r in rows]
        for rid in sorted(retry_ids):
            if rid not in ids:
                ids.append(rid)
        _BACKFILL.update({
            "running": bool(ids), "stopping": False, "total": len(ids),
            "done": 0, "found": 0, "none": 0, "failed": 0, "skipped": 0,
            "retried_failed": len(retry_ids),
            "reset_wrong_source": reset_wrong,
            "reset_auto_avatars": reset_auto,
            "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "finished_at": None if ids else datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "last_candidate_id": None,
        })
        if not ids:
            return dict(_BACKFILL)
        _BACKFILL_STOP.clear()
        _BACKFILL_THREAD = threading.Thread(
            target=_backfill_loop,
            args=(db_path, avatars_dir, ids, retry_ids, retry_failed),
            daemon=True,
            name="avatar-backfill",
        )
        _BACKFILL_THREAD.start()
        return dict(_BACKFILL)
