import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EVENT_LOG = PROJECT_ROOT / "logs" / "events.jsonl"


def load_events(log_file: Path) -> list[dict[str, Any]]:
    if not log_file.exists():
        return []

    events = []
    with open(log_file, "r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            text = line.strip()
            if not text:
                continue

            try:
                events.append(json.loads(text))
            except json.JSONDecodeError as error:
                print(f"跳过第 {line_number} 行：不是合法 JSON：{error}", file=sys.stderr)

    return events


def build_summary(events: list[dict[str, Any]]) -> dict[str, Any]:
    conversions = filter_events(events, "conversion")
    asks = filter_events(events, "ask")
    feedbacks = filter_events(events, "user_feedback")
    dissatisfied_feedbacks = [
        event for event in feedbacks if event.get("rating") == "不满意"
    ]

    conversion_elapsed = [
        event.get("elapsed_seconds")
        for event in conversions
        if isinstance(event.get("elapsed_seconds"), int | float)
    ]
    successful_conversions = [
        event for event in conversions if event.get("success") is True
    ]
    failed_conversions = [
        event for event in conversions if event.get("success") is False
    ]

    events_by_id = {
        event["event_id"]: event
        for event in events
        if event.get("event_id")
    }
    dissatisfied_cases = build_dissatisfied_cases(
        dissatisfied_feedbacks,
        events_by_id,
    )
    intent_misclassification = build_intent_misclassification(dissatisfied_cases)

    return {
        "total_events": len(events),
        "conversion_count": len(conversions),
        "ask_count": len(asks),
        "feedback_count": len(feedbacks),
        "successful_conversion_count": len(successful_conversions),
        "failed_conversion_count": len(failed_conversions),
        "conversion_success_rate": safe_rate(
            len(successful_conversions),
            len(conversions),
        ),
        "average_elapsed_seconds": round(mean(conversion_elapsed), 2)
        if conversion_elapsed
        else None,
        "dissatisfied_feedback_count": len(dissatisfied_feedbacks),
        "dissatisfied_feedback_rate": safe_rate(
            len(dissatisfied_feedbacks),
            len(feedbacks),
        ),
        "top_issue_types": top_values(
            event.get("issue_type") or "未填写"
            for event in dissatisfied_feedbacks
        ),
        "top_unsupported_reasons": top_values(
            event.get("unsupported_reason")
            for event in events
            if event.get("unsupported_reason")
        ),
        "top_user_goals": top_values(
            event.get("user_goal")
            for event in events
            if event.get("user_goal")
        ),
        "top_expected_actions": top_values(
            event.get("expected_action") or "未填写"
            for event in dissatisfied_feedbacks
        ),
        "action_stats": build_action_stats(conversions),
        "intent_misclassification": intent_misclassification,
        "dissatisfied_cases": dissatisfied_cases,
    }


def build_intent_misclassification(
    dissatisfied_cases: list[dict[str, Any]],
) -> dict[str, Any]:
    """统计意图识别误判率：用户填了明确的期待动作，且与实际执行动作不一致。

    仅在 expected_action 非空、非 new_feature 时纳入分母（这些才是“可判定对错”的样本）；
    样本量小时该指标只是早期信号，打印与 AI prompt 中均带 n 标注。
    """
    judgeable = [
        case
        for case in dissatisfied_cases
        if case.get("expected_action")
        and case.get("expected_action") != "new_feature"
    ]
    misclassified = [
        case
        for case in judgeable
        if case.get("expected_action") != case.get("actual_action")
    ]

    return {
        "judgeable_count": len(judgeable),
        "misclassified_count": len(misclassified),
        "misclassification_rate": safe_rate(len(misclassified), len(judgeable)),
    }


def build_action_stats(conversions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    action_names = sorted(
        {event.get("action") or "unknown" for event in conversions}
    )
    stats = []

    for action in action_names:
        action_events = [
            event for event in conversions if (event.get("action") or "unknown") == action
        ]
        success_count = sum(1 for event in action_events if event.get("success") is True)
        elapsed = [
            event.get("elapsed_seconds")
            for event in action_events
            if isinstance(event.get("elapsed_seconds"), int | float)
        ]
        stats.append(
            {
                "action": action,
                "count": len(action_events),
                "success_rate": safe_rate(success_count, len(action_events)),
                "average_elapsed_seconds": round(mean(elapsed), 2)
                if elapsed
                else None,
            }
        )

    return stats


def build_dissatisfied_cases(
    dissatisfied_feedbacks: list[dict[str, Any]],
    events_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    cases = []

    for feedback in dissatisfied_feedbacks:
        target_event_id = feedback.get("feedback_for_event_id")
        target_event = events_by_id.get(target_event_id, {})
        cases.append(
            {
                "feedback_event_id": feedback.get("event_id"),
                "feedback_for_event_id": target_event_id,
                "rating": feedback.get("rating"),
                "issue_type": feedback.get("issue_type"),
                "expected_action": feedback.get("expected_action"),
                "comment": feedback.get("comment"),
                "actual_event_type": target_event.get("event_type"),
                "actual_action": target_event.get("action") or feedback.get("action"),
                "actual_success": target_event.get("success")
                if "success" in target_event
                else feedback.get("success"),
                "actual_user_goal": target_event.get("user_goal"),
                "actual_error": target_event.get("error"),
                "unsupported_reason": target_event.get("unsupported_reason"),
            }
        )

    return cases


def print_report(summary: dict[str, Any]) -> None:
    print("=== 日志概览 ===")
    print(f"总事件数：{summary['total_events']}")
    print(f"转换总次数：{summary['conversion_count']}")
    print(f"追问/暂不支持次数：{summary['ask_count']}")
    print(f"反馈总数：{summary['feedback_count']}")
    print(f"成功率：{format_rate(summary['conversion_success_rate'])}")
    print(f"平均耗时：{format_seconds(summary['average_elapsed_seconds'])}")
    print(f"不满意率：{format_rate(summary['dissatisfied_feedback_rate'])}")
    misclassification = summary["intent_misclassification"]
    print(
        f"意图识别误判率：{format_rate(misclassification['misclassification_rate'])}"
        f"（n={misclassification['judgeable_count']}）"
    )
    print()

    print("=== 按动作统计 ===")
    if not summary["action_stats"]:
        print("暂无转换动作")
    for item in summary["action_stats"]:
        print(
            f"- {item['action']}：{item['count']} 次，"
            f"成功率 {format_rate(item['success_rate'])}，"
            f"平均耗时 {format_seconds(item['average_elapsed_seconds'])}"
        )
    print()

    print_top("最常见问题类型", summary["top_issue_types"])
    print_top("用户原本期待的动作", summary["top_expected_actions"])
    print_top("最多的 unsupported_reason", summary["top_unsupported_reasons"])
    print_top("最常见的用户真实目标 user_goal", summary["top_user_goals"])

    print("=== 不满意 Bad Cases ===")
    if not summary["dissatisfied_cases"]:
        print("暂无不满意反馈")
    for case in summary["dissatisfied_cases"][:10]:
        print(
            f"- feedback={case['feedback_event_id']} -> target={case['feedback_for_event_id']}，"
            f"实际动作={case['actual_action']}，期待={case['expected_action'] or '未填写'}，"
            f"问题={case['issue_type'] or '未填写'}，备注={case['comment'] or '无'}"
        )


def print_top(title: str, values: list[dict[str, Any]]) -> None:
    print(f"=== {title} ===")
    if not values:
        print("暂无数据")
    for item in values:
        print(f"- {item['value']}：{item['count']} 次")
    print()


def run_ai_analysis(summary: dict[str, Any]) -> None:
    sys.path.insert(0, str(PROJECT_ROOT))

    from services.llm_client import LLMConfigError, call_llm

    system_prompt = """
你是一个文档处理 Agent 的产品分析助手。
你会基于结构化日志摘要输出高价值产品洞察。
不要夸大样本量；如果数据很少，要明确说明结论只是早期信号。
输出必须包含：
1. 本周用户最想要的新功能
2. 最严重的失败原因
3. 应该优先修的 prompt bad case
4. 应该新增的工具能力
5. 下一步最小可执行改进
""".strip()
    user_prompt = f"""
下面是日志统计摘要。日志不包含文档正文，只包含操作、结果、反馈与用户目标。

{json.dumps(summary, ensure_ascii=False, indent=2)}
""".strip()

    try:
        analysis = call_llm(system_prompt=system_prompt, user_prompt=user_prompt)
    except LLMConfigError as error:
        print(f"AI 分析不可用：{error}")
        return
    except RuntimeError as error:
        print(f"AI 分析失败：{error}")
        return

    print()
    print("=== AI 产品分析 ===")
    print(analysis)


def filter_events(events: list[dict[str, Any]], event_type: str) -> list[dict[str, Any]]:
    return [event for event in events if event.get("event_type") == event_type]


def safe_rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None

    return numerator / denominator


def top_values(values, limit: int = 5) -> list[dict[str, Any]]:
    counter = Counter(value for value in values if value)
    return [
        {"value": value, "count": count}
        for value, count in counter.most_common(limit)
    ]


def format_rate(value: float | None) -> str:
    if value is None:
        return "暂无数据"

    return f"{value * 100:.1f}%"


def format_seconds(value: float | None) -> str:
    if value is None:
        return "暂无数据"

    return f"{value:.2f} 秒"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="分析 Agent 事件日志")
    parser.add_argument(
        "--log-file",
        default=str(DEFAULT_EVENT_LOG),
        help="事件日志路径，默认 logs/events.jsonl",
    )
    parser.add_argument(
        "--ai",
        action="store_true",
        help="在基础统计后调用 LLM 输出产品分析",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    log_file = Path(args.log_file)
    events = load_events(log_file)

    if not events:
        print(f"暂无日志数据：{log_file}")
        return 0

    summary = build_summary(events)
    print_report(summary)

    if args.ai:
        run_ai_analysis(summary)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
