"""一件事收哪些参数：名字、默认值（也定了类型）、可选项、范围和说明。

流程的编辑框、预设和 ok-script 的设置页都从这里读，检查参数也只在这里做。
"""
from dataclasses import dataclass


class ParamError(ValueError):
    def __init__(self, key, text):
        super().__init__(text)
        self.key = key


@dataclass(frozen=True)
class Param:
    name: str
    default: object
    about: str = ''
    options: tuple = None
    low: object = None
    high: object = None


class Signature:
    def __init__(self, params):
        self.params = {p.name: p for p in params}

    @classmethod
    def from_config(cls, defaults, types=None, descriptions=None):
        types, descriptions = types or {}, descriptions or {}
        params = []
        for name, default in defaults.items():
            spec = types.get(name) or {}
            options = spec.get('options')
            params.append(Param(name, default, descriptions.get(name, ''),
                                tuple(options) if options is not None else None, spec.get('min'), spec.get('max')))
        return cls(params)

    def __contains__(self, name):
        return name in self.params

    def check(self, args):
        return {key: self.check_value(key, value) for key, value in args.items()}

    def check_value(self, key, value):
        param = self.params.get(key)
        if param is None:
            raise ParamError(key, f'没有设置「{key}」')
        default = param.default
        # bool 是 int 的子类，要先单独判断
        if isinstance(default, bool):
            ok = isinstance(value, bool)
        elif isinstance(default, int):
            ok = isinstance(value, int) and not isinstance(value, bool)
        elif isinstance(default, float):
            ok = isinstance(value, (int, float)) and not isinstance(value, bool)
            value = float(value) if ok else value
        else:
            ok = isinstance(value, type(default))
        if not ok:
            raise ParamError(key, f'应为 {type(default).__name__}，现在是 {value!r}')
        if param.options is not None and value not in param.options:
            raise ParamError(key, f'{value!r} 不在可选项里（{"、".join(map(str, param.options))}）')
        low, high = param.low, param.high
        if low is not None and value < low or high is not None and value > high:
            raise ParamError(key, f'{value!r} 超出 {low} 到 {high}')
        return value

    def defaults(self):
        return {name: p.default for name, p in self.params.items()}

    def descriptions(self):
        return {name: p.about for name, p in self.params.items() if p.about}

    def types(self):
        found = {}
        for name, p in self.params.items():
            spec = {'type': 'drop_down', 'options': list(p.options)} if p.options is not None else {}
            spec.update({k: v for k, v in (('min', p.low), ('max', p.high)) if v is not None})
            if spec:
                found[name] = spec
        return found
