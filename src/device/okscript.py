"""ok-script 任务上的 Device。"""
from src.device.base import Device

# 鼠标在两次点击之间停在这里：悬停的页签和行会高亮得和选中差不多，干扰选中判断
PARK = (0.97, 0.5)


class OkScriptDevice(Device):
    def __init__(self, task, ocr_height=1080, threshold=0.6):
        self.task = task
        self.ocr_height = ocr_height
        self.threshold = threshold

    def frame(self):
        return self.task.next_frame()

    def ocr(self, img, threshold=None):
        h, w = img.shape[:2]
        # target_height 是绝对高度，按游戏窗口高度换算：整帧缩到 ocr_height，放大过的局部保持放大
        target = int(h * self.ocr_height / self.task.height)
        boxes = self.task.ocr(frame=img, target_height=target, threshold=self.threshold if threshold is None else threshold)
        return [{'t': b.name.strip(), 'x': (b.x + b.width / 2) / w, 'y': (b.y + b.height / 2) / h}
                for b in boxes if b.name and b.name.strip()]

    def click(self, x, y):
        # 局内的轮次弹窗不认 click_relative 那种一下就松开的点击
        self.task.click_relative_random(x, y, x, y)
        self.task.sleep(0.15)
        self.park()

    def park(self):
        self.task.move_relative(*PARK)

    def key(self, name, hold=None):
        if hold is None:
            self.task.send_key(name)
        else:
            self.task.send_key(name, down_time=hold)

    def attack(self, hold=None):
        if hold is None:
            self.task.click()
            return
        self.task.mouse_down()
        try:
            self.task.sleep(max(0.0, float(hold)))
        finally:
            # 中途抛异常（任务被停止）也要松开，不然左键一直按着
            self.task.mouse_up()

    def key_down(self, name):
        self.task.send_key_down(name)

    def key_up(self, name):
        self.task.send_key_up(name)

    def turn(self, dx, dy):
        self.task.move_mouse_relative(dx, dy)

    def find(self, img, label, region=None, threshold=None):
        box = None if region is None else self.task.box_of_screen(*region, name=label)
        return self.task.find_one(label, frame=img, box=box, threshold=threshold or 0) is not None

    def log(self, msg):
        self.task.log_info(msg)

    def snapshot(self, name, frame=None):
        self.task.screenshot(name, frame)

    def scroll(self, x, y, notches):
        step = 1 if notches > 0 else -1
        for _ in range(abs(notches)):
            self.task.scroll_relative(x, y, step)
            self.task.sleep(0.015)

    def sleep(self, seconds):
        self.task.sleep(seconds)
