"""跑预设用到的东西：导航、造 RunLoop、领奖、记检查点，以及时间和等待。预设只认这个，不认 ok 的任务。"""
import time
from dataclasses import dataclass


@dataclass
class Engine:
    nav: object
    # (job, between_runs, settings) -> 有 run() 和 runs 的对象
    loop: object
    claim: object
    # (slug, text)
    checkpoint: object
    log: object = print
    clock: object = time.time
    wait: object = time.sleep
    # 跑第一个块之前做的准备
    prepare: object = lambda: None
