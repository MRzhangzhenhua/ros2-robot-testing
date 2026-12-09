"""
Q12 测试报告生成器：多源数据采集 -> Jinja2 模板渲染 -> HTML 落盘.

数据归数据，样子归样子：本脚本只负责把数字算准，HTML 长什么样全写在 HTML_TEMPLATE 里。
改版式不用动一行 Python 代码，这是模板引擎最大的价值。
"""

import json
import re
import xml.etree.ElementTree as ET
from datetime import date

from jinja2 import Template

HISTORY_PATH = "src/my_robot_pkg/report/history.json"


# ---------- 数据源 1：colcon test-result 统计 ----------
def parse_test_summary(text):
    """
    从 Summary 行抠出用例统计.

    re.search 返回 Match 对象，.group(1) 取第一个捕获组，再 int() 转整数。
    """
    return {
        "total": int(re.search(r"(\d+) tests", text).group(1)),
        "errors": int(re.search(r"(\d+) errors", text).group(1)),
        "failures": int(re.search(r"(\d+) failures", text).group(1)),
        "skipped": int(re.search(r"(\d+) skipped", text).group(1)),
    }


# ---------- 数据源 2：coverage.xml ----------
def parse_coverage(path):
    """解析覆盖率总览 + 未覆盖模块 Top5，返回 dict 供模板渲染."""
    root = ET.parse(path).getroot()
    modules = []
    for elem in root.iter("class"):
        # line-rate 读出来是字符串，必须转 float 才能按数值排序
        # （否则 '0' < '0.5' 这种字符串比较会悄悄排错）
        modules.append((elem.attrib["name"], float(elem.attrib["line-rate"])))
    # 按元组第 2 个元素（覆盖率）升序，取最低 5 个
    worst = sorted(modules, key=lambda x: x[1])[:5]
    return {
        "line_rate": float(root.attrib["line-rate"]),
        "branch_rate": float(root.attrib["branch-rate"]),
        "worst": worst,
    }


# ---------- 数据源 3：性能基线九维度 ----------
def build_metrics():
    """
    构造九项性能基线，算出相对偏移与恶化标记.

    偏移公式 (current - baseline) / baseline 是相对变化：
    20->30 涨 50%，80->90 只涨 12.5%，绝对差值都是 10 但严重程度天差地别。
    higher_is_bad 区分方向：CPU/响应时间涨是恶化，磁盘空间/消息频率降才是恶化。
    """
    metrics = [
        {"name": "CPU", "baseline": 20.0, "current": 30.0, "unit": "%", "higher_is_bad": True},
        {"name": "内存", "baseline": 500.0, "current": 700.0, "unit": "MB", "higher_is_bad": True},
        {"name": "磁盘空间", "baseline": 100.0, "current": 80.0, "unit": "GB", "higher_is_bad": False},
        {"name": "消息频率", "baseline": 50.0, "current": 55.0, "unit": "Hz", "higher_is_bad": False},
        {
            "name": "指令响应时间",
            "baseline": 120.0,
            "current": 180.0,
            "unit": "ms",
            "higher_is_bad": True,
        },
        {"name": "任务完成时间", "baseline": 8.0, "current": 10.0, "unit": "s", "higher_is_bad": True},
        {"name": "电机温度", "baseline": 35.0, "current": 42.0, "unit": "°C", "higher_is_bad": True},
        {"name": "电池消耗", "baseline": 10.0, "current": 15.0, "unit": "%", "higher_is_bad": True},
        {
            "name": "定位与运动误差",
            "baseline": 0.05,
            "current": 0.08,
            "unit": "m",
            "higher_is_bad": True,
        },
    ]
    for m in metrics:
        # baseline 为 0 会除零，真实数据接入时需用绝对偏移兜底；示例数据不会有 0
        m["deviation"] = (m["current"] - m["baseline"]) / m["baseline"] if m["baseline"] else 0.0
        # 把"好/坏"在 Python 侧算好写回字典，模板里只管展示一个布尔值
        m["is_bad"] = m["deviation"] > 0 if m["higher_is_bad"] else m["deviation"] < 0
    return metrics


# ---------- 数据源 4：失败/跳过用例清单 ----------
def parse_failures(path):
    """
    从 pytest.xml 抠出失败/错误/跳过用例清单.

    find() 找不到子元素时返回 None（不是空字符串），故用 is not None 判断。
    通过用例是光杆 <testcase/>，没有子元素，自然不会被收进清单。
    """
    root = ET.parse(path).getroot()
    cases = []
    for tc in root.iter("testcase"):
        for tag, status in (
            ("failure", "FAILED"),
            ("error", "ERROR"),
            ("skipped", "SKIPPED"),
        ):
            node = tc.find(tag)
            if node is not None:
                cases.append({
                    "name": tc.attrib["name"],
                    "status": status,
                    "message": node.attrib.get("message", ""),
                })
    return cases


# ---------- 数据源 5：历史趋势（json 持久化） ----------
def load_history(path):
    """读历史记录；首次运行文件不存在时返回空 dict（这是正常状态，不是错误）."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save_history(path, today_data):
    """把今天的数字记一笔；key 用日期，同一天重跑会覆盖旧值."""
    history = load_history(path)
    history[date.today().isoformat()] = today_data
    with open(path, "w", encoding="utf-8") as f:
        # ensure_ascii=False 让中文不变成 \uXXXX；indent=2 便于人眼查看
        json.dump(history, f, ensure_ascii=False, indent=2)


def calc_delta(history, today_line_rate):
    """算今日覆盖率较上一次的差值；无历史返回 None 供模板显示「—」."""
    if not history:
        return None
    # 日期字符串 "2026-12-09" 的字典序就是时间序，排序后取最后一个即最近一次
    latest_key = sorted(history.keys())[-1]
    return today_line_rate - history[latest_key]["line_rate"]


# ---------- 样子：HTML 模板 ----------
# 三根柱子：{{ 变量 }} 输出 / {% for %} 循环 / {% if %} 判断
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>ROS2 测试报告</title>
<style>
  body {
    font-family: "Noto Sans CJK SC", "Microsoft YaHei", sans-serif;
    margin: 2em;
    color: #222;
  }
  h1 { color: #1a73e8; border-bottom: 2px solid #1a73e8; padding-bottom: 0.3em; }
  h2 { color: #333; margin-top: 1.6em; }
  table { border-collapse: collapse; width: 100%; margin: 1em 0; }
  th, td { border: 1px solid #ddd; padding: 8px 12px; text-align: left; }
  th { background: #f2f2f2; }
  .bad { color: #d32f2f; font-weight: bold; }
  .good { color: #388e3c; }
  .summary { font-size: 1.1em; background: #f8f9fa; padding: 0.8em 1em; border-radius: 6px; }
  small { color: #888; }
</style>
</head>
<body>
<h1>ROS2 测试报告</h1>

<h2>一、测试结果</h2>
<p class="summary">
  共 {{ summary.total }} 个用例：{{ summary.failures }} 失败 /
  {{ summary.errors }} 错误 / {{ summary.skipped }} 跳过
</p>

<h2>二、代码覆盖率</h2>
<p>
  行覆盖率
  <span class="{{ 'bad' if coverage.line_rate < 0.6 else 'good' }}"
  >{{ "%.2f"|format(coverage.line_rate * 100) }}%</span>，
  分支覆盖率 {{ "%.2f"|format(coverage.branch_rate * 100) }}%
</p>
<p>
  较上次：
  {% if delta is none %}
  <span class="good">—（首次运行，无历史对比）</span>
  {% else %}
  <span class="{{ 'good' if delta >= 0 else 'bad' }}">{{ "%+.2f"|format(delta * 100) }}%</span>
  {% endif %}
</p>
<h3>未覆盖模块 Top5</h3>
<table>
  <tr><th>模块</th><th>行覆盖率</th></tr>
  {% for name, rate in coverage.worst %}
  <tr><td>{{ name }}</td><td class="bad">{{ "%.2f"|format(rate * 100) }}%</td></tr>
  {% endfor %}
</table>
<p><small>注：产品模块跑在子进程里，coverage 未 trace 到，故覆盖率多为 0（Q7 已记录的统计假象）。</small></p>

<h2>三、性能基线九维度</h2>
<table>
  <tr><th>指标</th><th>基线</th><th>当前</th><th>单位</th><th>偏移</th><th>状态</th></tr>
  {% for m in metrics %}
  <tr>
    <td>{{ m.name }}</td>
    <td>{{ m.baseline }}</td>
    <td>{{ m.current }}</td>
    <td>{{ m.unit }}</td>
    <td class="{{ 'bad' if m.is_bad else 'good' }}">{{ "%+.1f"|format(m.deviation * 100) }}%</td>
    <td class="{{ 'bad' if m.is_bad else 'good' }}">{{ '恶化' if m.is_bad else '正常' }}</td>
  </tr>
  {% endfor %}
</table>
<p><small>注：性能基线为示例数据，真实值需在无负载工况下采集后接入。</small></p>

<h2>四、失败 / 跳过用例清单</h2>
{% if failures %}
<table>
  <tr><th>用例</th><th>状态</th><th>信息</th></tr>
  {% for c in failures %}
  <tr>
    <td>{{ c.name }}</td>
    <td class="{{ 'bad' if c.status != 'SKIPPED' else 'good' }}">{{ c.status }}</td>
    <td style="word-break:break-all">{{ c.message }}</td>
  </tr>
  {% endfor %}
</table>
{% else %}
<p class="good">本次无失败或跳过用例</p>
{% endif %}

</body>
</html>
"""


def main():
    """采集五路数据 -> 渲染 -> 落盘。在 ~/ros2_ws 目录下运行."""
    # 注：29 是变异验证时的临时值，验证完已改回真实基线 27
    summary = parse_test_summary("Summary: 27 tests, 0 errors, 0 failures, 1 skipped")
    coverage = parse_coverage("build/my_robot_pkg/coverage.xml")
    metrics = build_metrics()
    failures = parse_failures("build/my_robot_pkg/pytest.xml")

    # 顺序关键：先拿旧历史算 delta，再存今天。反了就是拿今天跟自己比，永远 0%
    history = load_history(HISTORY_PATH)
    delta = calc_delta(history, coverage["line_rate"])
    save_history(HISTORY_PATH, {
        "line_rate": coverage["line_rate"],
        "total": summary["total"],
    })

    tpl = Template(HTML_TEMPLATE)
    html = tpl.render(
        summary=summary,
        coverage=coverage,
        metrics=metrics,
        failures=failures,
        delta=delta,
    )

    with open("report.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("报告已生成：report.html")


if __name__ == "__main__":
    main()
