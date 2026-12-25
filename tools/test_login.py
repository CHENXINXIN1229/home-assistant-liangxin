#!/usr/bin/env python3
"""良信互联本地只读诊断。运行 python tools/test_login.py，不需要 Home Assistant。"""

import argparse
import asyncio
import getpass
import re
import sys
import types
import warnings
from pathlib import Path

import aiohttp


async def summarize(client):
    """Only return counts. Never print IDs, labels, values or raw exceptions."""
    await client.login()
    homes = await client.get_homes()
    devices = {}
    for home in homes:
        for device in await client.get_devices(home["home_id"]):
            devices[device.dev_id] = device
    rows = list(devices.values())
    online = sum(d.online is True for d in rows)
    offline = sum(d.online is False for d in rows)
    return {
        "家庭": len(homes),
        "设备": len(rows),
        "在线": online,
        "离线": offline,
        "在线状态未知": len(rows) - online - offline,
        "有功能定义": sum(bool(d.schema) for d in rows),
        "有状态数据": sum(bool(d.dps) for d in rows),
    }


async def main():
    parser = argparse.ArgumentParser(description="良信互联只读登录检查")
    parser.add_argument(
        "--profile", help="可选的自定义应用配置文件路径。默认使用内置配置"
    )
    args = parser.parse_args()
    if not sys.stdin.isatty():
        print("请在支持隐藏输入的本机终端运行。")
        return 1

    # Load only the API, without the Home Assistant integration entry point.
    package = types.ModuleType("liangxin")
    package.__path__ = [
        str(Path(__file__).resolve().parents[1] / "custom_components" / "liangxin")
    ]
    sys.modules["liangxin"] = package
    from liangxin.api import LiangxinClient, LiangxinError
    from liangxin.profile import ProfileError, load_profile

    try:
        profile = await asyncio.to_thread(
            load_profile,
            args.profile or "liangxin_app.json",
            optional=args.profile is None,
        )
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            phone = (
                getpass.getpass("良信手机号（隐藏输入） ")
                .strip()
                .removeprefix("+86")
                .strip()
            )
            if not re.fullmatch(r"1[0-9]{10}", phone):
                print("请输入 11 位中国大陆手机号。")
                return 1
            password = getpass.getpass("良信密码（隐藏输入） ")
            if not password:
                print("密码不能为空。")
                return 1
        async with aiohttp.ClientSession() as session:
            counts = await summarize(
                LiangxinClient(session, phone, password, profile=profile)
            )
    except getpass.GetPassWarning:
        print("当前终端不支持隐藏输入，已停止。")
        return 1
    except (LiangxinError, ProfileError) as exc:
        print(f"诊断未完成，{exc}")
        return 1
    except (EOFError, KeyboardInterrupt):
        return 1
    print("读取成功。以下仅为数量统计。")
    for label, count in counts.items():
        print(f"{label} {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
