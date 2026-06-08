"""Generate test cases for 销货宝 用户留言 and 福气积分 modules."""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

from src.storage.case_store import CaseStore
from src.storage.case_model import TestCase, TestStep
from datetime import datetime, timezone

store = CaseStore()

def make_case(sub_function, test_item, priority, scenario, preconditions,
              expected_result, steps, module, base_url=''):
    """Helper to build and insert a TestCase."""
    ts = []
    for s in steps:
        ts.append(TestStep(
            step=s[0], action=s[1], data=s[2],
            selector_hint=s[3], action_type=s[4],
        ))
    if ts:
        ts[-1].expected = expected_result
    tc = TestCase(
        sub_function=sub_function, test_item=test_item, priority=priority,
        preconditions=preconditions, test_steps=ts, expected_result=expected_result,
        module_path=module, case_type='功能测试', exec_method='自动',
        source_type='AI生成', scenario_type=scenario, target_url=base_url,
        review_status='待评审', created_at=datetime.now(timezone.utc).isoformat(),
    )
    store.insert(tc)

msg_module = '销货宝/示例平台/用户中心/用户留言'
pts_module = '销货宝/示例平台/用户中心/福气积分'

# ============================================================
# 用户留言 (15 cases)
# ============================================================
N = [
    ('留言列表-正向-查看留言列表', '验证留言列表页正常加载并显示统计卡片',
     'P0', 'positive',
     '1. 已登录示例平台平台；2. 存在至少1条用户留言数据。',
     '列表正常展示留言记录，统计卡片均有值。',
     [(1,'navigate','','','navigate'), (2,'assert','所有留言总数>0','','assert_visible'),
      (3,'assert','今日待回复条数>=0','','assert_visible'), (4,'assert','今日新增留言数>=0','','assert_visible')]),

    ('留言列表-正向-代理商筛选', '验证按代理商筛选后列表仅显示该代理商留言',
     'P1', 'positive',
     '1. 已登录示例平台平台；2. 存在多个代理商的留言数据。',
     '列表仅显示所选代理商的留言。',
     [(1,'navigate','','','navigate'), (2,'select','代理商名称A','代理商','select'),
      (3,'click','','搜索','button'), (4,'assert','列表仅含代理商A的留言','','assert_visible')]),

    ('留言列表-正向-网点筛选', '验证按网点筛选后列表仅显示该网点留言',
     'P1', 'positive',
     '1. 已登录示例平台平台；2. 存在多个网点的留言数据。',
     '列表仅显示所选网点的留言。',
     [(1,'navigate','','','navigate'), (2,'select','网点名称A','网点','select'),
      (3,'click','','搜索','button'), (4,'assert','列表仅含网点A的留言','','assert_visible')]),

    ('留言列表-正向-组合筛选', '验证同时选择代理商和网点后列表正确过滤',
     'P1', 'positive',
     '1. 已登录示例平台平台；2. 存在多代理商多网点的留言数据。',
     '列表仅显示该代理商下该网点的留言。',
     [(1,'navigate','','','navigate'), (2,'select','代理商A','代理商','select'),
      (3,'select','网点A','网点','select'), (4,'click','','搜索','button'),
      (5,'assert','列表同时匹配代理商A和网点A','','assert_visible')]),

    ('留言列表-正向-重置筛选', '验证点击重置后筛选条件清空并显示全部留言',
     'P1', 'positive',
     '1. 已登录示例平台平台；2. 已设置筛选条件并搜索。',
     '筛选条件清空，列表恢复显示全部留言。',
     [(1,'navigate','','','navigate'), (2,'select','代理商A','代理商','select'),
      (3,'click','','搜索','button'), (4,'click','','重置','button'),
      (5,'assert','筛选器恢复默认值','','assert_visible'),
      (6,'assert','列表显示全部留言','','assert_visible')]),

    ('留言列表-正向-回复留言', '验证对待回复留言回复后状态变为已回复',
     'P0', 'positive',
     '1. 已登录示例平台平台；2. 存在至少1条未回复的留言。',
     '回复成功提交，该留言状态变为已回复。',
     [(1,'navigate','','','navigate'), (2,'click','','回复','button'),
      (3,'fill','测试回复内容-自动验证','回复内容','input'),
      (4,'click','','提交回复','button'), (5,'assert','状态变为已回复','','assert_visible')]),

    ('留言列表-边界-已有回复可修改', '验证已回复留言可查看回复内容并支持修改',
     'P1', 'state_transition',
     '1. 已登录示例平台平台；2. 存在已回复的留言。',
     '显示已回复内容，可修改回复。',
     [(1,'navigate','','','navigate'), (2,'click','','查看回复','button'),
      (3,'assert','显示已回复内容','','assert_visible'),
      (4,'fill','修改后的回复内容','回复内容','input'),
      (5,'click','','提交回复','button'), (6,'assert','回复内容已更新','','assert_visible')]),

    ('留言列表-负向-空内容回复', '验证回复内容为空时提交被拒绝',
     'P1', 'negative',
     '1. 已登录示例平台平台；2. 存在未回复的留言。',
     '提示回复内容不能为空。',
     [(1,'navigate','','','navigate'), (2,'click','','回复','button'),
      (3,'fill','','回复内容','input'), (4,'click','','提交回复','button'),
      (5,'assert','提示回复内容不能为空','','assert_visible')]),

    ('留言列表-正向-查看留言详情', '验证点击留言后能看到完整详情信息',
     'P1', 'positive',
     '1. 已登录示例平台平台；2. 存在留言数据。',
     '详情页展示完整留言信息、时间、用户信息。',
     [(1,'navigate','','','navigate'), (2,'click','','查看详情','button'),
      (3,'assert','显示留言内容','','assert_visible'),
      (4,'assert','显示留言时间','','assert_visible'),
      (5,'assert','显示用户信息','','assert_visible')]),

    ('留言列表-正向-统计今日待回复数', '验证今日待回复和今日已回复统计正确',
     'P1', 'positive',
     '1. 已登录示例平台平台；2. 今日有新留言和已回复留言。',
     '统计卡片数值与实际数据一致。',
     [(1,'navigate','','','navigate'),
      (2,'assert','今日待回复>=0','','assert_visible'),
      (3,'assert','今日已回复>=0','','assert_visible'),
      (4,'assert','今日新增>=待回复+已回复','','assert_visible')]),

    ('留言列表-正向-统计所有留言总数', '验证所有留言总数与列表条数一致',
     'P2', 'positive',
     '1. 已登录示例平台平台。',
     '总数卡片数值与列表总记录数一致。',
     [(1,'navigate','','','navigate'),
      (2,'assert','所有留言总数>0','','assert_visible'),
      (3,'assert','总数=待回复+已回复','','assert_visible')]),

    ('留言列表-边界-无留言数据', '验证筛选条件下无留言时列表显示空状态',
     'P2', 'boundary',
     '1. 已登录示例平台平台。',
     '列表为空，显示暂无数据。',
     [(1,'navigate','','','navigate'),
      (2,'select','不存在的代理商','代理商','select'),
      (3,'click','','搜索','button'),
      (4,'assert','列表为空显示暂无数据','','assert_visible')]),

    ('留言列表-正向-API插入留言后可见', '验证通过API模拟C端提交留言后平台列表可见',
     'P0', 'positive',
     '1. 已登录示例平台平台；2. 有留言提交API接口。',
     '新留言出现在列表中，状态为待回复。',
     [(1,'act','通过后端API提交一条新留言','','api_call'),
      (2,'navigate','','','navigate'), (3,'click','','刷新列表','button'),
      (4,'assert','新留言出现在列表中','','assert_visible'),
      (5,'assert','新留言状态为待回复','','assert_visible')]),

    ('留言列表-正向-回复后API可查', '验证平台回复后通过API可查到回复内容',
     'P1', 'positive',
     '1. 已登录示例平台平台；2. 有留言查询API接口。',
     'API返回的回复内容与平台输入一致。',
     [(1,'navigate','','','navigate'),
      (2,'fill','API验证回复内容','回复内容','input'),
      (3,'click','','提交回复','button'),
      (4,'act','通过API查询该留言回复状态','','api_call'),
      (5,'assert','API返回回复内容为API验证回复内容','','assert_visible')]),

    ('留言列表-负向-并发回复同一留言', '验证两个管理员同时回复同一留言时仅一条生效',
     'P1', 'negative',
     '1. 已登录示例平台平台；2. 存在未回复留言。',
     '仅一条回复生效，无数据错乱。',
     [(1,'navigate','','','navigate'), (2,'click','','回复','button'),
      (3,'fill','管理员A的回复','回复内容','input'),
      (4,'click','','提交回复','button'),
      (5,'assert','状态变为已回复仅显示一条回复','','assert_visible')]),
]

print('=== Creating User Message Cases ===')
for c in N:
    make_case(c[0], c[1], c[2], c[3], c[4], c[5], c[6], msg_module)
    print(f'  Created: {c[0]}')

# ============================================================
# 福气积分 (18 cases)
# ============================================================
P = [
    ('积分列表-正向-查看积分列表', '验证福气积分列表页正常加载并分页',
     'P0', 'positive',
     '1. 已登录示例平台平台；2. 存在积分记录。',
     '列表正常展示积分记录，分页信息正确。',
     [(1,'navigate','','','navigate'), (2,'assert','列表有数据','','assert_visible'),
      (3,'assert','分页控件存在且可操作','','assert_visible')]),

    ('积分列表-正向-增加用户积分', '验证选择增加类型并填写数量后用户积分增加',
     'P0', 'positive',
     '1. 已登录示例平台平台；2. 已知有效用户手机号。',
     '积分增加成功，用户总额和可用总额相应增加。',
     [(1,'navigate','','','navigate'), (2,'click','','添加积分','button'),
      (3,'fill','13800138000','用户手机号','input'), (4,'select','增加','积分类型','select'),
      (5,'fill','100','积分数量','input'), (6,'click','','确认','button'),
      (7,'assert','提示操作成功','','assert_visible')]),

    ('积分列表-正向-减少用户积分', '验证选择减少类型并填写数量后用户积分减少',
     'P0', 'positive',
     '1. 已登录示例平台平台；2. 用户已有积分。',
     '积分减少成功，总额和可用总额减少。',
     [(1,'navigate','','','navigate'), (2,'click','','添加积分','button'),
      (3,'fill','13800138000','用户手机号','input'), (4,'select','减少','积分类型','select'),
      (5,'fill','50','积分数量','input'), (6,'click','','确认','button'),
      (7,'assert','提示操作成功','','assert_visible')]),

    ('积分列表-边界-减少超过当前积分', '验证减少积分超过当前余额时操作失败',
     'P1', 'boundary',
     '1. 已登录示例平台平台；2. 用户有100积分。',
     '提示积分不足，操作失败。',
     [(1,'navigate','','','navigate'), (2,'click','','添加积分','button'),
      (3,'fill','13800138000','用户手机号','input'), (4,'select','减少','积分类型','select'),
      (5,'fill','200','积分数量','input'), (6,'click','','确认','button'),
      (7,'assert','提示积分不足或操作失败','','assert_visible')]),

    ('积分列表-负向-无效手机号查询', '验证输入不存在的手机号时返回未查询到用户',
     'P1', 'negative',
     '1. 已登录示例平台平台。',
     '返回未查询到用户信息提示。',
     [(1,'navigate','','','navigate'), (2,'click','','添加积分','button'),
      (3,'fill','1345566777','用户手机号','input'), (4,'click','','确认','button'),
      (5,'assert','提示未查询到用户信息','','assert_visible')]),

    ('积分列表-负向-空手机号提交', '验证不输入手机号时提交被拒绝',
     'P1', 'negative',
     '1. 已登录示例平台平台。',
     '提示手机号不能为空。',
     [(1,'navigate','','','navigate'), (2,'click','','添加积分','button'),
      (3,'fill','','用户手机号','input'), (4,'click','','确认','button'),
      (5,'assert','提示手机号不能为空','','assert_visible')]),

    ('积分列表-边界-手机号格式校验', '验证非法手机号格式被拒绝',
     'P2', 'boundary',
     '1. 已登录示例平台平台。',
     '提示手机号格式错误。',
     [(1,'navigate','','','navigate'), (2,'click','','添加积分','button'),
      (3,'fill','123','用户手机号','input'), (4,'click','','确认','button'),
      (5,'assert','提示手机号格式错误','','assert_visible')]),

    ('积分列表-正向-清空用户积分', '验证清空积分后用户总额和可用总额归零',
     'P0', 'positive',
     '1. 已登录示例平台平台；2. 用户有积分。',
     '用户积分总额和可用总额归零。',
     [(1,'navigate','','','navigate'), (2,'click','','清空积分','button'),
      (3,'fill','13800138000','用户手机号','input'), (4,'click','','确认清空','button'),
      (5,'assert','提示操作成功','','assert_visible')]),

    ('积分列表-负向-清空无积分用户', '验证清空已为0的用户积分时提示或幂等成功',
     'P2', 'negative',
     '1. 已登录示例平台平台；2. 用户积分已为0。',
     '提示用户无积分可清空，或操作幂等成功。',
     [(1,'navigate','','','navigate'), (2,'click','','清空积分','button'),
      (3,'fill','13800138000','用户手机号','input'), (4,'click','','确认清空','button'),
      (5,'assert','提示无积分可清空或操作成功','','assert_visible')]),

    ('积分列表-正向-记录列表查看', '验证积分变动记录按时间倒序分页展示',
     'P1', 'positive',
     '1. 已登录示例平台平台；2. 有多条积分变动记录。',
     '记录按时间倒序排列，分页正确。',
     [(1,'navigate','','','navigate'), (2,'click','','记录列表','button'),
      (3,'assert','记录按时间倒序排列','','assert_visible'),
      (4,'assert','分页控件存在','','assert_visible')]),

    ('积分列表-正向-增加积分后记录可查', '验证增加积分后记录列表有对应记录',
     'P1', 'positive',
     '1. 已登录示例平台平台。',
     '新增的积分变动记录出现在列表中。',
     [(1,'navigate','','','navigate'), (2,'click','','添加积分','button'),
      (3,'fill','13800138000','用户手机号','input'), (4,'select','增加','积分类型','select'),
      (5,'fill','100','积分数量','input'), (6,'click','','确认','button'),
      (7,'click','','记录列表','button'),
      (8,'assert','新增记录在列表中可见','','assert_visible')]),

    ('积分列表-正向-操作日志记录', '验证增加/减少/清空积分后操作日志有记录',
     'P2', 'positive',
     '1. 已登录示例平台平台。',
     '操作日志中有对应记录。',
     [(1,'navigate','','','navigate'), (2,'click','','添加积分','button'),
      (3,'fill','13800138000','用户手机号','input'), (4,'select','增加','积分类型','select'),
      (5,'fill','100','积分数量','input'), (6,'click','','确认','button'),
      (7,'assert','操作日志中有增加积分记录','','assert_visible')]),

    ('积分列表-正向-批量发放积分', '验证上传Excel模板后批量发放积分成功',
     'P0', 'positive',
     '1. 已登录示例平台平台；2. 有Excel模板文件（含多个有效用户手机号）。',
     '所有模板中的用户积分增加。',
     [(1,'navigate','','','navigate'), (2,'click','','批量发放','button'),
      (3,'click','','下载Excel模板','link'), (4,'upload','测试批量发放模板.xlsx','上传文件','file'),
      (5,'click','','确认发放','button'), (6,'assert','提示批量发放成功','','assert_visible')]),

    ('积分列表-边界-批量发放含无效用户', '验证批量发放时包含无效手机号的处理',
     'P1', 'boundary',
     '1. 已登录示例平台平台；2. Excel模板中包含无效手机号。',
     '有效用户正常发放，无效用户跳过并提示。',
     [(1,'navigate','','','navigate'), (2,'click','','批量发放','button'),
      (3,'upload','含无效手机号的模板.xlsx','上传文件','file'),
      (4,'click','','确认发放','button'),
      (5,'assert','显示成功和失败的统计信息','','assert_visible')]),

    ('积分列表-正向-批量清空勾选用户', '验证从列表勾选用户后批量清空积分',
     'P0', 'positive',
     '1. 已登录示例平台平台；2. 积分列表中有多个有积分的用户。',
     '勾选的用户手机号带入输入框，确认后积分归零。',
     [(1,'navigate','','','navigate'),
      (2,'check','','选择第一个用户','checkbox'),
      (3,'check','','选择第二个用户','checkbox'),
      (4,'click','','批量清空','button'),
      (5,'assert','手机号已带入输入框','','assert_visible'),
      (6,'click','','确认清空','button'),
      (7,'assert','提示批量清空成功','','assert_visible')]),

    ('积分列表-正向-批量清空手动输入', '验证手动输入手机号后批量清空积分',
     'P1', 'positive',
     '1. 已登录示例平台平台。',
     '该用户积分归零。',
     [(1,'navigate','','','navigate'), (2,'click','','批量清空','button'),
      (3,'fill','13800138000,13900139000','手机号','input'),
      (4,'click','','确认清空','button'),
      (5,'assert','提示操作成功','','assert_visible')]),

    ('积分列表-边界-积分边界值', '验证增加积分0、负数、极大值的处理',
     'P2', 'boundary',
     '1. 已登录示例平台平台。',
     '0和负数应拒绝，极大值应有上限校验。',
     [(1,'navigate','','','navigate'), (2,'click','','添加积分','button'),
      (3,'fill','13800138000','用户手机号','input'), (4,'select','增加','积分类型','select'),
      (5,'fill','0','积分数量','input'), (6,'click','','确认','button'),
      (7,'assert','提示积分数量不能为0或操作失败','','assert_visible')]),

    ('积分列表-正向-积分列表分页', '验证积分列表翻页功能正确',
     'P1', 'positive',
     '1. 已登录示例平台平台；2. 积分记录超过一页。',
     '分页切换正确，数据不重复不遗漏。',
     [(1,'navigate','','','navigate'), (2,'click','','第2页','button'),
      (3,'assert','第2页数据与第1页不同','','assert_visible'),
      (4,'click','','第3页','button'),
      (5,'assert','第3页数据与第2页不同','','assert_visible')]),
]

print()
print('=== Creating Fuqi Points Cases ===')
for c in P:
    make_case(c[0], c[1], c[2], c[3], c[4], c[5], c[6], pts_module)
    print(f'  Created: {c[0]}')

print()
print(f'Total: {len(N) + len(P)} cases created')
store.close()
