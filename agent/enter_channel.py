import json
import re
import time
from typing import Optional

from maa.agent.agent_server import AgentServer
from maa.context import Context
from maa.custom_action import CustomAction
from maa.define import OCRResult


TAB_OCR_NODE = "_mbbs_tab_ocr"
VERIFY_OCR_NODE = "_mbbs_verify_ocr"


def _log(msg: str) -> None:
    print(f"[EnterGameChannel] {msg}", flush=True)


def _rect(box) -> tuple[int, int, int, int]:
    """兼容 Rect 对象与跨进程传递后的 list/tuple 形式。"""
    if hasattr(box, "x"):
        return int(box.x), int(box.y), int(box.w), int(box.h)
    x, y, w, h = box[:4]
    return int(x), int(y), int(w), int(h)


@AgentServer.custom_action("EnterGameChannel")
class EnterGameChannel(CustomAction):
    """在米游社顶部频道栏中查找并进入指定游戏频道。

    频道顺序可由用户自定义，且可能处于任意滚动位置，因此这里不假设
    频道位置，而是：
    1. 通过节点锚点（默认 `Flag_首页` 的搜索图标）定位频道栏区域，
       识别失败时退回按画面比例估算；
    2. 在频道栏内 OCR，匹配到目标后点击，并等待进入频道的标志；
    3. 未匹配到就滑动一小段继续查找，滑动后频道内容没有变化则认为到头，
       自动反向再找一次；两个方向都到头仍未找到则失败。

    自定义动作参数（JSON）：
    {
        "name": "原神",                     // 仅用于日志
        "expected": ["^原神$"],            // 必填，频道文字匹配的正则列表
        "verify": "Flag_原神板块",          // 可选，进入频道后用于确认的 pipeline 节点
        "verify_expected": ["观测"],       // 可选，备用确认关键词（正则）
        "anchor": "Flag_首页",             // 可选，用于定位频道栏高度/右边界的节点
        "max_swipes": 12,                 // 可选，最多滑动次数
        "max_clicks": 2,                   // 可选，最多点击次数
        "verify_timeout": 5.0              // 可选，点击后等待确认的超时（秒）
    }
    """

    def run(self, context: Context, argv: CustomAction.RunArg) -> CustomAction.RunResult:
        try:
            params = self._parse_params(argv.custom_action_param)
            if params is None:
                return CustomAction.RunResult(success=False)

            ok = self._enter_channel(context, params)
            return CustomAction.RunResult(success=ok)
        except Exception as e:
            _log(f"执行异常: {e}")
            import traceback

            traceback.print_exc()
            return CustomAction.RunResult(success=False)

    # ---------------------------------------------------------------- param

    @staticmethod
    def _parse_params(raw: str) -> Optional[dict]:
        try:
            params = json.loads(raw) if raw else {}
        except json.JSONDecodeError as e:
            _log(f"参数不是合法 JSON: {e}")
            return None
        if not isinstance(params, dict):
            _log("参数必须是 JSON 对象")
            return None
        expected = params.get("expected")
        if isinstance(expected, str):
            expected = [expected]
        if not expected or not all(isinstance(p, str) and p for p in expected):
            _log("缺少有效的 expected 参数")
            return None
        params["expected"] = expected
        verify_expected = params.get("verify_expected", [])
        if isinstance(verify_expected, str):
            verify_expected = [verify_expected]
        params["verify_expected"] = [p for p in verify_expected if isinstance(p, str) and p]
        return params

    # ---------------------------------------------------------------- main

    def _enter_channel(self, context: Context, params: dict) -> bool:
        name = params.get("name", params["expected"][0])
        target_patterns = [re.compile(p) for p in params["expected"]]
        # 用于 OCR 把整行频道合并成一个文本时的兜底匹配（去掉首尾锚点）
        fallback_patterns = [re.compile(self._unanchor(p)) for p in params["expected"]]
        verify_patterns = [re.compile(p) for p in params.get("verify_expected", [])]
        verify_node = params.get("verify", "")
        anchor_node = params.get("anchor", "Flag_首页")
        max_swipes = int(params.get("max_swipes", 12))
        max_clicks = int(params.get("max_clicks", 2))
        verify_timeout = float(params.get("verify_timeout", 5.0))
        swipe_duration = int(params.get("duration", 400))
        settle_delay = float(params.get("settle_delay", 0.6))

        controller = context.tasker.controller

        img = self._screencap(controller)
        if img is None:
            _log("获取截图失败")
            return False
        h, w = img.shape[:2]
        _log(f"开始查找频道「{name}」，画面 {w}x{h}")

        # 如果已经处于目标频道，直接返回成功
        if (verify_node or verify_patterns) and self._verify_once(
            context, img, verify_node, verify_patterns, (w, h)
        ):
            _log(f"已在「{name}」频道")
            return True

        direction = 1  # 1: 手指从右往左滑（显示右侧频道）；-1: 相反
        reversed_at_end = False
        stagnant = 0
        swipes = 0
        clicks = 0
        prev_results: Optional[list] = None

        while True:
            roi, bar_y = self._locate_bar(context, img, anchor_node)
            results = self._ocr_bar(context, img, roi)

            target = self._match_target(results, target_patterns, fallback_patterns)
            if target is not None:
                text, box = target
                bx, by, bw, bh = _rect(box)
                cx = bx + bw // 2
                cy = by + bh // 2
                # 太靠近左右边缘（手势区/固定按钮）时不点，滑一下让它进入可点击区域
                if int(w * 0.045) <= cx <= int(w * 0.8):
                    _log(f"找到「{text}」，点击 ({cx}, {cy})")
                    controller.post_click(cx, cy).wait()
                    clicks += 1
                    if not verify_node and not verify_patterns:
                        time.sleep(1.0)
                        _log(f"已点击「{name}」频道")
                        return True
                    if self._wait_verify(
                        context, controller, verify_node, verify_patterns, (w, h), verify_timeout
                    ):
                        _log(f"已进入「{name}」频道")
                        return True
                    _log(f"点击后未确认进入「{name}」频道（第 {clicks} 次点击）")
                    if clicks >= max_clicks:
                        return False
                    img = self._screencap(controller)
                    if img is None:
                        return False
                    h, w = img.shape[:2]
                    prev_results = None
                    stagnant = 0
                    continue

            # 与上一次滑动前相比，频道栏布局没有变化 → 可能已到尽头
            if prev_results is not None and not self._layout_changed(prev_results, results):
                stagnant += 1
                if stagnant >= 2:
                    if reversed_at_end:
                        _log(f"两个方向都滑到尽头，仍未找到「{name}」")
                        return False
                    _log("到达频道栏尽头，反向继续查找")
                    direction = -direction
                    reversed_at_end = True
                    stagnant = 0
                    prev_results = None
                    continue
            else:
                stagnant = 0

            if swipes >= max_swipes:
                _log(f"滑动次数达到上限 {max_swipes}，未找到「{name}」")
                return False

            # 单次滑动距离控制在频道栏可见宽度的一半左右，避免跳过某个频道
            x_start = int(w * 0.72)
            x_end = int(w * 0.22)
            if direction < 0:
                x_start, x_end = x_end, x_start

            if not results:
                # 没有识别到任何频道文字时，用按比例估算的 y
                bar_y = int(h * 0.06)

            controller.post_swipe(x_start, bar_y, x_end, bar_y, swipe_duration).wait()
            swipes += 1
            _log(f"第 {swipes} 次滑动 ({x_start},{bar_y}) -> ({x_end},{bar_y})")

            prev_results = results
            time.sleep(settle_delay)
            img = self._screencap(controller)
            if img is None:
                return False
            h, w = img.shape[:2]

    # ------------------------------------------------------------- helpers

    @staticmethod
    def _screencap(controller):
        try:
            return controller.post_screencap().wait().get()
        except Exception as e:
            _log(f"截图失败: {e}")
            return None

    @staticmethod
    def _locate_bar(context: Context, img, anchor_node: str) -> tuple[tuple[int, int, int, int], int]:
        """返回频道栏识别区域 (x0, y0, x1, y1) 与滑动中心 y。"""
        h, w = img.shape[:2]
        anchor_box = None
        if anchor_node:
            detail = context.run_recognition(anchor_node, img)
            if detail and detail.hit and detail.box:
                anchor_box = detail.box

        if anchor_box is not None:
            ax, ay, aw, ah = _rect(anchor_box)
            # 搜索图标与频道文字处于同一行，以它的中心为垂直锚点。
            # 识别区域收窄到文字高度附近，避免 OCR 把整条频道栏合并成一行。
            half = max(10, int(ah * 0.44))
            x0 = int(w * 0.02)
            x1 = int(min(w * 0.83, ax - aw * 1.2))
            bar_y = int(ay + ah / 2)
            y0 = max(0, bar_y - half)
            y1 = min(h, bar_y + half)
        else:
            x0 = int(w * 0.02)
            x1 = int(w * 0.82)
            bar_y = int(h * 0.06)
            half = max(10, int(w * 0.031))
            y0 = max(0, bar_y - half)
            y1 = min(h, bar_y + half)

        if x1 - x0 < int(w * 0.3):
            # 锚点异常时退回按比例
            x0, x1 = int(w * 0.02), int(w * 0.82)
        if y1 - y0 < int(h * 0.03):
            y0, y1 = int(h * 0.025), int(h * 0.115)
            bar_y = int(h * 0.06)
        return (x0, y0, x1, y1), bar_y

    def _ocr_bar(self, context: Context, img, roi: tuple[int, int, int, int]) -> list:
        x0, y0, x1, y1 = roi
        detail = context.run_recognition(
            TAB_OCR_NODE,
            img,
            pipeline_override={
                TAB_OCR_NODE: {
                    "recognition": "OCR",
                    "roi": [x0, y0, max(1, x1 - x0), max(1, y1 - y0)],
                }
            },
        )
        results = []
        if detail and detail.all_results:
            for r in detail.all_results:
                if not isinstance(r, OCRResult):
                    continue
                text = re.sub(r"\s+", "", r.text or "")
                if text:
                    results.append((text, r.box))
        return results

    @staticmethod
    def _unanchor(pattern: str) -> str:
        if pattern.startswith("^"):
            pattern = pattern[1:]
        if pattern.endswith("$") and not pattern.endswith(r"\$"):
            pattern = pattern[:-1]
        return pattern

    @staticmethod
    def _match_target(results: list, patterns: list[re.Pattern], fallback_patterns: list[re.Pattern]):
        for active_patterns in (patterns, fallback_patterns):
            for text, box in results:
                for p in active_patterns:
                    m = p.search(text)
                    if not m:
                        continue
                    if active_patterns is fallback_patterns and len(text) <= 4:
                        continue
                    start, end = m.span()
                    if start == 0 and end == len(text):
                        return text, box
                    # OCR 可能把多个频道合并成一行，或只匹配长名称的一部分，
                    # 此时按字符宽度比例估算匹配文字在框内的位置
                    bx, by, bw, bh = _rect(box)
                    weights = [0.5 if ord(ch) < 128 else 1.0 for ch in text]
                    total = sum(weights) or 1.0
                    cum_start = sum(weights[:start])
                    cum_end = sum(weights[:end])
                    center_frac = (cum_start + cum_end) / 2 / total
                    width = max(20, int(bw * (cum_end - cum_start) / total))
                    cx = bx + int(bw * center_frac)
                    return text, [cx - width // 2, by, width, bh]
        return None

    @staticmethod
    def _layout_changed(before: list, after: list) -> bool:
        """判断滑动前后频道栏文字布局是否发生变化。"""
        if not before and not after:
            return False
        if not before or not after:
            return True

        common = 0
        shifted = 0
        for text, box in before:
            bx, by, _, _ = _rect(box)
            candidates = [_rect(b2) for t2, b2 in after if t2 == text]
            if not candidates:
                continue
            common += 1
            nearest = min(abs(c[0] - bx) + abs(c[1] - by) for c in candidates)
            if nearest > 12:
                shifted += 1

        # 大部分文字都能对上时，以它们是否移动为准（忽略 OCR 偶发漏字）
        if common >= max(1, min(len(before), len(after)) // 2):
            return shifted > 0
        return True

    def _verify_once(
        self,
        context: Context,
        img,
        verify_node: str,
        verify_patterns: list[re.Pattern],
        size: tuple[int, int],
    ) -> bool:
        if verify_node:
            detail = context.run_recognition(verify_node, img)
            if detail and detail.hit:
                return True

        if verify_patterns:
            w, h = size
            # 宽泛区域 + 可配置关键词，避免固定 ROI 在不同分辨率下失效
            x0, y0 = int(w * 0.03), int(h * 0.18)
            x1, y1 = int(w * 0.97), int(h * 0.48)
            detail = context.run_recognition(
                VERIFY_OCR_NODE,
                img,
                pipeline_override={
                    VERIFY_OCR_NODE: {
                        "recognition": "OCR",
                        "roi": [x0, y0, x1 - x0, y1 - y0],
                    }
                },
            )
            if detail and detail.all_results:
                for r in detail.all_results:
                    if not isinstance(r, OCRResult):
                        continue
                    text = re.sub(r"\s+", "", r.text or "")
                    if any(p.search(text) for p in verify_patterns):
                        return True

        return False

    def _wait_verify(
        self,
        context: Context,
        controller,
        verify_node: str,
        verify_patterns: list[re.Pattern],
        size: tuple[int, int],
        timeout: float,
    ) -> bool:
        deadline = time.time() + max(0.0, timeout)
        while True:
            img = self._screencap(controller)
            if img is not None:
                if self._verify_once(context, img, verify_node, verify_patterns, size):
                    return True
            if time.time() >= deadline:
                return False
            time.sleep(0.4)
