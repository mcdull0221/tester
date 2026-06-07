"""AI diagnosis command."""

from src.utils.config import load_config
from src.utils.logger import setup_logger


def cmd_diagnose(args):
    """Run AI diagnosis on a failed execution record."""
    config = load_config()
    setup_logger(level='INFO')

    from src.agents.diagnostic import DiagnosticAgent

    agent = DiagnosticAgent()
    diagnosis = agent.diagnose(args.exec_id)

    print(f"\n诊断报告: {args.exec_id}")
    print(f"{'='*50}")
    print(f"  是否为产品缺陷: {'是' if diagnosis.is_bug else '否'}")
    print(f"  根因分类: {diagnosis.root_cause}")
    print(f"  置信度: {diagnosis.confidence:.0%}")
    print(f"  修复建议: {diagnosis.suggestion}")
    print(f"  自动创建缺陷: {'是' if diagnosis.should_create_defect else '否'}")
    print(f"{'='*50}")

    if getattr(args, 'verbose', False) and diagnosis.raw_output:
        print(f"\n原始输出:\n{diagnosis.raw_output}")
