"""Oracle 引擎 - 预期结果判断（5 种 Oracle）"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum


class OracleType(Enum):
    """Oracle 类型"""
    COMMON_SENSE = "common_sense"           # 常识
    INDUSTRY_CONVENTION = "industry"        # 行业惯例
    EXTERNAL_CONSISTENCY = "external"       # 外部一致性
    INTERNAL_CONSISTENCY = "internal"       # 内部一致性
    SELF_CONSISTENCY = "self"              # 自我一致性


@dataclass
class OracleResult:
    """Oracle 判断结果"""
    oracle_type: OracleType
    passed: bool
    confidence: float  # 0-1
    description: str
    evidence: str = ""


@dataclass
class ActionObservation:
    """操作观察"""
    action: str
    before_state: Dict[str, Any]  # 操作前状态
    after_state: Dict[str, Any]   # 操作后状态
    success: bool
    error_message: str = ""


class OracleEngine:
    """Oracle 引擎 - 5 种预期结果判断"""
    
    def __init__(self):
        self._history: List[ActionObservation] = []
        self._industry_rules: Dict[str, Dict[str, Any]] = {}
        self._internal_rules: Dict[str, List[str]] = {}
    
    def judge(self, observation: ActionObservation, 
              context: Dict[str, Any] = None) -> List[OracleResult]:
        """使用 5 种 Oracle 判断操作结果
        
        Args:
            observation: 操作观察
            context: 上下文信息
        Returns:
            各 Oracle 的判断结果列表
        """
        results = []
        
        # 1. 常识判断
        results.append(self._common_sense_judge(observation))
        
        # 2. 行业惯例判断
        results.append(self._industry_judge(observation, context))
        
        # 3. 外部一致性判断
        results.append(self._external_consistency_judge(observation, context))
        
        # 4. 内部一致性判断
        results.append(self._internal_consistency_judge(observation))
        
        # 5. 自我一致性判断
        results.append(self._self_consistency_judge(observation))
        
        # 记录历史
        self._history.append(observation)
        
        return results
    
    def _common_sense_judge(self, observation: ActionObservation) -> OracleResult:
        """常识判断：按钮点了应该有反应"""
        # 如果操作成功但状态没变化，可能是问题
        if observation.success:
            state_changed = observation.before_state != observation.after_state
            if not state_changed:
                # 某些操作成功但状态不变是正常的（如查看详情）
                if "查看" in observation.action or "详情" in observation.action:
                    return OracleResult(
                        oracle_type=OracleType.COMMON_SENSE,
                        passed=True,
                        confidence=0.8,
                        description="查看详情操作成功，页面状态不变是正常的"
                    )
                else:
                    return OracleResult(
                        oracle_type=OracleType.COMMON_SENSE,
                        passed=False,
                        confidence=0.6,
                        description="操作成功但页面状态未变化，可能存在问题"
                    )
        
        return OracleResult(
            oracle_type=OracleType.COMMON_SENSE,
            passed=True,
            confidence=0.7,
            description="操作结果符合常识预期"
        )
    
    def _industry_judge(self, observation: ActionObservation, 
                       context: Dict[str, Any] = None) -> OracleResult:
        """行业惯例判断：电商下单流程大家都差不多"""
        action = observation.action
        
        # 电商行业惯例
        if "下单" in action or "提交订单" in action:
            # 下单后应该跳转到订单详情或支付页面
            if observation.success:
                new_url = observation.after_state.get("url", "")
                if "order" in new_url or "pay" in new_url:
                    return OracleResult(
                        oracle_type=OracleType.INDUSTRY_CONVENTION,
                        passed=True,
                        confidence=0.9,
                        description="下单后跳转到订单/支付页面，符合行业惯例"
                    )
        
        if "支付" in action:
            # 支付后应该有成功提示
            if observation.success:
                return OracleResult(
                    oracle_type=OracleType.INDUSTRY_CONVENTION,
                    passed=True,
                    confidence=0.85,
                    description="支付操作成功，符合行业惯例"
                )
        
        return OracleResult(
            oracle_type=OracleType.INDUSTRY_CONVENTION,
            passed=True,
            confidence=0.5,
            description="未匹配行业惯例规则，跳过判断"
        )
    
    def _external_consistency_judge(self, observation: ActionObservation,
                                   context: Dict[str, Any] = None) -> OracleResult:
        """外部一致性判断：和同类竞品比"""
        # 目前简化实现，未来可以接入竞品对比
        return OracleResult(
            oracle_type=OracleType.EXTERNAL_CONSISTENCY,
            passed=True,
            confidence=0.5,
            description="外部一致性判断暂未实现"
        )
    
    def _internal_consistency_judge(self, observation: ActionObservation) -> OracleResult:
        """内部一致性判断：同类操作行为应该一致"""
        action = observation.action
        
        # 查找同类操作的历史记录
        similar_actions = [h for h in self._history 
                          if self._is_similar_action(h.action, action)]
        
        if not similar_actions:
            return OracleResult(
                oracle_type=OracleType.INTERNAL_CONSISTENCY,
                passed=True,
                confidence=0.5,
                description="无同类操作历史，跳过判断"
            )
        
        # 检查同类操作的成功率
        success_count = sum(1 for h in similar_actions if h.success)
        success_rate = success_count / len(similar_actions)
        
        # 如果同类操作成功率很高，但这次失败了，可能是问题
        if success_rate > 0.8 and not observation.success:
            return OracleResult(
                oracle_type=OracleType.INTERNAL_CONSISTENCY,
                passed=False,
                confidence=0.7,
                description=f"同类操作成功率 {success_rate:.0%}，但本次失败"
            )
        
        return OracleResult(
            oracle_type=OracleType.INTERNAL_CONSISTENCY,
            passed=True,
            confidence=0.6,
            description="操作结果与同类操作一致"
        )
    
    def _self_consistency_judge(self, observation: ActionObservation) -> OracleResult:
        """自我一致性判断：同样操作结果应该稳定"""
        # 查找完全相同的历史操作
        identical_actions = [h for h in self._history 
                            if h.action == observation.action 
                            and h.before_state == observation.before_state]
        
        if not identical_actions:
            return OracleResult(
                oracle_type=OracleType.SELF_CONSISTENCY,
                passed=True,
                confidence=0.5,
                description="无相同操作历史，跳过判断"
            )
        
        # 检查结果是否一致
        last_result = identical_actions[-1].success
        if last_result != observation.success:
            return OracleResult(
                oracle_type=OracleType.SELF_CONSISTENCY,
                passed=False,
                confidence=0.8,
                description=f"相同操作上次{'成功' if last_result else '失败'}，本次{'成功' if observation.success else '失败'}"
            )
        
        return OracleResult(
            oracle_type=OracleType.SELF_CONSISTENCY,
            passed=True,
            confidence=0.9,
            description="操作结果与历史一致"
        )
    
    def _is_similar_action(self, action1: str, action2: str) -> bool:
        """判断两个操作是否相似
        
        使用多维度相似性判断：
        1. 关键词提取和匹配
        2. 编辑距离（用于模糊匹配）
        3. 操作类型匹配（点击、输入等）
        """
        # 提取关键词（去除常见停用词）
        keywords1 = self._extract_keywords(action1)
        keywords2 = self._extract_keywords(action2)
        
        # 如果关键词集合相同，认为相似
        if keywords1 == keywords2:
            return True
        
        # 计算关键词重叠率
        if keywords1 and keywords2:
            overlap = len(keywords1 & keywords2)
            min_len = min(len(keywords1), len(keywords2))
            if min_len > 0 and overlap / min_len >= 0.5:
                return True
        
        # 计算编辑距离（用于模糊匹配）
        edit_dist = self._edit_distance(action1, action2)
        max_len = max(len(action1), len(action2))
        if max_len > 0 and edit_dist / max_len <= 0.3:
            return True
        
        return False
    
    def _extract_keywords(self, text: str) -> set:
        """提取关键词"""
        # 常见停用词
        stop_words = {"的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看", "好", "自己", "这"}
        
        # 简单分词（按字符分割，实际应用中可以使用更复杂的分词）
        keywords = set()
        for char in text:
            if char not in stop_words and len(char) > 0:
                keywords.add(char)
        
        return keywords
    
    def _edit_distance(self, s1: str, s2: str) -> int:
        """计算编辑距离"""
        m, n = len(s1), len(s2)
        dp = [[0] * (n + 1) for _ in range(m + 1)]
        
        for i in range(m + 1):
            dp[i][0] = i
        for j in range(n + 1):
            dp[0][j] = j
        
        for i in range(1, m + 1):
            for j in range(1, n + 1):
                if s1[i-1] == s2[j-1]:
                    dp[i][j] = dp[i-1][j-1]
                else:
                    dp[i][j] = min(dp[i-1][j], dp[i][j-1], dp[i-1][j-1]) + 1
        
        return dp[m][n]
    
    def get_consensus(self, results: List[OracleResult]) -> Dict[str, Any]:
        """获取 Oracle 共识"""
        if not results:
            return {"consensus": "unknown", "confidence": 0}
        
        passed_count = sum(1 for r in results if r.passed)
        total = len(results)
        avg_confidence = sum(r.confidence for r in results) / total
        
        if passed_count == total:
            consensus = "all_pass"
        elif passed_count > total / 2:
            consensus = "majority_pass"
        else:
            consensus = "majority_fail"
        
        return {
            "consensus": consensus,
            "passed_count": passed_count,
            "total": total,
            "avg_confidence": avg_confidence,
        }
