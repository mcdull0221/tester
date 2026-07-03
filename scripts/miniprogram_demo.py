"""MiniProgram 探索演示脚本 — 展示 MiniProgramAdapter 的使用方式。

演示内容：
1. 连接 Android 设备并打开微信小程序
2. 截图并获取页面信息
3. 执行常见操作（tap / input / scroll / back）
4. 安全断开连接

使用前：
- 确保 Android 设备已通过 USB 连接并开启调试
- 确保微信已安装在设备上
- 替换 DEMO_APP_ID 为实际的小程序 AppID
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.adapters.miniprogram_adapter import MiniProgramAdapter
from src.adapters.base_adapter import BaseAdapter, make_page_signature

# ── 配置 ────────────────────────────────────────────────────
DEMO_APP_ID = "wx1234567890abcdef"       # 替换为实际小程序 AppID
DEMO_PAGE_PATH = "pages/index/index"      # 初始页面路径（可选）
DEVICE_ID = "auto"                        # 设备 ID，auto 自动检测


def step(num: int, desc: str):
    """打印步骤信息。"""
    print(f"\n{'=' * 50}")
    print(f"  Step {num}: {desc}")
    print(f"{'=' * 50}")


def demo_connect_and_open(adapter: MiniProgramAdapter) -> bool:
    """演示：连接设备并打开小程序。"""
    step(1, "连接 Android 设备")
    try:
        adapter.connect(
            target=DEMO_APP_ID,
            device_id=DEVICE_ID,
            page_path=DEMO_PAGE_PATH,
        )
        print(f"  ✓ 已连接设备，AppID={DEMO_APP_ID}")
        return True
    except RuntimeError as e:
        print(f"  ✗ 连接失败: {e}")
        print("    请确认：1) USB 已连接  2) adb devices 能看到设备")
        return False


def demo_open_miniprogram(adapter: MiniProgramAdapter):
    """演示：通过 weixin:// scheme 打开小程序。"""
    step(2, "打开微信小程序")
    ok = adapter.act("open_miniprogram", DEMO_APP_ID, DEMO_PAGE_PATH)
    if ok:
        print(f"  ✓ 已发送打开指令: weixin://dl/business/?t={DEMO_APP_ID}")
    else:
        print("  ✗ 打开失败，请检查 AppID 是否正确")
    adapter.wait_for_stable(3000)
    print("  等待页面加载完成（3s）")


def demo_screenshot(adapter: MiniProgramAdapter):
    """演示：截取设备屏幕。"""
    step(3, "截取屏幕截图")
    png_bytes = adapter.screenshot()
    if png_bytes and len(png_bytes) > 100:
        output_path = "data/miniprogram_screenshot.png"
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(png_bytes)
        print(f"  ✓ 截图已保存: {output_path} ({len(png_bytes)} bytes)")
    else:
        print("  ✗ 截图数据异常")


def demo_page_info(adapter: MiniProgramAdapter):
    """演示：获取当前页面信息。"""
    step(4, "获取页面信息")
    info = adapter.get_page_info()
    for key, val in info.items():
        print(f"  {key}: {val}")

    sig = make_page_signature(info.get("url", ""), info.get("platform", ""))
    print(f"  page_signature: {sig}")


def demo_actions(adapter: MiniProgramAdapter):
    """演示：执行常见操作。"""
    step(5, "执行操作")

    print("  [tap] 点击屏幕中心 (500, 960)...")
    adapter.act("tap", "500,960")
    adapter.wait_for_stable(1000)

    print("  [scroll] 向上滑动...")
    adapter.act("scroll", "")
    adapter.wait_for_stable(1000)

    print("  [back] 返回上一页...")
    adapter.act("back", "")
    adapter.wait_for_stable(1000)

    print("  ✓ 所有操作执行完成")


def demo_disconnect(adapter: MiniProgramAdapter):
    """演示：断开连接。"""
    step(6, "断开连接")
    adapter.disconnect()
    print("  ✓ 已断开，资源已释放")


def main():
    print("MiniProgramAdapter 探索演示")
    print(f"目标 AppID: {DEMO_APP_ID}")
    print(f"目标页面: {DEMO_PAGE_PATH}")

    adapter = MiniProgramAdapter()

    # 验证继承关系
    assert isinstance(adapter, BaseAdapter), "MiniProgramAdapter 必须继承 BaseAdapter"
    print(f"  adapter.platform = '{adapter.platform}'")

    # 执行演示
    if not demo_connect_and_open(adapter):
        return 1

    demo_open_miniprogram(adapter)
    demo_screenshot(adapter)
    demo_page_info(adapter)
    demo_actions(adapter)
    demo_disconnect(adapter)

    print(f"\n{'=' * 50}")
    print("  演示完成！")
    print(f"{'=' * 50}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
